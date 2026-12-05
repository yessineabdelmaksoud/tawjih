"""Prépare les candidats du test final de tawjih-eval (P1) à partir de posts Reddit JAMAIS utilisés.

Exclus : les sources des cas dev/dev2, les 1 500 posts des lots d'entraînement du NLU, les posts signalés en
détresse (jamais mêlés aux données d'orientation), les posts sans question d'élève, et les quasi-doublons
(Jaccard ≥ 0,5 sur les mots) d'un post exclu ou d'un autre candidat. Tirage stratifié par langue, graine fixe.

Sortie (ignorée par git) : data/interim/test-final/
  candidats.jsonl   {id, langue, titre, texte}       ← entrée de la réécriture (LLM-assistée)
  lexique.md        vocabulaire fermé des annotateurs (sujets, matières, villes, intérêts, outils)

  uv run python scripts/preparer_test_final.py
"""

from __future__ import annotations

import glob
import json
import random
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
REDDIT = RACINE / "data/interim/reddit"
SORTIE = RACINE / "data/interim/test-final"
GRAINE = 2027
QUOTAS = {"arabizi": 140, "en": 100, "mixte": 75, "fr": 35, "darja_arabe": 11, "arabe_standard": 10}
LANGUE = {"darja_arabe": "darja", "arabe_standard": "darja"}


def mots(t: str) -> set[str]:
    return set(re.findall(r"\w{3,}", t.lower()))


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def main() -> int:
    sources = set(json.loads((REDDIT / "cas_reddit_sources.json").read_text()).values())
    entrainement = {json.loads(l)["id"] for f in glob.glob(str(REDDIT / "annotation_nlu/lot_*_entree.jsonl"))
                    for l in open(f, encoding="utf-8") if l.strip()}
    detresse = set(json.loads((REDDIT / "Tunisia_detresse_signales.json").read_text())["ids"])
    classes = {(o := json.loads(l))["id"]: o for l in open(REDDIT / "Tunisia_classes.jsonl", encoding="utf-8")}
    retenus = [json.loads(l) for l in open(REDDIT / "Tunisia_retenus.jsonl", encoding="utf-8")]
    exclus = sources | entrainement | detresse
    sac = {r["id"]: mots(r["titre"] + " " + r["texte"][:600]) for r in retenus}
    sacs_exclus = [sac[i] for i in exclus if i in sac]

    libres = [r for r in retenus if r["id"] not in exclus and classes.get(r["id"], {}).get("question_eleve")]
    r_ = random.Random(GRAINE)
    r_.shuffle(libres)
    choisis, vus, par_langue = [], [], {k: 0 for k in QUOTAS}
    for r in libres:
        lg = classes[r["id"]]["langue"]
        if lg not in QUOTAS or par_langue[lg] >= QUOTAS[lg]:
            continue
        s = sac[r["id"]]
        if any(jaccard(s, x) >= 0.5 for x in sacs_exclus) or any(jaccard(s, x) >= 0.5 for x in vus):
            continue
        vus.append(s)
        par_langue[lg] += 1
        choisis.append({"id": r["id"], "langue": LANGUE.get(lg, lg), "titre": r["titre"], "texte": r["texte"][:2500]})
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "candidats.jsonl").write_text(
        "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in choisis), encoding="utf-8")
    print(f"{len(choisis)} candidats (sur {len(libres)} libres) : {par_langue}")

    sys.path.insert(0, str(RACINE.parent / "tawjih-api/src"))
    from tawjih.moteur import matieres
    from tawjih.nlu import VILLES, sujets

    lex = ["# Lexique fermé des annotateurs du test final", "",
           "## Sujets (`sujets`, `preferences[].sujet`, `references[].valeur` si type=sujet) : clé — libellé", ""]
    lex += [f"- `{k}` — {s.libelle}" + (" (HORS GUIDE 2026)" if s.hors_guide else "") for k, s in sujets().items()]
    lex += ["", "## Matières (`notes`) : code — libellé", ""] + [f"- `{k}` — {v}" for k, v in matieres.LIBELLES.items()]
    lex += ["", "## Sections du bac (`section`)", ""] + [f"- `{k}` — {v}" for k, v in matieres.SECTIONS.items()]
    lex += ["", "## Villes (`ville`), en français", "", ", ".join(sorted(VILLES))]
    lex += ["", "## Intérêts (`interets`)", "", "tech, science, sante, business, creativite, aider, langues, sport"]
    lex += ["", "## Outils (`tache.outils`)", "",
            "calcul_score, admission, recherche_guide, recommandations, comparaison, details_filiere, soutien"]
    (SORTIE / "lexique.md").write_text("\n".join(lex) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
