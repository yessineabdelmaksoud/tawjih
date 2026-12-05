"""NLU en cascade : chaque étage rend une intention et une confiance ; on ne passe au suivant qu'en cas de doute.

    1. règles      : gratuites, sans réseau. Leur confiance = leur précision mesurée, par intention, sur la part
                     de validation des messages annotés (pas sur le dev ni le test).
    2. classifieur : TF-IDF en n-grammes de caractères (robuste à l'arabizi et aux fautes) + régression logistique.
    3. LLM externe : seulement si les deux premiers doutent, et seulement s'il est configuré (tawjih.llm).
                     Il ne tranche que l'intention : sur le dev, garder l'extraction des règles donne 87 % de cas
                     exacts, contre 83 % quand le LLM extrait aussi (gemini-3.1-flash-lite, décembre 2026).

Quel que soit l'étage, l'extraction (section, notes, codes, ville) et la question à poser viennent du code.
Détresse : un filet à part. Si le classifieur y voit une probabilité même modeste, `alerte_detresse` est levée
(le front ajoute alors une phrase de soutien à sa réponse) et, si le LLM est configuré, c'est lui qui tranche
l'intention. Les règles de détresse (lexique) restent prioritaires.

Le modèle et les seuils sont écrits par scripts/entrainer_nlu.py dans nlu/modeles/. Sans eux (ou sans
scikit-learn), la cascade se réduit aux règles.
"""

from __future__ import annotations

import json
import logging
from functools import cache
from pathlib import Path

from . import llm as etage_llm
from .comprendre import comprendre as regles
from .modele import Comprehension, ProfilConnu, Tour
from .texte import normaliser

log = logging.getLogger(__name__)
MODELES = Path(__file__).parent / "modeles"


@cache
def _classifieur():
    """(pipeline scikit-learn, réglages) ou None si le modèle n'est pas entraîné."""
    chemin = MODELES / "intention.joblib"
    try:
        import joblib
    except ImportError:
        log.warning("NLU : scikit-learn absent (uv sync --extra cascade), cascade réduite aux règles")
        return None
    if not chemin.exists():
        log.warning("NLU : %s absent (scripts/entrainer_nlu.py), cascade réduite aux règles", chemin.name)
        return None
    return joblib.load(chemin), json.loads((MODELES / "cascade.json").read_text(encoding="utf-8"))


def probabilites(message: str) -> dict[str, float] | None:
    c = _classifieur()
    if c is None:
        return None
    modele, _ = c
    p = modele.predict_proba([normaliser(message)])[0]
    return dict(zip(modele.classes_, map(float, p)))


def comprendre(message: str, historique: list[Tour] | None = None, profil: ProfilConnu | None = None,
               avec_llm: bool = True) -> Comprehension:
    r = regles(message, historique, profil)
    c = _classifieur()
    if c is None:
        return r
    _, reglages = c
    seuils = reglages["seuils"]
    conf_r = reglages["precision_regles"].get(r.intention, 0.0)
    p = probabilites(message) or {}
    meilleure = max(p, key=p.get)
    # Filet détresse : une probabilité même modeste lève une alerte. L'intention n'est pas forcée (trop de fausses
    # alertes sur les messages courts) ; l'alerte part avec la réponse, et le LLM, s'il est là, tranche.
    alerte = p.get("detresse", 0.0) >= seuils["detresse"] and r.intention != "detresse"

    def fin(x: Comprehension) -> Comprehension:
        return x.model_copy(update={"alerte_detresse": alerte and x.intention != "detresse"})

    # 1. Règles sûres.
    if conf_r >= seuils["regles"] and not alerte:
        return fin(r.model_copy(update={"source": "regles", "confiance": round(conf_r, 3)}))
    # 2. Classifieur sûr.
    if p[meilleure] >= seuils["classifieur"] and not alerte:
        return fin(_avec_intention(message, historique, profil, meilleure, "classifieur", p[meilleure]))
    # 3. Doute ou alerte : le LLM s'il est configuré.
    if avec_llm:
        x = etage_llm.comprendre(message, historique, profil)
        if x is not None:  # le LLM tranche l'intention ; l'extraction reste celle du code
            return fin(_avec_intention(message, historique, profil, x.intention, "llm", None))
    # Sans LLM : l'étage qui a raison le plus souvent quand tout le monde doute (choisi sur la validation).
    repli = reglages.get("repli_sans_llm", "classifieur")
    if repli == "regles" or (repli == "plus_sur" and conf_r >= p[meilleure]):
        return fin(r.model_copy(update={"source": "regles", "confiance": round(conf_r, 3)}))
    return fin(_avec_intention(message, historique, profil, meilleure, "classifieur", p[meilleure]))


def _avec_intention(message, historique, profil, intention, source, confiance) -> Comprehension:
    x = regles(message, historique, profil, intention_imposee=intention)
    return x.model_copy(update={"source": source, "confiance": None if confiance is None else round(confiance, 3)})
