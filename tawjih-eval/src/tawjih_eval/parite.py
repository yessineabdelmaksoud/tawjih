"""Parité de /api/chat (P2) : la question que le serveur POSE réellement (première carte de clarification des
gabarits) contre la question attendue, à côté de la question de la politique NLU (ce que le front utilisait).

  uv run tawjih-eval parite [--split dev2] [--mode cascade|cascade_llm|llm_seul]

Chaque cas est rejoué dans une mémoire vierge : profil du cas → faits confirmés, historique → tours, puis un tour.
"""

from __future__ import annotations

import argparse
import json
import time

from .donnees import RACINE, cas_valides
from .predire import systeme
from .stats import bootstrap, moyenne


def rejouer(c, comprendre) -> dict:
    from tawjih.chat import faits as F
    from tawjih.chat.memoire import MemoireRAM
    from tawjih.chat.service import RequeteChat, tour

    mem = MemoireRAM()
    e = mem.creer_eleve()
    conv = mem.creer_conversation(e)
    p = c.profil
    if p.section:
        F.choisir(mem, e, "section", p.section)
    for m, n in p.notes.items():
        F.choisir(mem, e, f"note:{m}", float(n))
    for i in p.interets:
        F.choisir(mem, e, f"interet:{i}", True)
    for t in c.historique:
        mem.ajouter_tour(conv.id, t.role, t.texte, None)
    vu = {}

    def espion(m, h, pr):
        vu["c"] = comprendre(m, h, pr)
        return vu["c"]

    t0 = time.perf_counter()
    r = tour(RequeteChat(message=c.message, eleve_id=e, conversation_id=conv.id), mem, comprendre=espion)
    ms = 1000 * (time.perf_counter() - t0)
    posee = next((b.mode for b in r.blocs if b.type == "clarif"), None)
    cc = vu.get("c")
    return {"id": c.id, "intention": r.debug.intention if r.debug else (cc.intention if cc else None),
            "question_posee": posee, "question_politique": cc.question if cc else None,
            "blocs": [b.type for b in r.blocs], "ms": round(ms, 1)}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval parite")
    ap.add_argument("--split", choices=["dev", "dev2"], default="dev2")
    ap.add_argument("--mode", default="v5", choices=["regles", "cascade", "cascade_llm", "llm_seul", "v5", "v5_llm"])
    a = ap.parse_args(argv)
    comprendre = systeme(a.mode)
    if comprendre is None:
        return 1
    cas = [c for c in cas_valides() if c.split == a.split]
    lignes = [rejouer(c, comprendre) for c in cas]
    att = {c.id: c.attendu for c in cas}
    ok_i = [float(l["intention"] == att[l["id"]].intention) for l in lignes]
    ok_qp = [float(l["question_posee"] == att[l["id"]].question) for l in lignes]
    ok_qn = [float(l["question_politique"] == att[l["id"]].question) for l in lignes]
    accord = [float(l["question_posee"] == l["question_politique"]) for l in lignes]
    ms = sorted(l["ms"] for l in lignes)
    res = {
        "split": a.split, "mode": a.mode, "n": len(lignes),
        "intention": [moyenne(ok_i), *bootstrap(ok_i, moyenne)],
        "question_posee_par_api_chat": [moyenne(ok_qp), *bootstrap(ok_qp, moyenne)],
        "question_politique_nlu": [moyenne(ok_qn), *bootstrap(ok_qn, moyenne)],
        "accord_gabarits_politique": moyenne(accord),
        "ms_p50": ms[len(ms) // 2], "ms_p95": ms[int(0.95 * (len(ms) - 1))],
    }
    dossier = RACINE / "resultats" / "p2"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / f"parite-{a.split}-{a.mode}.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    (dossier / f"parite-{a.split}-{a.mode}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    f = lambda v: f"{100 * v[0]:.0f} % [{100 * v[1]:.0f}–{100 * v[2]:.0f}]"
    print(f"{a.split} · {a.mode} · {res['n']} cas")
    print(f"  intention                  {f(res['intention'])}")
    print(f"  question posée (/api/chat) {f(res['question_posee_par_api_chat'])}")
    print(f"  question de la politique   {f(res['question_politique_nlu'])}")
    print(f"  accord gabarits/politique  {100 * res['accord_gabarits_politique']:.0f} %")
    print(f"  latence tour p50 {res['ms_p50']} ms · p95 {res['ms_p95']} ms")
    return 0
