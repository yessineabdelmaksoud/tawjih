"""Score T et position pour un profil, via le moteur (seule source des nombres)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from tawjih.moteur import NotesManquantes, calculer_fg, calculer_t, catalogue, comparer, dossier_donnees, regles


@lru_cache(maxsize=1)
def _regles():
    return regles(dossier_donnees() / "clean/regles_2026.json")


@dataclass(frozen=True)
class Resultat:
    code: str
    t: float | None
    position: str | None
    ecarts: dict[int, float]
    seuils: dict[int, float | None]
    erreur: str | None = None


def fg(section: str, notes: dict[str, float]) -> float | None:
    try:
        return calculer_fg(section, notes, _regles()).valeur
    except NotesManquantes:
        return None


def resultat(code: str, section: str, notes: dict[str, float], fg_: float | None = None) -> Resultat:
    f = catalogue().filieres.get(code)
    o = f.offres.get(section) if f else None
    if o is None:
        return Resultat(code, None, None, {}, {}, "non_ouverte_a_la_section")
    if o.formule is None:
        return Resultat(code, None, None, {}, o.seuils, "formule_a_verifier")
    fg_ = fg_ if fg_ is not None else fg(section, notes)
    if fg_ is None:
        return Resultat(code, None, None, {}, o.seuils, "notes_manquantes")
    try:
        t = calculer_t(o.formule, fg_, notes).valeur
    except NotesManquantes:
        return Resultat(code, None, None, {}, o.seuils, "notes_manquantes")
    c = comparer(t, o.seuils)
    return Resultat(code, t, c.position, c.ecarts, o.seuils)
