"""Normalisation des messages d'élèves (darja, arabizi, français, anglais) et motifs de mots."""

from __future__ import annotations

import re
import unicodedata

from .nombres import convertir

_CHIFFRES_ARABES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ARABE = re.compile(r"[؀-ۿ]")


def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni signes diacritiques arabes, lettres arabes unifiées
    (أ إ آ → ا, ى → ي, ة → ه), chiffres en ASCII, virgule décimale (latine ou arabe) → point."""
    t = unicodedata.normalize("NFKC", texte).translate(_CHIFFRES_ARABES).lower()
    t = "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    t = unicodedata.normalize("NFC", t)
    t = t.replace("ـ", "")  # tatweel
    t = re.sub("[أإآٱ]", "ا", t).replace("ى", "ي").replace("ة", "ه")
    t = re.sub(r"[’`´]", "'", t)
    t = re.sub(r"(\d)[,٫،](\d)", r"\1.\2", t)  # virgule, séparateur décimal arabe (U+066B), virgule arabe
    return re.sub(r"\s+", " ", convertir(t)).strip()


def _arabe(alias: str) -> str:
    a = re.sub("[أإآ]", "ا", alias).replace("ى", "ي").replace("ة", "ه")
    return a[2:] if a.startswith("ال") and len(a) > 4 else a


def mot(*alias: str) -> re.Pattern[str]:
    """Motif qui trouve un des alias comme mot entier dans un texte normalisé.

    Les alias sont des fragments de regex. En arabe, l'article et les préfixes collés
    (و ف ب ل ك + ال, لل) sont permis ; en caractères latins, l'article collé de l'arabizi
    (l', l, el, w : « lpharma », « wl phy »)."""
    latins = [a for a in alias if not _ARABE.search(a)]
    arabes = [_arabe(a) for a in alias if _ARABE.search(a)]
    parties = []
    if latins:
        parties.append(r"(?<![\w'])(?:l'|l|el|w)?(?:" + "|".join(latins) + r")(?![\w])")
    if arabes:
        parties.append(r"(?<![\w])(?:[وفبلك]?ال|لل|[وفبل])?(?:" + "|".join(arabes) + r")(?![\w])")
    return re.compile("|".join(parties))


def effacer(texte: str, debut: int, fin: int) -> str:
    """Remplace un passage par des espaces (les positions des autres mots ne bougent pas)."""
    return texte[:debut] + " " * (fin - debut) + texte[fin:]
