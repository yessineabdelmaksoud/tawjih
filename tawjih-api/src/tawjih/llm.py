"""Passerelle vers le LLM externe, indépendante du fournisseur (LiteLLM).

Un seul point d'entrée pour tout appel au modèle de langage : compréhension (NLU), et plus tard réécriture de
requête et rédaction. Le fournisseur se choisit par configuration, sans toucher au code :

    TAWJIH_LLM_MODELE   modèle principal au format LiteLLM : « mistral/mistral-large-latest »,
                        « gemini/gemini-2.5-flash », « openai/gpt-4.1-mini », « groq/llama-3.3-70b-versatile »…
    TAWJIH_LLM_SECOURS  modèles de secours, séparés par des virgules, essayés dans l'ordre si le précédent échoue
                        (réseau, quota, refus). Ex. « gemini/gemini-3.5-flash-lite ». GLM (zai/…) y est ignoré
                        sauf TAWJIH_LLM_SECOURS_EXPERIMENTAL=1 (qualité insuffisante mesurée sur le dev v2).
    TAWJIH_LLM_PAUSE_QUOTA  secondes pendant lesquelles un modèle qui a épuisé son quota est sauté (défaut 900 ;
                        3600 si le fournisseur dit que c'est le quota du jour)
    TAWJIH_LLM_REFLEXION  1 pour laisser les modèles GLM « réfléchir » avant de répondre (défaut 0 : ~1 s au lieu de 6)
    TAWJIH_LLM_DELAI    délai maximal d'un appel, en secondes (défaut 20)
    TAWJIH_LLM_PAR_MINUTE  appels au plus par minute (0 = sans limite) : les offres gratuites en imposent une
    TAWJIH_LLM_DANS_API  1 pour que l'API servie appelle le LLM (défaut 0), avec TAWJIH_DEMO_FICTIF=1 et
                         TAWJIH_MEMOIRE=ram (démo sur profils fictifs) ou TAWJIH_LLM_FOURNISSEUR_VALIDE=1. Tant que le fournisseur n'est pas validé
                        pour de vrais élèves (confidentialité), seule l'évaluation l'appelle, sur ses propres cas.
    TAWJIH_LLM_ESSAIS   nouvelles tentatives après une erreur passagère (quota, 503), avec attente (défaut 2)
    + la clé du fournisseur sous son nom habituel (MISTRAL_API_KEY, GEMINI_API_KEY, ZAI_API_KEY, OPENAI_API_KEY…)

Ces variables se mettent dans tawjih-api/.env (ignoré par git), à remplir à la main. Sans modèle ou sans clé,
`disponible()` est faux et l'appelant garde sa réponse sans LLM : Tawjih marche sans réseau.

Ce que la passerelle garantit :
- sortie JSON validée par un schéma Pydantic, sinon `None` (jamais de texte libre interprété) ;
- aucun contenu de message dans les journaux : seulement modèle, tâche, durée, jetons, coût ;
- un compteur par tâche (appels, échecs, durée, coût) pour mesurer ce que coûte la cascade.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from .config import charger_env

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

charger_env()


def modele() -> str | None:
    if m := os.environ.get("TAWJIH_LLM_MODELE", "").strip():
        return m
    m = os.environ.get("LLM_MODEL", "").strip()
    return f"openai/{m.removeprefix('openai/')}" if m and os.environ.get("LLM_API_BASE") else None


def _personnalise(m: str) -> bool:
    brut = os.environ.get("LLM_MODEL", "").strip().removeprefix("openai/")
    return bool(brut and os.environ.get("LLM_API_BASE") and m == f"openai/{brut}")


def dans_api() -> bool:
    """L'API servie peut-elle envoyer des messages au LLM ? Non par défaut, et jamais pour de vrais élèves tant que
    le fournisseur n'est pas validé : il faut TAWJIH_LLM_DANS_API=1 ET, soit TAWJIH_DEMO_FICTIF=1 (démonstration sur
    profils fictifs, mémoire vive imposée : rien n'est gardé), soit TAWJIH_LLM_FOURNISSEUR_VALIDE=1."""
    if os.environ.get("TAWJIH_LLM_DANS_API", "0").strip() != "1":
        return False
    if os.environ.get("TAWJIH_LLM_FOURNISSEUR_VALIDE", "0") == "1":
        return True
    return os.environ.get("TAWJIH_DEMO_FICTIF", "0") == "1" and os.environ.get("TAWJIH_MEMOIRE") == "ram"


def secours() -> list[str]:
    return [m.strip() for m in os.environ.get("TAWJIH_LLM_SECOURS", "").split(",") if m.strip()]


# Modèles écartés de la bascule automatique tant que leur qualité ne la justifie pas (mesure : tawjih-eval README,
# P3, GLM-4.5-flash sur le dev v2 : question à poser 69 % contre 77 % sans LLM, p95 11 s). Ils restent utilisables
# comme modèle principal choisi exprès, ou en secours avec TAWJIH_LLM_SECOURS_EXPERIMENTAL=1.
SECOURS_EXCLUS = ("zai/",)


def chaine() -> list[str]:
    """Le modèle principal puis ses secours, sans doublon (secours expérimentaux exclus par défaut)."""
    m = modele()
    if not m:
        return []
    autorises = os.environ.get("TAWJIH_LLM_SECOURS_EXPERIMENTAL", "0") == "1"
    sec = [x for x in secours() if autorises or not x.startswith(SECOURS_EXCLUS)]
    return list(dict.fromkeys([m, *sec]))


# LiteLLM ne sait pas dire qu'il manque la clé de certains fournisseurs (Z.ai) : on la vérifie nous-mêmes.
_CLES = {"zai": "ZAI_API_KEY", "gemini": "GEMINI_API_KEY", "mistral": "MISTRAL_API_KEY", "openai": "OPENAI_API_KEY",
         "groq": "GROQ_API_KEY"}


def _cle_presente(m: str) -> bool:
    if _personnalise(m):
        return bool(os.environ.get("LLM_API_KEY", "").strip())
    nom = _CLES.get(m.split("/", 1)[0])
    if nom:
        return bool(os.environ.get(nom))
    try:
        import litellm
    except ImportError:
        return False
    return bool(litellm.validate_environment(m).get("keys_in_environment"))


def disponible() -> bool:
    """Un modèle de la chaîne a sa clé, et LiteLLM est installé (sans l'importer : son import relit le .env)."""
    import importlib.util

    return importlib.util.find_spec("litellm") is not None and any(_cle_presente(m) for m in chaine())


_pause: dict[str, float] = {}  # modèle → instant (monotonic) jusqu'auquel il est sauté (quota épuisé)


def _pause_quota(m: str, e: Exception) -> None:
    texte = str(e)
    jour = any(x in texte for x in ("PerDay", "per day", "daily", "RPD"))
    duree = 3600.0 if jour else float(os.environ.get("TAWJIH_LLM_PAUSE_QUOTA") or 900)
    _pause[m] = time.monotonic() + duree
    log.warning("LLM %s : quota épuisé, sauté pendant %.0f s", m, duree)


def _quota(e: Exception) -> bool:
    return getattr(e, "status_code", None) == 429 or type(e).__name__ == "RateLimitError"


def _options(m: str) -> dict:
    """Paramètres propres à un fournisseur."""
    if _personnalise(m):
        return {"api_base": os.environ["LLM_API_BASE"].strip().rstrip("/"),
                "api_key": os.environ.get("LLM_API_KEY", "").strip()}
    if m.startswith("zai/") and os.environ.get("TAWJIH_LLM_REFLEXION", "0") != "1":
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


@dataclass
class Compteur:
    appels: int = 0
    echecs: int = 0
    secondes: float = 0.0
    attente: float = 0.0  # secondes d'espacement imposé par TAWJIH_LLM_PAR_MINUTE (pas de la latence du modèle)
    jetons: int = 0
    cout_usd: float = 0.0
    par_modele: dict[str, int] = field(default_factory=lambda: defaultdict(int))  # réponses obtenues, par modèle
    sautes: int = 0  # modèles sautés parce qu'en pause de quota


@dataclass
class Mesures:
    par_tache: dict[str, Compteur] = field(default_factory=lambda: defaultdict(Compteur))

    def resume(self) -> dict[str, dict]:
        return {t: {**vars(c), "par_modele": dict(c.par_modele)} for t, c in self.par_tache.items()}


MESURES = Mesures()


_verrou = threading.Lock()
_dernier_appel = 0.0


def _cadence() -> float:
    """Espace les appels pour rester sous TAWJIH_LLM_PAR_MINUTE (quota de l'offre gratuite). Rend l'attente."""
    global _dernier_appel
    par_minute = float(os.environ.get("TAWJIH_LLM_PAR_MINUTE") or 0)
    if par_minute <= 0:
        return 0.0
    with _verrou:
        attente = max(0.0, _dernier_appel + 60 / par_minute - time.monotonic())
        if attente:
            time.sleep(attente)
        _dernier_appel = time.monotonic()
    return attente


def _completion(**kwargs):  # point de substitution pour les tests
    import litellm

    litellm.drop_params = True  # un paramètre refusé par un modèle (temperature sur Gemini 3.5…) est retiré, pas fatal
    return litellm.completion(**kwargs)


def structure(systeme: str, contenu: str, schema: type[T], *, tache: str, temperature: float = 0.0) -> T | None:
    """Un appel au LLM dont la réponse doit respecter `schema`. `None` si indisponible, en échec ou hors schéma.

    Les modèles de la chaîne (principal puis secours) sont essayés dans l'ordre : on passe au suivant sur une erreur
    du fournisseur (réseau, quota, refus), pas sur une réponse hors schéma. Un modèle au quota épuisé est sauté
    pendant TAWJIH_LLM_PAUSE_QUOTA secondes, sans le réessayer à chaque appel.

    Seul point de sortie vers un fournisseur : noms, téléphones et e-mails y sont masqués (tawjih.securite)."""
    from .securite import masquer_pii

    modeles = chaine()
    if not modeles:
        return None
    contenu = masquer_pii(contenu)
    c = MESURES.par_tache[tache]
    c.appels += 1
    debut = time.perf_counter()
    try:
        r = m = None
        for m in modeles:
            if _pause.get(m, 0) > time.monotonic():
                c.sautes += 1
                continue
            if (m != modeles[0] or _personnalise(m)) and not _cle_presente(m):
                continue
            c.attente += _cadence()  # seulement avant un vrai appel (un modèle sauté ne coûte pas d'attente)
            try:
                r = _completion(
                    model=m,
                    messages=[{"role": "system", "content": systeme}, {"role": "user", "content": contenu}],
                    response_format=schema,
                    temperature=temperature,
                    timeout=float(os.environ.get("TAWJIH_LLM_DELAI", "20")),
                    num_retries=int(os.environ.get("TAWJIH_LLM_ESSAIS", "2")),
                    **_options(m),
                )
                break
            except Exception as e:  # réseau, quota, refus, fournisseur indisponible : modèle suivant
                if _quota(e):
                    _pause_quota(m, e)
                log.warning("LLM %s · %s : %s %s", m, tache, type(e).__name__, getattr(e, "status_code", ""))
        if r is None:  # toute la chaîne a échoué : on retombe sur le code
            c.echecs += 1
            return None
        texte = r.choices[0].message.content or ""
        sortie = schema.model_validate_json(texte)
    except ValidationError:
        c.echecs += 1
        log.warning("LLM %s · %s : réponse hors schéma", m, tache)
        return None
    except Exception as e:  # réponse inexploitable
        c.echecs += 1
        log.warning("LLM %s · %s : %s", m, tache, type(e).__name__)
        return None
    finally:
        c.secondes += time.perf_counter() - debut
    c.par_modele[m] += 1
    usage = getattr(r, "usage", None)
    c.jetons += getattr(usage, "total_tokens", 0) or 0
    c.cout_usd += float((getattr(r, "_hidden_params", None) or {}).get("response_cost") or 0)
    log.info("LLM %s · %s · %.2fs", getattr(r, "model", m), tache, time.perf_counter() - debut)
    return sortie
