"""Assemble le jeu d'entraînement du NLU (intention) depuis les annotations des sous-agents.

Entrées (hors git, data/interim/reddit/annotation_nlu/) :
  lot_XX_sortie.jsonl     messages réécrits depuis des posts r/Tunisia 2020–2025 (jamais 2026 : le test vient de
                          2026), hors posts de détresse et hors posts déjà utilisés dans tawjih-eval ;
  synthetique_sortie.jsonl  classes rares écrites de toutes pièces (détresse, salutation, hors sujet, inconnue).
Sortie (versionnée, sans identifiant Reddit) : data/clean/nlu_entrainement.jsonl
  {"message", "langue", "intention", "origine": "reddit_reecrit" | "synthetique"}

Règle de protection : un message réécrit depuis un vrai post et étiqueté `detresse` par l'annotateur est écarté.
Aucune souffrance réelle n'entre dans les données ; la classe détresse vient uniquement des messages synthétiques.

Contrôles : intention connue, pas de lien ni de pseudo, pas de doublon, aucun message identique à un cas
d'évaluation (dev ou test).

    uv run scripts/assembler_nlu.py
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DOSSIER = RACINE / "data/interim/reddit/annotation_nlu"
SORTIE = RACINE / "data/clean/nlu_entrainement.jsonl"
EVAL = RACINE.parent / "tawjih-eval" / "cas"

INTENTIONS = {"salutation", "calcul_score", "question_admission", "info_filiere", "comparaison", "recommandations",
              "decouverte", "explorer", "detresse", "hors_sujet", "inconnue"}
LANGUES = {"arabizi", "darja", "fr", "en", "mixte"}
IDENTIFIANT = re.compile(r"https?://|www\.|\bu/\w+|\br/\w+|@\w{3,}", re.I)


def cle(m: str) -> str:
    return re.sub(r"\W+", " ", m.lower()).strip()


def main() -> None:
    eval_msgs = {cle(json.loads(l)["message"]) for f in EVAL.glob("*.jsonl") for l in f.open(encoding="utf-8")
                 if l.strip()}
    lignes, rejets = [], Counter()
    vus: set[str] = set()
    sources = [(f, "reddit_reecrit") for f in sorted(DOSSIER.glob("lot_*_sortie.jsonl"))]
    sources += [(f, "synthetique") for f in sorted(DOSSIER.glob("synthetique*_sortie.jsonl"))]
    for f, origine in sources:
        for l in f.open(encoding="utf-8"):
            if not l.strip():
                continue
            x = json.loads(l)
            if x.get("ignore"):
                rejets["ignoré par l'annotateur"] += 1
                continue
            m = (x.get("message") or "").strip()
            if x.get("intention") == "detresse" and origine != "synthetique":
                rejets["détresse réelle écartée"] += 1
            elif x.get("intention") not in INTENTIONS:
                rejets["intention inconnue"] += 1
            elif IDENTIFIANT.search(m):
                rejets["lien ou pseudo"] += 1
            elif cle(m) in eval_msgs:
                rejets["identique à un cas d'évaluation"] += 1
            elif cle(m) in vus or not cle(m):
                rejets["doublon ou vide"] += 1
            else:
                vus.add(cle(m))
                lignes.append({"message": m, "langue": x.get("langue") if x.get("langue") in LANGUES else "mixte",
                               "intention": x["intention"], "origine": origine})
    if len(lignes) < 100:
        sys.exit(f"trop peu de messages ({len(lignes)}) : annotations manquantes ?")
    SORTIE.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    print(f"{len(lignes)} messages → {SORTIE.relative_to(RACINE)} ; rejets : {dict(rejets)}")
    print("intentions :", dict(Counter(l["intention"] for l in lignes).most_common()))
    print("langues    :", dict(Counter(l["langue"] for l in lignes).most_common()))
    print("origines   :", dict(Counter(l["origine"] for l in lignes)))


if __name__ == "__main__":
    main()
