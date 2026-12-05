"""Réglage et mesure de l'outil `chercher_documents` (P5), sur questions_rag_v2.jsonl.

  uv run tawjih-eval rag cache --split dev      # dense top-20 + scores du reclasseur (top-10), une fois
  uv run tawjih-eval rag regler                 # seuils de preuve suffisante + reclassement conditionnel (dev)
  uv run tawjih-eval rag latence                # 5 / 10 / 20 candidats, reclasseur quantifié int8, sur 20 questions
  uv run tawjih-eval rag mesurer --split test   # aux jalons seulement : l'outil tel que réglé
  uv run tawjih-eval rag diagnostic             # où se perd la bonne source, étape par étape (dev seulement)

Critères (feuille de route) : rappel@5 ≥ 90 % ; 100 % des citations pointent vers une page qui contient
l'extrait cité ; abstention correcte ≥ 80 % ; p95 ≤ 1,5 s sans reclasseur, reclasseur sur ≤ 30 % des questions.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import statistics
import time
from pathlib import Path

from .donnees import RACINE

QUESTIONS = RACINE.parent / "tawjih-data" / "data" / "clean" / "questions_rag_v2.jsonl"
SORTIE = RACINE / "resultats" / "p5"


def questions(split: str) -> list[dict]:
    return [q for q in (json.loads(l) for l in QUESTIONS.read_text(encoding="utf-8").splitlines() if l.strip())
            if q.get("split", "dev") == split]


def bon(q: dict, p: dict) -> bool:
    return bool((q.get("code") and p.get("code") == q["code"])
                or (p.get("document") == q.get("document") and p.get("page") in (q.get("pages") or [])))


def cache(split: str, n_reclasser: int = 10) -> None:
    from tawjih import rag

    SORTIE.mkdir(parents=True, exist_ok=True)
    f = SORTIE / f"cache-{split}.jsonl"  # écrit au fil de l'eau : une reprise saute les questions déjà faites
    faits = {json.loads(l)["id"] for l in f.read_text("utf-8").splitlines() if l.strip()} if f.exists() else set()
    sortie = f.open("a", encoding="utf-8")
    lignes = []
    for q in questions(split):
        if q["id"] in faits:
            continue
        annee = rag.annee_demandee(q["question"])
        if annee is not None and annee not in rag.ANNEES_CORPUS and annee not in rag.ANNEES_SEUILS:
            sortie.write(json.dumps({"id": q["id"], "filtre_annee": annee, "passages": []}, ensure_ascii=False) + "\n")
            continue
        t0 = time.perf_counter()
        ps = rag._dense(q["question"], 20, annee)
        ms_dense = 1000 * (time.perf_counter() - t0)
        t0 = time.perf_counter()
        sc = rag.reclasser(q["question"], [((p.titre + "\n") if p.titre else "") + p.texte for p in ps[:n_reclasser]])
        ms_rec = 1000 * (time.perf_counter() - t0)
        lignes = {"id": q["id"], "ms_dense": round(ms_dense, 1), "ms_reclasseur": round(ms_rec, 1),
                       "passages": [{"document": p.document, "page": p.page, "code": p.code, "dense": p.score_dense,
                                     "reclasseur": (round(sc[i], 3) if i < len(sc) else None)}
                                    for i, p in enumerate(ps)]}
        sortie.write(json.dumps(lignes, ensure_ascii=False) + "\n")
        sortie.flush()
        print(f"{q['id']} {ms_dense:.0f} ms + {ms_rec:.0f} ms", flush=True)
    sortie.close()


def simuler(qs: list[dict], cache_: dict, s: dict) -> dict:
    """Ce que ferait chercher_documents avec ces seuils (à partir du cache, sans relancer les modèles)."""
    ok = rep = abst_ok = sans = reclasses = faux_abst = 0
    for q in qs:
        c = cache_[q["id"]]
        ps = c["passages"]
        if c.get("filtre_annee") or not ps:
            suffisant, top = False, []
        else:
            haut = ps[0]["dense"]
            if s["dense_bas"] < haut < s["dense_haut"]:
                reclasses += 1
                lus = sorted(ps[: s["n"]], key=lambda p: -(p["reclasseur"] if p["reclasseur"] is not None else -99))
                top = (lus + ps[s["n"]:])[:5]
                suffisant = lus[0]["reclasseur"] >= s["reclasseur"]
            else:
                top, suffisant = ps[:5], haut >= s["dense_haut"]
        if q["repondable"]:
            rep += 1
            trouve = any(bon(q, p) for p in top)
            ok += trouve
            faux_abst += not suffisant
        else:
            sans += 1
            abst_ok += not suffisant
    n = len(qs)
    return {"rappel5": ok / max(rep, 1), "abstention_correcte": abst_ok / max(sans, 1),
            "fausse_abstention": faux_abst / max(rep, 1), "part_reclassee": reclasses / max(n, 1), "n": n,
            "repondables": rep, "sans_reponse": sans}


def regler() -> dict:
    qs = questions("dev")
    cache_ = {l["id"]: l for l in map(json.loads, (SORTIE / "cache-dev.jsonl").read_text("utf-8").splitlines())}
    essais = []
    for h, b, r, n in itertools.product([x / 100 for x in range(50, 81, 2)], [x / 100 for x in range(30, 61, 2)],
                                        [-4, -3, -2, -1.5, -1, -0.5, 0, 0.5, 1], [5, 10]):
        if b >= h:
            continue
        s = {"dense_haut": h, "dense_bas": b, "reclasseur": r, "n": n}
        m = simuler(qs, cache_, s)
        essais.append((m, s))
    admissibles = [(m, s) for m, s in essais if m["abstention_correcte"] >= 0.8 and m["part_reclassee"] <= 0.3]
    cle = lambda ms: (ms[0]["rappel5"] - ms[0]["fausse_abstention"], -ms[0]["part_reclassee"], -ms[1]["n"])  # noqa: E731
    meilleur = max(admissibles or essais, key=cle)
    ref = {k: simuler(qs, cache_, s) for k, s in {
        "dense seul (jamais de reclasseur)": {"dense_haut": 0.0, "dense_bas": -1.0, "reclasseur": 0, "n": 5},
        "reclasseur toujours (top-10)": {"dense_haut": 9.0, "dense_bas": -1.0, "reclasseur": meilleur[1]["reclasseur"], "n": 10},
    }.items()}
    SORTIE.mkdir(parents=True, exist_ok=True)
    out = {"seuils": meilleur[1], "dev": meilleur[0], "admissibles": len(admissibles), "references": ref}
    (SORTIE / "reglage.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def latence(n_questions: int = 20) -> dict:
    from tawjih import rag

    qs = [q for q in questions("dev") if q["repondable"]][:n_questions]
    res: dict = {}
    for q in qs[:2]:  # chauffe
        rag.reclasser(q["question"], ["x"])
        rag.reclasser(q["question"], ["x"], quantifie=True)
    for nom, n, quant in [("dense seul", 0, False), ("reclasseur 5", 5, False), ("reclasseur 10", 10, False),
                          ("reclasseur 20", 20, False), ("reclasseur 5 int8", 5, True), ("reclasseur 10 int8", 10, True)]:
        ms, accord = [], 0
        for q in qs:
            t0 = time.perf_counter()
            ps = rag._dense(q["question"], max(n, 5), None)
            if n:
                sc = rag.reclasser(q["question"], [((p.titre + "\n") if p.titre else "") + p.texte for p in ps[:n]], quant)
                if quant:
                    sc_ref = rag.reclasser(q["question"], [((p.titre + "\n") if p.titre else "") + p.texte for p in ps[:n]])
                    accord += max(range(len(sc)), key=sc.__getitem__) == max(range(len(sc_ref)), key=sc_ref.__getitem__)
            ms.append(1000 * (time.perf_counter() - t0) if not quant else None)
            if quant:  # le temps du seul modèle quantifié
                t0 = time.perf_counter()
                rag.reclasser(q["question"], [((p.titre + "\n") if p.titre else "") + p.texte for p in ps[:n]], True)
                ms[-1] = 1000 * (time.perf_counter() - t0)
        ms.sort()
        res[nom] = {"p50_ms": round(ms[len(ms) // 2]), "p95_ms": round(ms[int(0.95 * (len(ms) - 1))]),
                    **({"meme_premier_que_fp32": f"{accord}/{len(qs)}"} if quant else {})}
        print(nom, res[nom], flush=True)
    (SORTIE / "latence.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def mesurer(split: str) -> dict:
    """L'outil réglé, de bout en bout (citations vérifiées contre le texte de la page en base)."""
    import psycopg

    from tawjih import rag

    qs = questions(split)
    ok = rep = abst_ok = sans = rec = cit_ok = cit_n = 0
    ms = []
    with psycopg.connect(rag.url_pg()) as conn:
        for q in qs:
            r = rag.chercher_documents(q["question"])
            ms.append(r.ms)
            rec += r.reclasse
            if q["repondable"]:
                rep += 1
                ok += any(bon(q, {"document": p.document, "page": p.page, "code": p.code}) for p in r.passages)
            else:
                sans += 1
                abst_ok += not r.suffisant
            for c in r.citations:
                cit_n += 1
                texte = conn.execute("SELECT texte FROM passages p JOIN documents d ON d.id = p.document_id "
                                     "WHERE p.id = %s AND d.nom = %s AND p.page IS NOT DISTINCT FROM %s",
                                     (c.passage_id, c.document, c.page)).fetchone()
                cit_ok += bool(texte and c.extrait in texte[0])
    ms.sort()
    out = {"split": split, "n": len(qs), "rappel5": ok / max(rep, 1), "abstention_correcte": abst_ok / max(sans, 1),
           "citations_valides": f"{cit_ok}/{cit_n}", "part_reclassee": rec / max(len(qs), 1),
           "p50_ms": ms[len(ms) // 2], "p95_ms": ms[int(0.95 * (len(ms) - 1))], "seuils": rag.SEUILS}
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / f"mesure-{split}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return out


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval rag")
    ap.add_argument("commande", choices=["cache", "regler", "latence", "mesurer", "diagnostic"])
    ap.add_argument("--split", default="dev", choices=["dev", "test"])
    a = ap.parse_args(argv)
    {"cache": lambda: cache(a.split), "regler": regler, "latence": latence, "mesurer": lambda: mesurer(a.split),
     "diagnostic": lambda: diagnostic("dev")}[a.commande]()  # dev seulement, quel que soit --split
    return 0


def diagnostic(split: str = "dev") -> dict:
    """Où se perd la bonne source, étape par étape (jamais sur le test : on ne lit pas ses erreurs une à une).

    Pour chaque question répondable :
    1. analyse / découpage : la bonne source existe-t-elle dans l'index (passage avec ce code, ou cette page) ?
    2. métadonnées : pour une question sur une filière, un passage porte-t-il ce code dans sa colonne `code` ?
    3. réécriture / filtre d'année : la requête servie est-elle filtrée vers d'autres documents ?
    4. recherche : rang de la première bonne source en dense (top 300) et en plein texte (top 300) ;
    5. sélection servie : est-elle dans les 5 passages rendus (seuils et reclassement conditionnel) ?
    """
    import collections

    import psycopg

    from tawjih import rag

    qs = [q for q in questions(split) if q["repondable"]]
    lignes = []
    with psycopg.connect(rag.url_pg()) as conn:
        for q in qs:
            if q.get("code"):
                ids = {i for (i,) in conn.execute("SELECT id FROM passages WHERE code = %s OR texte LIKE %s",
                                                  (q["code"], f"%{q['code']}%")).fetchall()}
                meta = bool(conn.execute("SELECT 1 FROM passages WHERE code = %s LIMIT 1", (q["code"],)).fetchone())
            else:
                ids = {i for (i,) in conn.execute(
                    "SELECT p.id FROM passages p JOIN documents d ON d.id = p.document_id WHERE d.nom = %s AND p.page = ANY(%s)",
                    (q.get("document"), q.get("pages") or [])).fetchall()}
                meta = None
            annee = rag.annee_demandee(q["question"])
            filtre = annee in rag.ANNEES_SEUILS
            dense = [p.id for p in rag._dense(q["question"], 300, annee)]
            mots = [m for m in re.findall(r"\w+", q["question"].lower()) if len(m) > 2]
            pt = [i for (i,) in conn.execute(
                "SELECT id FROM passages WHERE tsv @@ to_tsquery('simple', %(q)s) "
                "ORDER BY ts_rank(tsv, to_tsquery('simple', %(q)s)) DESC LIMIT 300",
                {"q": " | ".join(mots) or "_"}).fetchall()] if mots else []
            r = rag.chercher_documents(q["question"])
            rang = lambda liste: next((k + 1 for k, i in enumerate(liste) if i in ids), None)  # noqa: E731
            servi = any(p.id in ids for p in r.passages)
            genres = [g for (g,) in conn.execute(
                "SELECT genre FROM passages WHERE id = ANY(%s)", ([p.id for p in r.passages],)).fetchall()]
            rd = rang(dense)
            if not ids:
                cause = "absente_de_l_index"
            elif servi:
                cause = "ok"
            elif filtre and rd is None:
                cause = "filtre_annee"
            elif rd is not None and rd <= 20:
                cause = "classement_dense_6_20"
            elif rd is not None:
                cause = "classement_dense_21_300"
            elif rang(pt) is not None:
                cause = "vue_seulement_en_plein_texte"
            else:
                cause = "introuvable_dense_et_plein_texte"
            lignes.append({"id": q["id"], "type": "code" if q.get("code") else "page", "cause": cause,
                           "n_bonnes": len(ids), "meta_code": meta, "rang_dense": rd, "rang_plein_texte": rang(pt),
                           "servi": servi, "reclasse": r.reclasse, "suffisant": r.suffisant,
                           "genres_servis": dict(collections.Counter(genres))})
    par = collections.Counter(l["cause"] for l in lignes)
    par_type = {t: dict(collections.Counter(l["cause"] for l in lignes if l["type"] == t)) for t in ("code", "page")}
    rangs = [l["rang_dense"] for l in lignes if l["rang_dense"]]
    out = {"split": split, "n": len(lignes), "rappel5_servi": sum(l["servi"] for l in lignes) / max(len(lignes), 1),
           "causes": dict(par), "causes_par_type": par_type,
           "rappel_dense": {k: sum(1 for x in rangs if x <= k) / len(lignes) for k in (5, 10, 20, 50, 100, 300)},
           "fiches_dans_le_top5_des_questions_page": sum(l["genres_servis"].get("fiche_filiere", 0)
                                                        for l in lignes if l["type"] == "page"),
           "questions_page": sum(l["type"] == "page" for l in lignes)}
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / f"diagnostic-{split}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    (SORTIE / f"diagnostic-{split}.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes),
                                                      encoding="utf-8")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    return out
