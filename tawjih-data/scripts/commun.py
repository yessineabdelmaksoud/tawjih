"""Outils partagés par les extracteurs de PDF officiels."""

from __future__ import annotations

import re
import unicodedata

from bidi import get_display

TYPES_BAC = {
    "آداب": "lettres",
    "رياضيات": "mathematiques",
    "علوم تجريبية": "sciences_experimentales",
    "إقتصاد وتصرف": "economie_gestion",
    "اقتصاد وتصرف": "economie_gestion",
    "العلوم التقنية": "sciences_techniques",
    "علوم تقنية": "sciences_techniques",
    "علوم الإعلامية": "sciences_informatique",
    "رياضة": "sport",
}

_MIROIR = str.maketrans("()", ")(")


def texte_ar(cellule: str | None) -> str:
    """Texte d'une cellule PDF (ordre visuel) → arabe lisible (ordre logique).

    Les PDF Oracle Reports stockent l'arabe dans l'ordre d'affichage et en
    formes de présentation. On remet chaque ligne dans l'ordre logique (bidi,
    direction de base RTL), puis on normalise (NFKC) les ligatures lam-alef,
    et on rétablit les parenthèses que l'algorithme a inversées.
    """
    if not cellule:
        return ""
    lignes = []
    for ligne in cellule.split("\n"):
        ligne = ligne.strip()
        if not ligne:
            continue
        logique = get_display(ligne, base_dir="R")
        lignes.append(unicodedata.normalize("NFKC", logique).translate(_MIROIR))
    return re.sub(r"\s+", " ", " ".join(lignes)).strip()


def nombre(cellule: str | None) -> float | None:
    s = (cellule or "").strip().replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def type_bac(texte: str) -> str | None:
    """« آداب(+) » = bac lettres avec une matière exigée en plus : même type de bac."""
    t = re.sub(r"\(\s*\+\s*\)", "", texte)
    return TYPES_BAC.get(re.sub(r"\s+", " ", t).strip())
