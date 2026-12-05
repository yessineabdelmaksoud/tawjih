"""Benchmark NLU de P1 : mêmes cas (dev, dev2), mêmes mesures, une ligne par système.

  uv run tawjih-eval benchmark executer regles cascade tfidf_seul      # locaux, secondes
  uv run tawjih-eval benchmark executer llm_seul                       # LLM pour chaque message (quota gratuit : lent)
  uv run tawjih-eval benchmark executer cascade_v4                     # rejoue les réponses LLM de llm_seul
  uv run tawjih-eval benchmark executer bge_gele bge_affine            # après tawjih-data/scripts/benchmark_encodeurs.py
  uv run tawjih-eval benchmark rapport                                 # tableau → resultats/p1/benchmark.md et .json

Systèmes :
  regles       règles seules (tawjih.nlu.comprendre)
  tfidf_seul   intention du classifieur TF-IDF pour chaque message, extraction par les règles
  cascade      cascade v4 sans LLM : règles sûres → classifieur sûr → repli
  llm_seul     extraction structurée complète par le LLM (TAWJIH_LLM_MODELE), règles en cas d'échec
  cascade_v4   cascade complète ; l'étage LLM rejoue la réponse enregistrée par llm_seul pour le même message
               (même modèle, même invite, température 0) : pas de second appel, latence LLM comptée
  bge_gele     BGE-M3 gelé + régression logistique (intention), extraction par les règles
  bge_affine   BGE-M3 dont les 4 dernières couches sont affinées + tête linéaire (intention), extraction par les règles

Coût pour 1 000 messages : prix public de LiteLLM pour le modèle (l'offre gratuite ne facture rien mais
utilise les données : voir README). Latence : NLU seul, attente de quota déduite, CPU de la machine de mesure.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from tawjih.nlu import ProfilConnu, Tour

from . import noter, stats
from .donnees import RACINE, cas_valides
from .predire import predire, systeme

DOSSIER = RACINE / "resultats" / "p1"
SPLITS = ("dev", "dev2")
ORDRE = ("regles", "tfidf_seul", "cascade", "bge_gele", "bge_affine", "llm_seul", "cascade_v4")


def _cas():
    return [c for c in cas_valides() if c.split in SPLITS]


def _ecrire(nom: str, lignes: list[dict], meta: dict) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    (DOSSIER / f"{nom}.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), "utf-8")
    (DOSSIER / f"{nom}.meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"{nom} : {len(lignes)} prédictions → {DOSSIER / (nom + '.jsonl')}")


def _meta_llm() -> dict:
    from tawjih import llm

    m = llm.MESURES.resume().get("nlu", {})
    return {"modele": llm.modele(), "secours": llm.secours(), **{k: m.get(k, 0) for k in
            ("appels", "echecs", "secondes", "jetons", "cout_usd")},
            "reponses_par_modele": m.get("par_modele", {})}  # un passage mêlant deux modèles doit se voir


def avec_intention_imposee(intentions: dict[str, dict]):
    """Compréhension dont l'intention vient d'un modèle externe (fichier), extraction par les règles."""
    from tawjih.nlu import cascade

    index = {c.message: c.id for c in _cas()}

    def comprendre(m, h, p):
        x = intentions[index[m]]
        r = cascade._avec_intention(m, h, p, x["intention"], "classifieur", x.get("confiance"))
        return r.model_copy(update={"alerte_detresse": bool(x.get("alerte")) and x["intention"] != "detresse"})

    return comprendre


def executer(nom: str) -> int:
    cas = _cas()
    if nom in ("regles", "cascade"):
        f = systeme(nom)
        if f is None:
            return 1
        _ecrire(nom, predire(cas, f), {})
        return 0
    if nom == "tfidf_seul":
        from tawjih.nlu import cascade

        def f(m, h, p):
            pr = cascade.probabilites(m)
            k = max(pr, key=pr.get)
            return cascade._avec_intention(m, h, p, k, "classifieur", pr[k])

        _ecrire(nom, predire(cas, f), {})
        return 0
    if nom == "llm_seul":
        from tawjih.nlu import llm as nlu_llm

        if systeme("llm_seul") is None:
            return 1
        from tawjih.nlu import comprendre as regles

        cache: list[dict] = []

        def f(m, h, p):
            t0 = time.perf_counter()
            from tawjih import llm

            att0 = sum(c.attente for c in llm.MESURES.par_tache.values())
            x = nlu_llm.comprendre(m, h, p)
            att1 = sum(c.attente for c in llm.MESURES.par_tache.values())
            cache.append({"message": m, "llm": None if x is None else x.model_dump(),
                          "ms": round(1000 * (time.perf_counter() - t0 - (att1 - att0)), 1)})
            return x or regles(m, h, p)

        lignes = predire(cas, f)
        _ecrire(nom, lignes, {**_meta_llm(), "part_llm": 1.0})
        (DOSSIER / "cache-llm.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cache), "utf-8")
        return 0
    if nom == "cascade_v4":
        from tawjih.nlu import Comprehension, cascade

        f_cache = DOSSIER / "cache-llm.jsonl"
        if not f_cache.exists():
            print("Lance d'abord `benchmark executer llm_seul` : cascade_v4 rejoue ses réponses.")
            return 1
        cache = {(o := json.loads(l))["message"]: o for l in f_cache.read_text("utf-8").splitlines() if l.strip()}
        routes: list[float] = []

        def etage(m, h, p):
            o = cache[m]
            routes.append(o["ms"])
            time.sleep(o["ms"] / 1000)  # latence réelle de l'appel enregistré
            return None if o["llm"] is None else Comprehension.model_validate(o["llm"])

        cascade.etage_llm.comprendre = etage
        lignes = predire(cas, lambda m, h, p: cascade.comprendre(m, h, p, avec_llm=True))
        meta_llm = json.loads((DOSSIER / "llm_seul.meta.json").read_text("utf-8"))
        part = len(routes) / len(cas)
        _ecrire(nom, lignes, {"modele": meta_llm["modele"], "part_llm": round(part, 3),
                              "appels": len(routes), "rejoue_depuis": "llm_seul",
                              "jetons": round(meta_llm["jetons"] * part), "cout_usd": meta_llm["cout_usd"] * part})
        return 0
    if nom in ("bge_gele", "bge_affine"):
        f_int = DOSSIER / f"intentions-{nom}.jsonl"
        if not f_int.exists():
            print(f"{f_int} absent : lance tawjih-data/scripts/benchmark_encodeurs.py (uv sync --extra rag).")
            return 1
        ints = {(o := json.loads(l))["id"]: o for l in f_int.read_text("utf-8").splitlines() if l.strip()}
        lignes = predire(cas, avec_intention_imposee(ints))
        for l in lignes:  # latence = encodeur (mesurée à part, message par message) + règles
            l["ms"] = round(l["ms"] + ints[l["id"]]["ms"], 1)
        meta = json.loads((DOSSIER / f"intentions-{nom}.meta.json").read_text("utf-8"))
        _ecrire(nom, lignes, meta)
        return 0
    print(f"Système inconnu : {nom}")
    return 1


def rapport() -> int:
    cas = _cas()
    lignes_md = [
        "| système | split | intention [IC 95 %] | macro-F1 | question | exact [IC 95 %] | F1 slots | détresse | "
        "fausses alertes | p50 / p95 ms | échecs | part LLM | $ / 1 000 msg |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    tout = {}
    for nom in ORDRE:
        f = DOSSIER / f"{nom}.jsonl"
        if not f.exists():
            continue
        preds = noter.charger_predictions(f)
        meta = json.loads((DOSSIER / f"{nom}.meta.json").read_text("utf-8"))
        tout[nom] = {"meta": meta}
        for sp in SPLITS:
            cs = [c for c in cas if c.split == sp]
            r = noter.resumer(cs, preds)
            n = len(cs)
            cout = meta.get("cout_usd", 0) / len(cas) * 1000 if meta.get("cout_usd") else 0.0
            echecs = r["echecs"]
            tout[nom][sp] = {k: v for k, v in r.items() if not k.startswith("_")}
            lignes_md.append(
                f"| {nom} | {sp} ({n}) | {noter.pct(r['intention'])} {noter.ic(r['intention_ic'])} | "
                f"{r['macro_f1']:.2f} | {noter.pct(r['question'])} | {noter.pct(r['exact'])} {noter.ic(r['exact_ic'])} | "
                f"{r['f1_slots']:.2f} | {r['detresse_rappel'][0]}/{r['detresse_rappel'][1]} | {r['fausses_alertes']} | "
                f"{r['latence_p50_ms']:.0f} / {r['latence_p95_ms']:.0f} | {echecs} ({100 * echecs / n:.0f} %) | "
                f"{100 * meta.get('part_llm', 0):.0f} % | {cout:.3f} |"
            )
    texte = "\n".join(lignes_md)
    print(texte)
    (DOSSIER / "benchmark.md").write_text(texte + "\n", "utf-8")
    (DOSSIER / "benchmark.json").write_text(json.dumps(tout, ensure_ascii=False, indent=1, default=str) + "\n", "utf-8")
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("executer", "rapport"):
        print(__doc__)
        return 2
    if argv[0] == "rapport":
        return rapport()
    return max((executer(n) for n in argv[1:]), default=0)


_ = (ProfilConnu, Tour, stats, sys)
