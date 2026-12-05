"""Extrait l'historique des scores du dernier orienté (2023, 2024, 2025).

Entrée : data/raw/orientation.tn/sd_par_typbac_23_24_25.pdf
Sortie : data/interim/scores_2023_2025.csv — une ligne par (code, type de bac, année) :
  code, type_bac, annee, score, page

Le PDF est groupé par type de bac → université → établissement. On lit :
- les bandeaux (type de bac) dans les blocs de texte, déjà en ordre logique ;
- chaque ligne de filière par la position des mots : code à 5 chiffres à droite,
  scores dans les trois colonnes de gauche, repérées par l'en-tête « 2025 2024 2023 ».
Une case vide signifie : filière non ouverte à ce bac cette année, ou personne d'orienté.

Usage : uv run scripts/extraire_scores.py
"""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path

import pymupdf

from commun import TYPES_BAC, nombre

RACINE = Path(__file__).resolve().parent.parent
PDF = RACINE / "data/raw/orientation.tn/sd_par_typbac_23_24_25.pdf"
CSV = RACINE / "data/interim/scores_2023_2025.csv"
ANNEES = (2023, 2024, 2025)
CODE = re.compile(r"^\d{5}$")
NOMBRE = re.compile(r"^\d+(\.\d+)?$")


def bandeau_bac(texte: str) -> str | None:
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", texte)).strip()
    return TYPES_BAC.get(t)


def extraire(pdf: Path) -> list[dict]:
    doc = pymupdf.open(pdf)
    lignes: list[dict] = []
    bac = None
    colonnes: dict[int, float] = {}  # année → x du centre de la colonne
    for no, page in enumerate(doc, start=1):
        mots = page.get_text("words")  # x0, y0, x1, y1, texte, bloc, ligne, mot
        # Repères de colonnes : les en-têtes « 2025 », « 2024 », « 2023 ».
        for m in mots:
            if m[4] in {"2023", "2024", "2025"} and m[0] < page.rect.width / 2:
                colonnes[int(m[4])] = (m[0] + m[2]) / 2
        evenements: list[tuple[float, str, object]] = []
        for b in page.get_text("blocks"):
            if (t := bandeau_bac(b[4])) is not None:
                evenements.append((b[1], "bac", t))
        par_ligne: dict[tuple[int, int], list] = {}
        for m in mots:
            par_ligne.setdefault((m[5], m[6]), []).append(m)
        for ms in par_ligne.values():
            codes = [m for m in ms if CODE.match(m[4]) and m[0] > page.rect.width / 2]
            if codes:
                evenements.append((codes[0][1], "ligne", ms))
        # Les codes d'un même bloc partagent parfois un bloc : on reprend par y.
        for code_mot in [m for m in mots if CODE.match(m[4]) and m[0] > page.rect.width / 2]:
            evenements.append((code_mot[1], "code", code_mot))
        evenements.sort(key=lambda e: (e[0], e[1] != "bac"))
        vus: set[tuple[str, float]] = set()
        for y, genre, val in evenements:
            if genre == "bac":
                bac = val
                continue
            if genre != "code" or bac is None:
                continue
            code_mot = val
            cle = (code_mot[4], round(y))
            if cle in vus:
                continue
            vus.add(cle)
            # Les scores sont les nombres alignés verticalement sur ce code.
            meme_ligne = [
                m for m in mots
                if abs(((m[1] + m[3]) / 2) - ((code_mot[1] + code_mot[3]) / 2)) < 3
                and NOMBRE.match(m[4]) and m[0] < page.rect.width / 2
            ]
            for m in meme_ligne:
                x = (m[0] + m[2]) / 2
                annee = min(colonnes, key=lambda a: abs(colonnes[a] - x)) if colonnes else None
                if annee is None or abs(colonnes[annee] - x) > 40:
                    continue
                if not nombre(m[4]):  # 0 = case vide (personne d'orienté)
                    continue
                lignes.append(
                    {"code": code_mot[4], "type_bac": bac, "annee": annee,
                     "score": nombre(m[4]), "page": no}
                )
    return lignes


def main() -> None:
    lignes = extraire(PDF)
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["code", "type_bac", "annee", "score", "page"])
        w.writeheader()
        w.writerows(lignes)
    print(f"{len(lignes)} scores → {CSV.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
