"""Matières du bac tunisien : codes canoniques, alias trouvés dans les documents officiels, libellés."""

from __future__ import annotations

# Code canonique → libellé affiché.
LIBELLES: dict[str, str] = {
    "MG": "Moyenne générale",
    "A": "Arabe",
    "F": "Français",
    "Ang": "Anglais",
    "PH": "Philosophie",
    "HG": "Histoire-géographie",
    "M": "Mathématiques",
    "SP": "Sciences physiques",
    "SVT": "Sciences de la vie et de la terre",
    "Ec": "Économie",
    "Ge": "Gestion",
    "TE": "Technologie",
    "Algo": "Algorithmique et programmation",
    "STI": "Systèmes et technologies de l'information",
    "Info": "Informatique",
    "SB": "Sciences biologiques",
    "SpSport": "Spécialité sport",
    "EP": "Éducation physique",
    "IT": "Italien",
    "All": "Allemand",
    "Esp": "Espagnol",
}

# Variantes d'écriture rencontrées dans le guide et le catalogue officiels.
ALIAS: dict[str, str] = {
    "AR": "A",
    "FR": "F",
    "ANG": "Ang",
    "Inf": "Info",
    "ECO": "Ec",
    "GEST": "Ge",
    "Spt": "SpSport",
    "Sp-sport": "SpSport",
    "ALL": "All",
    "ESP": "Esp",
}

SECTIONS: dict[str, str] = {
    "lettres": "Lettres",
    "mathematiques": "Mathématiques",
    "sciences_experimentales": "Sciences expérimentales",
    "economie_gestion": "Économie et gestion",
    "sciences_techniques": "Sciences techniques",
    "sciences_informatique": "Sciences de l'informatique",
    "sport": "Sport",
}


def canonique(code: str) -> str:
    """Code canonique d'une matière ; KeyError si elle est inconnue."""
    c = ALIAS.get(code, code)
    if c not in LIBELLES:
        raise KeyError(code)
    return c
