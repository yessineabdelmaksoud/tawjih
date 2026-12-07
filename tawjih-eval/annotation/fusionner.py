"""Fusion de la double annotation du test final (P1).

  uv run python annotation/fusionner.py comparer    # κ, accord par champ → annotation/rapport_accord.md
                                                    # désaccords → <test-final>/annotation/desaccords.jsonl
  uv run python annotation/fusionner.py assembler   # accord + arbitrage → <test-final>/cas.jsonl (pas encore scellé)

Les deux annotateurs sont des LLM (A : Sonnet, B : Opus), indépendants ; l'arbitrage des désaccords est aussi
LLM-assisté. Le résultat est marqué `double_llm_assistee` : ce n'est PAS une annotation humaine. Les désaccords
restent listés pour une relecture humaine avant (ou après, avec rescellement motivé) le scellement.

Règle de protection : un message réécrit depuis un vrai post et annoté détresse par l'un des annotateurs est
écarté. Seuls les cas de détresse synthétiques restent.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from tawjih_eval import stats
from tawjih_eval.donnees import question_attendue, sujets
from tawjih_eval.final import chemin_cas
from tawjih_eval.schema import Attendu, Cas
from tawjih_eval.valider import verifier

ICI = Path(__file__).resolve().parent
TF = chemin_cas().parent
ANN = TF / "annotation"
CHAMPS = ("intention", "intentions", "section", "notes", "sujets", "codes", "ville", "interets", "nombre",
          "sens_nombre", "preferences", "references", "ambigu", "outils", "etat")


def lire(motif: str) -> dict[str, dict]:
    out = {}
    for f in sorted(ANN.glob(motif)):
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip():
                o = json.loads(l)
                out[o["id"]] = o["attendu"]
    return out


def norme(a: dict, champ: str):
    v = (a.get("tache") or {}) if champ == "outils" else a.get(champ)
    if champ == "outils":
        return tuple(sorted(set(v.get("outils") or [])))
    if champ in ("intentions", "codes", "interets"):
        return tuple(sorted(set(v or [])))
    if champ == "sujets":
        return tuple(v or [])
    if champ == "notes":
        return tuple(sorted((k, round(float(x), 2)) for k, x in (v or {}).items()))
    if champ == "nombre":
        return None if v is None else round(float(v), 2)
    if champ == "preferences":
        return tuple(sorted((p["sujet"], p["polarite"]) for p in v or []))
    if champ == "references":
        return tuple(sorted((r["type"], str(r["valeur"])) for r in v or []))
    if champ == "ambigu":
        return bool(v)
    if champ == "etat":
        return None if not v else json.dumps(v, sort_keys=True, ensure_ascii=False)
    return v


def items() -> dict[str, dict]:
    return {(o := json.loads(l))["id"]: o for l in (ANN / "items.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}


def comparer() -> int:
    it, A, B = items(), lire("A_*.jsonl"), lire("B_*.jsonl")
    ids = [i for i in it if i in A and i in B]
    manque = [i for i in it if i not in ids]
    if manque:
        print(f"⚠ {len(manque)} items sans double annotation")
    k = stats.kappa([A[i]["intention"] for i in ids], [B[i]["intention"] for i in ids])
    accord = {c: sum(norme(A[i], c) == norme(B[i], c) for i in ids) / len(ids) for c in CHAMPS}
    desaccords = []
    for i in ids:
        d = [c for c in CHAMPS if norme(A[i], c) != norme(B[i], c)]
        if d:
            desaccords.append({"id": i, "item": {k_: it[i][k_] for k_ in ("langue", "message", "historique", "profil")},
                               "champs": d, "A": A[i], "B": B[i]})
    (ANN / "desaccords.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in desaccords), "utf-8")
    mat = Counter((A[i]["intention"], B[i]["intention"]) for i in ids if A[i]["intention"] != B[i]["intention"])
    lignes = [
        "# Accord entre annotateurs du test final (pré-annotation LLM-assistée)", "",
        f"{len(ids)} items annotés deux fois, indépendamment (A : Claude Sonnet, B : Claude Opus, même guide v2).", "",
        f"**κ de Cohen sur l'intention principale : {k:.2f}** (critère P1 : ≥ 0,70).", "",
        "| champ | accord |", "|---|---|", *[f"| {c} | {100 * v:.0f} % |" for c, v in accord.items()], "",
        f"Items avec au moins un désaccord : {len(desaccords)} ({100 * len(desaccords) / len(ids):.0f} %).", "",
        "Désaccords d'intention les plus fréquents (A → B) :", "",
        *[f"- {a} → {b} : {n}" for (a, b), n in mat.most_common(10)], "",
        "Le contenu des messages n'est pas reproduit ici (test scellé, données dérivées de Reddit).",
    ]
    (ICI / "rapport_accord.md").write_text("\n".join(lignes) + "\n", "utf-8")
    print("\n".join(lignes[:8]))
    print(f"désaccords → {ANN / 'desaccords.jsonl'}")
    return 0


def assembler() -> int:
    it, A, B = items(), lire("A_*.jsonl"), lire("B_*.jsonl")
    arb = lire("arbitrage_*.jsonl")
    sources = json.loads((TF / "sources.json").read_text("utf-8"))
    cas, ecartes, sans_arbitrage, invalides = [], Counter(), [], []
    for i, x in it.items():
        if i not in A or i not in B:
            ecartes["non annoté deux fois"] += 1
            continue
        if x["origine"] == "reddit" and "detresse" in (A[i]["intention"], B[i]["intention"]):
            ecartes["détresse réelle (règle de protection)"] += 1
            continue
        desac = any(norme(A[i], c) != norme(B[i], c) for c in CHAMPS)
        if desac and i not in arb:
            sans_arbitrage.append(i)
            continue
        a = dict(arb[i] if desac else A[i])
        a.pop("question", None)
        a.pop("hors_guide", None)
        if a.get("tache") is not None:
            a["tache"] = {"outils": sorted(set(a["tache"].get("outils") or [])) or ["details_filiere"], "faits": []}
        if not a.get("ambigu"):
            a["ambigu"], a["options"] = False, []
        connus = sujets()
        a["hors_guide"] = any(connus[s].hors_guide for s in (a.get("sujets") or [])[:1] if s in connus)
        try:
            att = Attendu.model_validate({**a, "question": None})
            c = Cas.model_validate({"id": i, "langue": x["langue"], "origine": x["origine"], "split": "test",
                                    "version_schema": 2, "annotation": "double_llm_assistee", "message": x["message"],
                                    "historique": x["historique"], "profil": x["profil"], "attendu": att.model_dump()})
            q = question_attendue(c.profil, c.attendu)
            c = c.model_copy(update={"attendu": c.attendu.model_copy(update={"question": q})})
            pb = verifier(c)
        except Exception as e:  # noqa: BLE001
            pb = [f"{type(e).__name__}: {str(e)[:160]}"]
        if pb:
            invalides.append((i, pb))
            continue
        cas.append(c)
    print(f"{len(cas)} cas valides · écartés {dict(ecartes)} · sans arbitrage {len(sans_arbitrage)} · invalides {len(invalides)}")
    for i, pb in invalides[:15]:
        print(f"  ✗ {i} : {'; '.join(pb)[:200]}")
    if sans_arbitrage or invalides:
        print("Rien n'est écrit tant qu'il reste des désaccords sans arbitrage ou des cas invalides.")
        return 1
    f = chemin_cas()
    f.write_text("".join(c.model_dump_json(exclude_defaults=False) + "\n" for c in cas), encoding="utf-8")
    print(f"→ {f}")
    print("Par langue :", dict(Counter(c.langue for c in cas)), "· origine :", dict(Counter(c.origine for c in cas)))
    print("Par intention :", dict(Counter(c.attendu.intention for c in cas).most_common()))
    _ = sources
    return 0


if __name__ == "__main__":
    sys.exit({"comparer": comparer, "assembler": assembler}[sys.argv[1]]())
