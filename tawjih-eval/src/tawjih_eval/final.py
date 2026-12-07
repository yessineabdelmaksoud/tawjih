"""Test final scellé : hors du dépôt, empreinte enregistrée, chaque passage inscrit au registre.

Le fichier des cas vit hors de `cas/` (par défaut tawjih-data/data/interim/test-final/cas.jsonl, ignoré par git ;
autre chemin : TAWJIH_TEST_FINAL). Le dépôt ne garde que :
  test-final.sceau.json      empreinte SHA-256, nombre de cas, répartition, date du scellement
  test-final.registre.jsonl  un passage par ligne : date, jalon, système, réglages LLM, mesures

  uv run tawjih-eval final sceller                     # une fois, quand l'annotation est arbitrée
  uv run tawjih-eval final statut                      # empreinte vérifiée, passages déjà faits
  uv run tawjih-eval final passer --jalon P3 --systeme "cascade v5" --mode cascade_llm

Règles : seuls les jalons P3, P6 et P7 sont permis ; un même (jalon, système) ne passe qu'une fois ; si
l'empreinte ne correspond plus, rien ne passe. Le détail par cas n'est pas affiché (on ne règle rien sur le test) ;
les prédictions restent à côté du fichier des cas, hors du dépôt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .donnees import RACINE, cas_valides

JALONS = ("P3", "P6", "P7")
SCEAU = RACINE / "test-final.sceau.json"
REGISTRE = RACINE / "test-final.registre.jsonl"


def chemin_cas() -> Path:
    defaut = RACINE.parent / "tawjih-data/data/interim/test-final/cas.jsonl"
    return Path(os.environ.get("TAWJIH_TEST_FINAL") or defaut)


def empreinte(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def passages() -> list[dict]:
    if not REGISTRE.exists():
        return []
    return [json.loads(l) for l in REGISTRE.read_text(encoding="utf-8").splitlines() if l.strip()]


def verifier_sceau() -> tuple[Path, dict] | str:
    """(fichier, sceau) si tout concorde, sinon le message d'erreur."""
    f = chemin_cas()
    if not SCEAU.exists():
        return "Pas de sceau : lance `tawjih-eval final sceller` quand l'annotation est arbitrée."
    s = json.loads(SCEAU.read_text(encoding="utf-8"))
    if not f.exists():
        return f"Fichier du test final introuvable : {f}"
    if empreinte(f) != s["sha256"]:
        return "L'empreinte du test final ne correspond plus au sceau : le fichier a changé. Rien ne passe."
    return f, s


def sceller(args) -> int:
    f = chemin_cas()
    if SCEAU.exists() and not args.remplacer:
        print("Déjà scellé. Pour resceller (nouvelle version du test), --remplacer --motif \"…\".")
        return 1
    if args.remplacer and not args.motif:
        print("--remplacer demande un --motif (consigné dans le registre).")
        return 1
    cas = cas_valides(f)
    if any(c.split != "test" for c in cas):
        print("Tous les cas du test final doivent avoir split = \"test\".")
        return 1
    sceau = {
        "sha256": empreinte(f), "nb_cas": len(cas), "scelle_le": _maintenant(),
        "par_langue": dict(Counter(c.langue for c in cas)), "par_origine": dict(Counter(c.origine for c in cas)),
        "par_annotation": dict(Counter(str(c.annotation) for c in cas)),
        "version_schema": dict(Counter(str(c.version_schema) for c in cas)),
        "jalons": list(JALONS),
    }
    if args.remplacer:
        with REGISTRE.open("a", encoding="utf-8") as r:
            r.write(json.dumps({"date": _maintenant(), "evenement": "rescellement", "motif": args.motif,
                                "ancien_sha256": json.loads(SCEAU.read_text())["sha256"], "sha256": sceau["sha256"]},
                               ensure_ascii=False) + "\n")
    SCEAU.write_text(json.dumps(sceau, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Scellé : {len(cas)} cas, sha256 {sceau['sha256'][:16]}…")
    return 0


def statut(_args) -> int:
    v = verifier_sceau()
    if isinstance(v, str):
        print(v)
        return 1
    _, s = v
    print(f"Sceau valide : {s['nb_cas']} cas, scellé le {s['scelle_le']}, sha256 {s['sha256'][:16]}…")
    for p in passages():
        if "jalon" in p:
            print(f"- {p['date']} · {p['jalon']} · {p['systeme']} · intention {p['mesures']['intention']:.0%} · "
                  f"exact {p['mesures']['exact']:.0%}")
    return 0


def passer(args) -> int:
    from . import noter
    from .predire import predire, resume_llm, systeme

    v = verifier_sceau()
    if isinstance(v, str):
        print(v)
        return 1
    f, sceau = v
    if args.jalon not in JALONS:
        print(f"Jalon {args.jalon} refusé : le test final se mesure seulement aux jalons {', '.join(JALONS)}.")
        return 1
    if any(p.get("jalon") == args.jalon and p.get("systeme") == args.systeme for p in passages()):
        print(f"« {args.systeme} » est déjà passé au jalon {args.jalon}. Un passage par (jalon, système).")
        return 1
    comprendre = systeme(args.mode)
    if comprendre is None:
        return 1
    cas = cas_valides(f)
    lignes = predire(cas, comprendre)
    sortie = f.parent / "resultats" / f"{args.jalon}-{args.systeme.replace(' ', '_')}.jsonl"
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    preds = {l["id"]: l for l in lignes}
    r = noter.resumer(cas, preds)
    mesures = {k: v for k, v in r.items() if not k.startswith("_")}
    reglages = {k: os.environ.get(k) for k in ("TAWJIH_LLM_MODELE", "TAWJIH_LLM_SECOURS")} if "llm" in args.mode else {}
    entree = {
        "date": _maintenant(), "jalon": args.jalon, "systeme": args.systeme, "mode": args.mode,
        "sha256": sceau["sha256"], "reglages": reglages, "machine": platform.machine(), "mesures": mesures,
    }
    with REGISTRE.open("a", encoding="utf-8") as reg:
        reg.write(json.dumps(entree, ensure_ascii=False) + "\n")
    print(f"Test final · {args.jalon} · {args.systeme} · {len(cas)} cas (inscrit au registre)")
    print(f"intention {noter.pct(r['intention'])} {noter.ic(r['intention_ic'])} · question {noter.pct(r['question'])} "
          f"{noter.ic(r['question_ic'])} · exact {noter.pct(r['exact'])} {noter.ic(r['exact_ic'])}")
    print(f"macro-F1 {r['macro_f1']:.2f} · F1 slots {r['f1_slots']:.2f} · détresse {r['detresse_rappel'][0]}/"
          f"{r['detresse_rappel'][1]} · fausses alertes {r['fausses_alertes']}")
    if r["n_v2"]:
        print("v2 : " + " · ".join(f"{k} {noter.pct(r[k])}" for k in noter.CRITERES_V2))
    print(f"latence p50 {r['latence_p50_ms']:.0f} ms · p95 {r['latence_p95_ms']:.0f} ms · échecs {r['echecs']}")
    if "llm" in args.mode:
        print("\n".join(resume_llm()))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval final")
    sp = ap.add_subparsers(dest="commande", required=True)
    s = sp.add_parser("sceller")
    s.add_argument("--remplacer", action="store_true")
    s.add_argument("--motif")
    sp.add_parser("statut")
    p = sp.add_parser("passer")
    p.add_argument("--jalon", required=True)
    p.add_argument("--systeme", required=True, help="Nom du système mesuré (ex. « cascade v5 »).")
    p.add_argument("--mode", choices=["regles", "cascade", "cascade_llm", "llm_seul", "v5", "v5_llm"], required=True)
    args = ap.parse_args(argv)
    return {"sceller": sceller, "statut": statut, "passer": passer}[args.commande](args)
