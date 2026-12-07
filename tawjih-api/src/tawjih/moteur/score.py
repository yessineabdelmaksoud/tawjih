"""Calcul du score d'orientation : FG, score T, bonus géographique, position face aux années passées.

Règles officielles (guide d'orientation 2026, pp. 14–19), chargées depuis regles_2026.json :
- FG = somme pondérée des notes du bac, coefficients propres à chaque section ;
- T  = FG + FS (formule propre à chaque filière et à chaque type de bac), ou T = FG ;
- T × 1,07 si la filière est dans la wilaya d'origine et ouvre droit au bonus ;
- session de contrôle : note retenue = (2 × principale + contrôle) / 3.

Chaque résultat garde le détail ligne à ligne, pour que l'assistant montre le calcul
sans jamais inventer un chiffre.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Literal

from .formules import Formule, lire
from .matieres import LIBELLES, SECTIONS, canonique

TAUX_BONUS_GEO = 0.07
Position = Literal["au-dessus", "certaines-annees", "en-dessous"]


class NotesManquantes(ValueError):
    def __init__(self, manquantes: list[str]) -> None:
        self.manquantes = manquantes
        super().__init__("notes manquantes : " + ", ".join(LIBELLES[m] for m in manquantes))


@dataclass(frozen=True)
class Ligne:
    libelle: str
    detail: str
    valeur: float


@dataclass(frozen=True)
class Resultat:
    valeur: float
    lignes: tuple[Ligne, ...] = field(default=())


@dataclass(frozen=True)
class Regles:
    annee: int
    coefficients_fg: dict[str, dict[str, float]]  # section → matière canonique → coefficient
    source: dict


@cache
def regles(chemin: Path) -> Regles:
    brut = json.loads(chemin.read_text(encoding="utf-8"))
    coefs = {
        section: {canonique(m): float(c) for m, c in f["coefficients"].items()}
        for section, f in brut["formules_fg"].items()
    }
    inconnues = set(coefs) - set(SECTIONS)
    if inconnues:
        raise ValueError(f"sections inconnues dans {chemin.name} : {inconnues}")
    return Regles(brut["annee"], coefs, brut["source"])


def _notes(notes: dict[str, float]) -> dict[str, float]:
    return {canonique(m): float(v) for m, v in notes.items() if v is not None}


def _nombre(x: float) -> str:
    return f"{x:.4f}".rstrip("0").rstrip(".").replace(".", ",")


def note_apres_controle(principale: float, controle: float) -> float:
    """Note (ou moyenne) retenue pour un candidat admis à la session de contrôle."""
    return (2 * principale + controle) / 3


def calculer_fg(section: str, notes: dict[str, float], r: Regles) -> Resultat:
    if section not in r.coefficients_fg:
        raise KeyError(f"section inconnue : {section}")
    n = _notes(notes)
    coefs = r.coefficients_fg[section]
    manquantes = [m for m in coefs if m not in n]
    if manquantes:
        raise NotesManquantes(manquantes)
    lignes = tuple(
        Ligne(LIBELLES[m], f"{_nombre(c)} × {_nombre(n[m])}", c * n[m]) for m, c in coefs.items()
    )
    return Resultat(sum(l.valeur for l in lignes), lignes)


def calculer_t(
    formule: str | Formule,
    fg: float,
    notes: dict[str, float],
    *,
    bonus_geographique: bool = False,
) -> Resultat:
    f = lire(formule) if isinstance(formule, str) else formule
    n = _notes(notes)
    manquantes = sorted(m for m in f.matieres if m not in n)
    if manquantes:
        raise NotesManquantes(manquantes)
    t = f.evaluer({**n, "FG": fg})
    lignes = [
        Ligne("FG (formule globale)", _nombre(fg), fg),
        Ligne("Formule de la filière", f.texte, t - fg),
    ]
    if bonus_geographique:
        bonus = t * TAUX_BONUS_GEO
        lignes.append(Ligne("Bonus géographique (7 %)", f"{_nombre(t)} × 0,07", bonus))
        t += bonus
    return Resultat(t, tuple(lignes))


@dataclass(frozen=True)
class Comparaison:
    position: Position | None  # None si aucune année n'a de score publié
    ecarts: dict[int, float]  # année → T − score du dernier orienté
    annees_sans_score: tuple[int, ...]


def comparer(t: float, seuils: dict[int, float | None]) -> Comparaison:
    """Place T face aux scores des derniers orientés. Une année sans score
    (filière non ouverte à ce bac, ou personne d'orienté) est ignorée et signalée."""
    connues = {a: s for a, s in seuils.items() if s is not None}
    sans = tuple(sorted(a for a, s in seuils.items() if s is None))
    if not connues:
        return Comparaison(None, {}, sans)
    ecarts = {a: t - s for a, s in sorted(connues.items())}
    au_dessus = sum(1 for e in ecarts.values() if e >= 0)
    pos: Position = (
        "au-dessus" if au_dessus == len(ecarts) else "en-dessous" if au_dessus == 0 else "certaines-annees"
    )
    return Comparaison(pos, ecarts, sans)
