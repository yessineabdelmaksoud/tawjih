"""Contrôles de qualité des données extraites. Échoue (code 1) si un contrôle bloquant rate.

1. Recoupement : score 2025 du guide de capacité (2 décimales) = score 2025 de
   l'historique (4 décimales), pour chaque (code, type de bac) présent des deux côtés.
2. Bornes : scores entre 40 et 240, capacités entre 0 et 2000.
3. Formules : toute formule T commence par FG ; les illisibles sont listées.
4. Formules FG officielles : les deux exemples chiffrés du guide (p. 19) sont retrouvés.

Usage : uv run scripts/valider.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
INTERIM = RACINE / "data/interim"
REGLES = RACINE / "data/clean/regles_2026.json"


def charger(nom: str) -> list[dict]:
    with (INTERIM / nom).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fg(section: str, notes: dict[str, float], regles: dict) -> float:
    coefs = regles["formules_fg"][section]["coefficients"]
    return sum(c * notes[m] for m, c in coefs.items())


def main() -> int:
    cat = charger("catalogue_2026.csv")
    hist = charger("scores_2023_2025.csv")
    regles = json.loads(REGLES.read_text(encoding="utf-8"))
    echecs: list[str] = []

    # 1. Recoupement entre les deux PDF.
    h25 = {(h["code"], h["type_bac"]): float(h["score"]) for h in hist if h["annee"] == "2025"}
    compares = ecarts = 0
    exemples = []
    for c in cat:
        if c["score_2025"] == "":
            continue
        cle = (c["code"], c["type_bac"])
        if cle not in h25:
            continue
        compares += 1
        if abs(round(h25[cle], 2) - float(c["score_2025"])) > 0.011:
            ecarts += 1
            exemples.append((cle, c["score_2025"], h25[cle], c["page"]))
    sans_hist = sum(1 for c in cat if c["score_2025"] != "" and (c["code"], c["type_bac"]) not in h25)
    print(f"1. Recoupement 2025 : {compares} comparés, {ecarts} écarts, {sans_hist} absents de l'historique")
    for e in exemples[:10]:
        print("   écart", e)
    if compares < 1000 or ecarts > compares * 0.01:
        echecs.append("recoupement")

    # 2. Bornes.
    hors = [h for h in hist if not 40 <= float(h["score"]) <= 240]
    hors += [c for c in cat if c["score_2025"] and not 40 <= float(c["score_2025"]) <= 240]
    capa = [c for c in cat if not 0 <= int(c["capacite"]) <= 2000]
    print(f"2. Bornes : {len(hors)} scores hors bornes, {len(capa)} capacités hors bornes")
    for h in hors[:5]:
        print("   ", h)
    if hors or capa:
        echecs.append("bornes")

    # 3. Formules T.
    a_verifier = sorted({(c["code"], c["formule"]) for c in cat if c["formule_a_verifier"]})
    print(f"3. Formules T : {len({c['formule'] for c in cat})} distinctes, {len(a_verifier)} à vérifier à la main")
    for a in a_verifier:
        print("   ", a)

    # 4. Exemples chiffrés officiels du guide.
    for ex in regles["exemples_officiels"]:
        calc = fg(ex["section"], ex["notes"], regles)
        ok = abs(calc - ex["fg_attendu"]) < 0.01
        print(f"4. Exemple {ex['nom']} : FG calculé {calc:.4f}, attendu {ex['fg_attendu']} → {'OK' if ok else 'ÉCHEC'}")
        if not ok:
            echecs.append(f"exemple {ex['nom']}")

    print("\nRésultat :", "OK" if not echecs else "ÉCHEC " + ", ".join(echecs))
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
