"""Fait passer le jeu d'évaluation dans le NLU de tawjih-api et écrit les prédictions.

  uv run tawjih-eval predire                    # règles seules → resultats/nlu.jsonl
  uv run tawjih-eval predire --cascade          # règles → classifieur, sans LLM → resultats/nlu-cascade.jsonl
  uv run tawjih-eval predire --cascade --llm    # cascade complète (LLM configuré dans tawjih-api/.env)
  uv run tawjih-eval predire --llm-seul         # le LLM pour chaque message → resultats/nlu-llm.jsonl
  --split dev | dev2                            # un seul split (le test final se passe par `tawjih-eval final`)

Chaque prédiction porte `ms` (latence du NLU pour ce message, attente de quota déduite) et `echec`
(un appel LLM a échoué et le système est retombé sur le code).
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable
from pathlib import Path

from tawjih.nlu import ProfilConnu, Tour
from tawjih.nlu import comprendre as regles

from .donnees import RACINE, cas_valides
from .schema import Cas

Modes = ("regles", "cascade", "cascade_llm", "llm_seul", "v5", "v5_llm")


def systeme(mode: str) -> Callable | None:
    """La fonction de compréhension d'un mode ; None si le mode n'est pas disponible."""
    if mode == "llm_seul":
        from tawjih import llm
        from tawjih.nlu import llm as nlu_llm

        if not llm.disponible():
            print("Aucun LLM configuré (TAWJIH_LLM_MODELE et la clé du fournisseur dans tawjih-api/.env).")
            return None
        return lambda m, h, p: nlu_llm.comprendre(m, h, p) or regles(m, h, p)
    if mode.startswith("v5"):
        from tawjih.nlu import v5

        avec = mode == "v5_llm"
        return lambda m, h, p: v5.comprendre(m, h, p, avec_llm=avec)
    if mode.startswith("cascade"):
        from tawjih.nlu import cascade

        if cascade._classifieur() is None:
            print("Classifieur absent (scikit-learn manquant ou modèle non entraîné).")
            return None
        avec_llm = mode == "cascade_llm"
        return lambda m, h, p: cascade.comprendre(m, h, p, avec_llm=avec_llm)
    return regles


def _llm_totaux() -> tuple[float, int]:
    try:
        from tawjih import llm
    except ImportError:
        return 0.0, 0
    cs = llm.MESURES.par_tache.values()
    return sum(c.attente for c in cs), sum(c.echecs for c in cs)


def predire(cas: list[Cas], comprendre: Callable) -> list[dict]:
    lignes = []
    for c in cas:
        attente0, echecs0 = _llm_totaux()
        t0 = time.perf_counter()
        r = comprendre(
            c.message,
            [Tour(role=t.role, texte=t.texte) for t in c.historique],
            ProfilConnu.model_validate(c.profil.model_dump()),
        )
        duree = time.perf_counter() - t0
        attente1, echecs1 = _llm_totaux()
        lignes.append({
            "id": c.id, **r.model_dump(exclude={"candidates"}),
            "ms": round(1000 * (duree - (attente1 - attente0)), 1), "echec": echecs1 > echecs0,
        })
    return lignes


def resume_llm() -> list[str]:
    from tawjih import llm

    return [
        f"LLM {llm.modele()} · {t} : {m['appels']} appels, {m['echecs']} échecs, "
        f"{m['secondes'] / max(m['appels'], 1):.1f} s/appel, {m['jetons']} jetons, {m['cout_usd']:.4f} $ (prix public), "
        f"réponses par modèle {m.get('par_modele', {})}"
        for t, m in llm.MESURES.resume().items()
    ]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval predire")
    ap.add_argument("--cascade", action="store_true", help="Cascade règles → classifieur (→ LLM avec --llm).")
    ap.add_argument("--llm", action="store_true", help="Avec --cascade : autoriser l'étage LLM.")
    ap.add_argument("--llm-seul", action="store_true", help="Le LLM pour chaque message (référence de coût).")
    ap.add_argument("--v5", action="store_true", help="NLU v5 contextuelle (avec --llm : voie LLM autorisée).")
    ap.add_argument("--split", choices=["dev", "dev2"], help="Ne prédire que ce split.")
    ap.add_argument("--fichier", type=Path, help="Un seul fichier de cas (ex. annotation/dev-v2/cas.jsonl).")
    ap.add_argument("--sortie", type=Path)
    args = ap.parse_args(argv)
    mode = ("v5_llm" if args.llm else "v5") if args.v5 else "llm_seul" if args.llm_seul else ("cascade_llm" if args.llm else "cascade") if args.cascade else "regles"
    comprendre = systeme(mode)
    if comprendre is None:
        return 1
    nom = {"regles": "nlu", "cascade": "nlu-cascade", "cascade_llm": "nlu-cascade-llm", "llm_seul": "nlu-llm", "v5": "nlu-v5", "v5_llm": "nlu-v5-llm"}[mode]
    sortie = args.sortie or RACINE / "resultats" / f"{nom}.jsonl"
    if args.fichier:
        from .donnees import charger_cas

        cas = [c for c in (Cas.model_validate(o) for _, _, o in charger_cas(args.fichier))
               if not args.split or c.split == args.split]
    else:
        cas = [c for c in cas_valides() if not args.split or c.split == args.split]
    lignes = predire(cas, comprendre)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")
    print(f"{len(lignes)} prédictions → {sortie}")
    sources: dict = {}
    for c, l in zip(cas, lignes):
        sources[(c.split, l["source"])] = sources.get((c.split, l["source"]), 0) + 1
    print("étage qui a conclu (split, étage) :", dict(sorted(sources.items())))
    if mode in ("cascade_llm", "llm_seul"):
        print("\n".join(resume_llm()))
    return 0
