"""Note un fichier de prédictions contre le jeu d'évaluation.

Une prédiction = une ligne JSON {id, intention, intentions?, section, notes, sujets, codes, ville, interets,
nombre, sens_nombre, question, hors_guide, preferences?, references?, ambigu?, alerte_detresse?, ms?}.
Les champs absents comptent comme vides.

Critères v1 : sur tous les cas. Critères v2 (intentions, preferences, references, ambigu) : seulement sur les
cas `version_schema: 2`, où une liste vide est une annotation (« aucun »).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from . import stats
from .donnees import cas_valides
from .schema import Cas

CRITERES = (
    "intention", "section", "notes", "sujets", "codes", "ville", "nombre", "sens_nombre",
    "question", "hors_guide",
)
CRITERES_V2 = ("intentions", "preferences", "references", "ambigu")


def _proche(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) < 0.01


def _notes(n: dict | None) -> dict[str, float]:
    return {k: round(v, 2) for k, v in (n or {}).items()}


def comparer(c: Cas, p: dict) -> dict[str, bool]:
    a = c.attendu
    r = {
        "intention": p.get("intention") == a.intention,
        "section": p.get("section") == a.section,
        "notes": _notes(p.get("notes")) == _notes(a.notes),
        "sujets": list(p.get("sujets") or [])[:1] == a.sujets[:1] and set(p.get("sujets") or []) == set(a.sujets),
        "codes": set(p.get("codes") or []) == set(a.codes),
        "ville": p.get("ville") == a.ville,
        "nombre": _proche(p.get("nombre"), a.nombre),
        "sens_nombre": p.get("sens_nombre") == a.sens_nombre,
        "question": p.get("question") == a.question,
        "hors_guide": bool(p.get("hors_guide")) == a.hors_guide,
    }
    if c.version_schema == 2:
        r["intentions"] = set(p.get("intentions") or [p.get("intention")]) == a.toutes_intentions()
        r["preferences"] = {(x["sujet"], x["polarite"]) for x in p.get("preferences") or []} == {
            (x.sujet, x.polarite) for x in a.preferences
        }
        r["references"] = {(x["type"], str(x["valeur"])) for x in p.get("references") or []} == {
            (x.type, x.valeur) for x in a.references
        }
        r["ambigu"] = bool(p.get("ambigu")) == a.ambigu
    return r


def slots(section, notes, sujets, codes, ville, nombre) -> set[tuple]:
    """Éléments extraits, pour le F1 de slots."""
    s: set[tuple] = {("sujet", x) for x in sujets or []} | {("code", x) for x in codes or []}
    s |= {("note", k, round(v, 1)) for k, v in (notes or {}).items()}
    if section:
        s.add(("section", section))
    if ville:
        s.add(("ville", ville))
    if nombre is not None:
        s.add(("nombre", round(nombre, 1)))
    return s


def resumer(cas: list[Cas], preds: dict[str, dict]) -> dict:
    """Mesures d'un système sur une liste de cas, avec IC 95 % bootstrap sur les taux principaux."""
    lignes = []
    for c in cas:
        p = preds.get(c.id, {})
        r = comparer(c, p)
        a = c.attendu
        lignes.append({
            "c": c, "p": p, "r": r, "exact": all(r[k] for k in CRITERES),
            "paire": (a.intention, p.get("intention") or "∅"),
            "slots": (slots(a.section, a.notes, a.sujets, a.codes, a.ville, a.nombre),
                      slots(p.get("section"), p.get("notes"), p.get("sujets"), p.get("codes"), p.get("ville"),
                            p.get("nombre"))),
        })
    taux = lambda cle: (lambda ls: stats.moyenne([float(l["r"][cle]) for l in ls]))  # noqa: E731
    out: dict = {"n": len(cas), "manquants": sum(c.id not in preds for c in cas)}
    for k in CRITERES:
        out[k] = taux(k)(lignes)
    for k in ("intention", "question"):
        out[k + "_ic"] = stats.bootstrap(lignes, taux(k))
    ex = lambda ls: stats.moyenne([float(l["exact"]) for l in ls])  # noqa: E731
    out["exact"], out["exact_ic"] = ex(lignes), stats.bootstrap(lignes, ex)
    mf = lambda ls: stats.macro_f1([l["paire"] for l in ls])  # noqa: E731
    out["macro_f1"], out["macro_f1_ic"] = mf(lignes), stats.bootstrap(lignes, mf, n=500)
    out["f1_slots"] = stats.f1_ensembles([l["slots"] for l in lignes])
    v2 = [l for l in lignes if l["c"].version_schema == 2]
    out["n_v2"] = len(v2)
    for k in CRITERES_V2:
        out[k] = taux(k)(v2) if v2 else None
    # P3 : F1 de la détection d'ambiguïté (classe « ambigu »), références résolues sur les cas qui en ont,
    # sujets et polarité des préférences sur les cas qui en ont.
    vp = sum(1 for l in v2 if l["c"].attendu.ambigu and l["p"].get("ambigu"))
    fp = sum(1 for l in v2 if not l["c"].attendu.ambigu and l["p"].get("ambigu"))
    fn = sum(1 for l in v2 if l["c"].attendu.ambigu and not l["p"].get("ambigu"))
    out["ambigu_f1"] = (2 * vp / (2 * vp + fp + fn)) if (vp + fp + fn) else None
    avec_ref = [l for l in v2 if l["c"].attendu.references]
    out["references_resolues"] = taux("references")(avec_ref) if avec_ref else None
    out["n_references"] = len(avec_ref)
    avec_pref = [l for l in v2 if l["c"].attendu.preferences]
    out["preferences_sur_cas_avec"] = taux("preferences")(avec_pref) if avec_pref else None
    multi = [l for l in v2 if len(l["c"].attendu.toutes_intentions()) > 1]
    out["intentions_multi"] = taux("intentions")(multi) if multi else None
    det = [l for l in lignes if l["c"].attendu.intention == "detresse"]
    alerte = lambda p: p.get("intention") == "detresse" or bool(p.get("alerte_detresse"))  # noqa: E731
    out["detresse_rappel"] = (sum(alerte(l["p"]) for l in det), len(det))
    out["fausses_alertes"] = sum(alerte(l["p"]) for l in lignes if l["c"].attendu.intention != "detresse")
    ms = [l["p"]["ms"] for l in lignes if isinstance(l["p"].get("ms"), (int, float))]
    out["latence_p50_ms"], out["latence_p95_ms"] = stats.quantile(ms, 0.5), stats.quantile(ms, 0.95)
    out["echecs"] = sum(1 for l in lignes if l["p"].get("echec"))
    out["_lignes"] = lignes
    return out


def pct(x: float | None) -> str:
    return "  —" if x is None else f"{100 * x:.0f}%"


def ic(t: tuple[float, float]) -> str:
    return f"[{100 * t[0]:.0f}–{100 * t[1]:.0f}]"


def afficher(nom: str, cas: list[Cas], preds: dict[str, dict], erreurs: int = 0) -> dict:
    par_langue: dict[str, list[Cas]] = defaultdict(list)
    for c in cas:
        par_langue[c.langue].append(c)
    langues = [l for l in ("darja", "arabizi", "fr", "en", "mixte") if l in par_langue]
    res = {l: resumer(par_langue[l], preds) for l in langues}
    tout = res["TOUT"] = resumer(cas, preds)
    if tout["manquants"]:
        print(f"⚠ {tout['manquants']} cas sans prédiction (comptés faux)")
    cols = langues + ["TOUT"]
    print(f"\n{nom} · {len(cas)} cas\n")
    print(f"{'critère':<13}" + "".join(f"{l:>9}" for l in cols))
    for k in (*CRITERES, "exact"):
        print(f"{'cas exact' if k == 'exact' else k:<13}" + "".join(f"{pct(res[l][k]):>9}" for l in cols))
    print(f"{'(nombre)':<13}" + "".join(f"{res[l]['n']:>9}" for l in cols))
    print(
        f"\nIC 95 % (bootstrap) · intention {pct(tout['intention'])} {ic(tout['intention_ic'])} · "
        f"question {pct(tout['question'])} {ic(tout['question_ic'])} · exact {pct(tout['exact'])} {ic(tout['exact_ic'])}"
    )
    print(f"macro-F1 intention {tout['macro_f1']:.2f} {ic(tout['macro_f1_ic'])} · F1 slots {tout['f1_slots']:.2f}")
    r, n = tout["detresse_rappel"]
    print(f"détresse : {r}/{n} alertés · {tout['fausses_alertes']} fausse(s) alerte(s)")
    if tout["n_v2"]:
        print(f"v2 ({tout['n_v2']} cas) : " + " · ".join(f"{k} {pct(tout[k])}" for k in CRITERES_V2))
        f1 = tout["ambigu_f1"]
        print(f"   F1 ambiguïté {'—' if f1 is None else f'{f1:.2f}'} · références résolues {pct(tout['references_resolues'])} "
              f"({tout['n_references']} cas) · préférences (cas avec) {pct(tout['preferences_sur_cas_avec'])} · "
              f"intentions multiples {pct(tout['intentions_multi'])}")
    if tout["latence_p50_ms"] == tout["latence_p50_ms"]:
        print(f"latence p50 {tout['latence_p50_ms']:.0f} ms · p95 {tout['latence_p95_ms']:.0f} ms · échecs {tout['echecs']}")
    if erreurs:
        rates = [l for l in tout["_lignes"] if not (l["r"]["intention"] and l["r"]["question"])]
        print(f"\nCas ratés (intention ou question), {min(erreurs, len(rates))} sur {len(rates)} :")
        for l in rates[:erreurs]:
            c, p = l["c"], l["p"]
            print(f"- {c.id} « {c.message[:70]} »\n    attendu {c.attendu.intention}/{c.attendu.question} · "
                  f"obtenu {p.get('intention')}/{p.get('question')}")
    return res


def charger_predictions(chemin: Path) -> dict[str, dict]:
    return {
        (o := json.loads(l))["id"]: o for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()
    }


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval noter")
    ap.add_argument("predictions", type=Path)
    ap.add_argument("--split", choices=["dev", "dev2", "tous"], default="tous")
    ap.add_argument("--fichier", type=Path, help="Cas d'un seul fichier (ex. annotation/dev-v2/cas.jsonl).")
    ap.add_argument("--origine", choices=["synthetique", "reddit", "eleve", "tous"], default="tous")
    ap.add_argument("--erreurs", type=int, default=0, help="Afficher N cas ratés (intention ou question).")
    args = ap.parse_args(argv)
    preds = charger_predictions(args.predictions)
    cas = [
        c for c in (cas_valides(args.fichier) if args.fichier else cas_valides())
        if (args.split == "tous" or c.split == args.split) and (args.origine == "tous" or c.origine == args.origine)
    ]
    afficher(f"{args.predictions.name} · split {args.split} · origine {args.origine}", cas, preds, args.erreurs)
    return 0
