"""Écarts appariés entre deux systèmes (mêmes cas) : bootstrap de la différence, IC 95 %."""

from __future__ import annotations

import json
import random
import sys

from . import noter, stats
from .benchmark import DOSSIER, _cas

PAIRES = [("llm_seul", "cascade_v4"), ("cascade_v4", "cascade"), ("bge_gele", "tfidf_seul"),
          ("bge_affine", "tfidf_seul"), ("bge_affine", "bge_gele"), ("llm_seul", "bge_affine")]


def ecarts(a: str, b: str, split: str, n: int = 2000) -> dict:
    cas = [c for c in _cas() if c.split == split]
    pa, pb = noter.charger_predictions(DOSSIER / f"{a}.jsonl"), noter.charger_predictions(DOSSIER / f"{b}.jsonl")
    la = noter.resumer(cas, pa)["_lignes"]
    lb = noter.resumer(cas, pb)["_lignes"]
    idx = list(range(len(cas)))
    mes = {
        "intention": lambda ls: stats.moyenne([float(l["r"]["intention"]) for l in ls]),
        "exact": lambda ls: stats.moyenne([float(l["exact"]) for l in ls]),
        "macro_f1": lambda ls: stats.macro_f1([l["paire"] for l in ls]),
    }
    out = {}
    r = random.Random(stats.GRAINE)
    for k, f in mes.items():
        d0 = f(la) - f(lb)
        tirs = []
        for _ in range(n if k != "macro_f1" else 500):
            s = [idx[r.randrange(len(idx))] for _ in idx]
            tirs.append(f([la[i] for i in s]) - f([lb[i] for i in s]))
        tirs.sort()
        out[k] = (round(d0, 3), round(tirs[int(0.025 * len(tirs))], 3), round(tirs[int(0.975 * len(tirs)) - 1], 3))
    return out


def main() -> int:
    split = sys.argv[1] if len(sys.argv) > 1 else "dev2"
    res = {f"{a} − {b}": ecarts(a, b, split) for a, b in PAIRES}
    for k, v in res.items():
        print(f"{k:28s} " + " · ".join(f"{m} {d:+.3f} [{lo:+.3f} ; {hi:+.3f}]" for m, (d, lo, hi) in v.items()))
    (DOSSIER / f"ecarts-{split}.json").write_text(json.dumps(res, indent=1) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
