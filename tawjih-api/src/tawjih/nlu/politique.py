"""Politique de clarification : que demander en premier à l'élève, s'il manque quelque chose.

C'est du code, pas du modèle de langage : le même message avec le même profil donne toujours la
même question. Le jeu d'évaluation (tawjih-eval) applique cette même fonction pour vérifier ses
annotations, si bien que le produit et le jeu ne peuvent pas diverger.

Ordre : sens du nombre > section > filière > notes du FG (score, admission) ;
section > intérêts (recommandations) ; intérêts (découverte).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from functools import cache

from tawjih.moteur import catalogue, dossier_donnees, regles
from tawjih.moteur.libelles import propre

from .modele import Question
from .vocabulaire import VILLES, filieres_par_sujet


@cache
def coefficients_fg() -> dict[str, dict[str, float]]:
    return regles(dossier_donnees() / "clean/regles_2026.json").coefficients_fg


def filieres_du_sujet(cle: str, ville: str | None) -> tuple[str, ...]:
    """Filières d'un sujet, restreintes à la ville citée s'il y en a là-bas."""
    trouves = filieres_par_sujet(cle)
    if ville and ville in VILLES:
        ar = VILLES[ville]
        cat = catalogue().filieres
        locaux = tuple(c for c in trouves if ar in propre(cat[c].etablissement) or ar in cat[c].tutelle)
        return locaux or trouves
    return trouves


def candidates(sujets: list[str], codes: list[str], ville: str | None) -> tuple[str, ...]:
    """Filières visées : codes cités, sinon celles du premier sujet visé, filtrées par la ville.

    Source unique : `/api/comprendre` en tire aussi le détail du premier sujet, si bien que `candidates` et
    `details` ne peuvent pas diverger. Les sujets refusés (« ma n7ebch… ») sont retirés avant l'appel."""
    if codes:
        return tuple(codes)
    if not sujets:
        return ()
    return filieres_du_sujet(sujets[0], ville)


def question(
    *,
    intention: str,
    section: str | None,
    notes: Mapping[str, float],
    sujets: list[str],
    codes: list[str],
    ville: str | None,
    interets: Iterable[str],
    nombre: float | None,
    sens_nombre: str | None,
    hors_guide: bool,
) -> Question | None:
    """Première question à poser. `section`, `notes` et `interets` fusionnent déjà profil et message."""
    if intention in ("calcul_score", "question_admission"):
        if hors_guide:
            return None
        if nombre is not None and sens_nombre == "inconnu":
            return "type_nombre"
        if section is None:
            return "section"
        if len(candidates(sujets, codes, ville)) != 1:
            return "filiere"
        if nombre is not None and sens_nombre == "score":
            return None  # on compare le score donné, sans recalculer
        if any(m not in notes for m in coefficients_fg()[section]):
            return "notes"
        return None
    if intention == "recommandations":
        if section is None:
            return "section"
        if not list(interets):
            return "interets"
        return None
    if intention == "decouverte":
        return "interets"
    return None
