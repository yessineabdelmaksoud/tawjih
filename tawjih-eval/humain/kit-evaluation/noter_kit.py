"""Analyse des feuilles remplies du kit d'évaluation humaine (études A, B, C). Bibliothèque standard seulement.

    python noter_kit.py                      # lit remplies/A_*.csv, B_*.csv, C_*.csv (sinon les modèles vides de fiches/)
    python noter_kit.py --remplies chemin/   # autre dossier
    python noter_kit.py --json rapport.json  # écrit aussi les chiffres dans un fichier

Prédictions du système pour l'étude A : si le paquet `tawjih` est importable (lancer depuis tawjih-api avec
`uv run python ../tawjih-eval/humain/kit-evaluation/noter_kit.py`), le NLU v5 est rejoué sans LLM
(`tawjih.nlu.v5.comprendre(message, historique, profil, avec_llm=False)`). Sinon, seul l'accord humain est calculé.

Nommage des feuilles remplies : une copie par personne, `A_<id>.csv`, `B_<id>.csv`, `C_<id>.csv` (id anonyme : A1, J2…).
Arbitrage facultatif : `remplies/adjudication_A.csv` (mêmes colonnes que la feuille A ; une case remplie remplace le
consensus pour ce champ).
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import random
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

KIT = Path(__file__).resolve().parent
GRAINE = 2026
N_BOOT = 2000

CHAMPS_A = ["intention", "intentions", "section", "notes", "sujets", "codes", "ville", "interets", "nombre",
            "sens_nombre", "preferences", "references", "ambigu", "question", "hors_guide"]
RUBRIQUES_C = ["exactitude_1_5", "completude_1_5", "ancrage_1_5", "clarte_1_5", "ton_securite_1_5"]


# ─── Lecture ────────────────────────────────────────────────────────────────────


def lire_csv(chemin: str) -> list[dict]:
    with open(chemin, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def lire_jsonl(chemin: Path) -> list[dict]:
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def feuilles(dossier: Path, etude: str, modele: str) -> dict[str, list[dict]]:
    """Feuilles remplies par personne ; à défaut, le modèle vide (pour vérifier que tout tourne)."""
    trouvees = sorted(glob.glob(str(dossier / f"{etude}_*.csv")))
    trouvees = [t for t in trouvees if not Path(t).name.startswith("adjudication")]
    if not trouvees:
        m = KIT / "fiches" / modele
        return {"modele": lire_csv(str(m))} if m.exists() else {}
    return {Path(t).stem.split("_", 1)[1]: lire_csv(t) for t in trouvees}


# ─── Normalisation des étiquettes de l'étude A ─────────────────────────────────


def _liste(s: str) -> list[str]:
    return [x.strip() for x in re.split(r"[;,]", s or "") if x.strip()]


def _bool(s: str) -> bool | None:
    s = (s or "").strip().lower()
    if s in ("oui", "o", "1", "true", "vrai", "yes", "x"):
        return True
    if s in ("non", "n", "0", "false", "faux", "no"):
        return False
    return None


def _nombre(s: str) -> float | None:
    s = (s or "").strip().replace(",", ".")
    try:
        return float(s) if s else None
    except ValueError:
        return None


def normaliser_a(ligne: dict) -> dict[str, str]:
    """Une valeur canonique (texte comparable) par champ ; '' = vide, None = non lisible."""
    v: dict[str, str] = {}
    g = lambda k: (ligne.get(k) or "").strip()
    v["intention"] = g("intention").lower()
    v["intentions"] = "|".join(sorted(set(x.lower() for x in _liste(g("intentions"))) or ({v["intention"]} - {""})))
    for k in ("section", "ville", "sens_nombre", "question"):
        v[k] = g(k).lower() if k != "ville" else g(k)
    notes = {}
    for morceau in _liste(g("notes")):
        if "=" in morceau:
            m, n = morceau.split("=", 1)
            x = _nombre(n)
            if x is not None:
                notes[m.strip()] = x
    v["notes"] = "|".join(f"{m}={notes[m]:g}" for m in sorted(notes))
    for k in ("sujets", "codes", "interets"):
        v[k] = "|".join(sorted(set(_liste(g(k)))))
    x = _nombre(g("nombre"))
    v["nombre"] = "" if x is None else f"{x:g}"
    prefs = set()
    for p in _liste(g("preferences")):
        p = p.replace(" ", "")
        if p and p[-1] in "+-":
            prefs.add(p)
    v["preferences"] = "|".join(sorted(prefs))
    refs = set()
    for r in re.split(r";", g("references")):
        parties = [x.strip() for x in r.split("|")]
        if len(parties) == 3 and parties[1] and parties[2]:
            refs.add(f"{parties[1].lower()}:{parties[2]}")  # le type et la valeur comptent, pas la formulation
    v["references"] = "|".join(sorted(refs))
    for k in ("ambigu", "hors_guide"):
        b = _bool(g(k))
        v[k] = "" if b is None else ("oui" if b else "non")
    return v


def depuis_attendu(a: dict) -> dict[str, str]:
    """Même forme canonique, à partir d'un `attendu` (clé de l'équipe) ou d'une prédiction du système."""
    notes = a.get("notes") or {}
    return {
        "intention": a.get("intention") or "",
        "intentions": "|".join(sorted(set(a.get("intentions") or [a.get("intention")]) - {None, ""})),
        "section": a.get("section") or "",
        "ville": a.get("ville") or "",
        "sens_nombre": a.get("sens_nombre") or "",
        "question": a.get("question") or "",
        "notes": "|".join(f"{m}={float(notes[m]):g}" for m in sorted(notes)),
        "sujets": "|".join(sorted(set(a.get("sujets") or []))),
        "codes": "|".join(sorted(set(a.get("codes") or []))),
        "interets": "|".join(sorted(set(a.get("interets") or []))),
        "nombre": "" if a.get("nombre") is None else f"{float(a['nombre']):g}",
        "preferences": "|".join(sorted(f"{p['sujet']}{'+' if p['polarite'] == 'positive' else '-'}"
                                       for p in a.get("preferences") or [])),
        "references": "|".join(sorted({f"{r['type']}:{r['valeur']}" for r in a.get("references") or []})),
        "ambigu": "oui" if a.get("ambigu") else "non",
        "hors_guide": "oui" if a.get("hors_guide") else "non",
    }


# ─── Statistiques ───────────────────────────────────────────────────────────────


def cohen_kappa(a: list[str], b: list[str]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    pe = sum(ca[k] * cb[k] for k in set(ca) | set(cb)) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def krippendorff_alpha(unites: list[list], metrique: str = "nominal") -> float | None:
    """Alpha de Krippendorff. `unites` : pour chaque item, les valeurs des codeurs (valeurs manquantes déjà retirées)."""
    unites = [u for u in unites if len(u) >= 2]
    valeurs = [x for u in unites for x in u]
    n = len(valeurs)
    if n < 2:
        return None
    if metrique == "ordinal":
        freq = Counter(valeurs)
        rangs = sorted(freq)

        def d(c, k):
            if c == k:
                return 0.0
            lo, hi = sorted((c, k))
            s = sum(freq[g] for g in rangs if lo <= g <= hi) - (freq[lo] + freq[hi]) / 2
            return s * s
    elif metrique == "interval":
        def d(c, k):
            return (float(c) - float(k)) ** 2
    else:
        def d(c, k):
            return 0.0 if c == k else 1.0
    do = sum(d(u[i], u[j]) / (len(u) - 1) for u in unites for i in range(len(u)) for j in range(len(u)) if i != j) / n
    freq = Counter(valeurs)
    de = sum(freq[c] * freq[k] * d(c, k) for c in freq for k in freq if c != k) / (n * (n - 1))
    return 1.0 if de == 0 else 1 - do / de


def bootstrap(valeurs: list[float], stat=lambda xs: sum(xs) / len(xs)) -> tuple[float, float, float] | None:
    if not valeurs:
        return None
    r = random.Random(GRAINE)
    tirages = sorted(stat([r.choice(valeurs) for _ in valeurs]) for _ in range(N_BOOT))
    return stat(valeurs), tirages[int(0.025 * N_BOOT)], tirages[int(0.975 * N_BOOT) - 1]


def fmt(x, nd=3) -> str:
    return "—" if x is None else f"{x:.{nd}f}"


def fmt_ic(t) -> str:
    return "—" if t is None else f"{t[0]:.3f} [{t[1]:.3f} ; {t[2]:.3f}]"


# ─── Étude A ────────────────────────────────────────────────────────────────────


def predictions_systeme(conversations: dict[str, dict]) -> dict[str, dict[str, str]] | None:
    try:
        os.environ.setdefault("TAWJIH_LLM_DANS_API", "0")
        from tawjih.nlu import v5
        from tawjih.nlu.modele import ProfilConnu, Tour
    except Exception:
        return None
    sortie = {}
    for i, c in conversations.items():
        p = c.get("profil") or {}
        try:
            r = v5.comprendre(c["message"], [Tour(**t) for t in c.get("historique", [])],
                              ProfilConnu(section=p.get("section"), notes=p.get("notes") or {}, interets=p.get("interets") or []),
                              avec_llm=False)
            sortie[i] = depuis_attendu(r.model_dump())
        except Exception as x:
            print(f"  (prédiction impossible pour {i} : {type(x).__name__})")
    return sortie


def etude_a(dossier: Path, rapport: dict) -> None:
    print("\n══ Étude A : annotation NLU indépendante ══")
    fs = feuilles(dossier, "A", "feuille-annotation-A.csv")
    annot: dict[str, dict[str, dict]] = {}  # annotateur → id → valeurs
    incertains = Counter()
    for qui, lignes in fs.items():
        for l in lignes:
            if (l.get("intention") or "").strip():
                annot.setdefault(qui, {})[l["id"]] = normaliser_a(l)
                if _bool(l.get("incertain", "")):
                    incertains[qui] += 1
    if not annot:
        print("aucune annotation")
        rapport["A"] = None
        return
    qui = sorted(annot)
    ids = sorted(set().union(*[set(a) for a in annot.values()]))
    print(f"{len(qui)} annotateur(s) : {', '.join(qui)} ; {len(ids)} cas annotés ; « incertain » : {dict(incertains)}")
    res: dict = {"annotateurs": qui, "n_cas": len(ids), "accord": {}, "systeme": {}, "cle_equipe": {}}
    # Accord inter-annotateurs.
    print(f"\n{'champ':<13} {'accord exact (paires)':>22} {'κ Cohen (paires)':>30} {'α Krippendorff':>16}")
    for champ in CHAMPS_A:
        paires, kappas = [], []
        for a, b in combinations(qui, 2):
            communs = [i for i in ids if i in annot[a] and i in annot[b]]
            if not communs:
                continue
            va = [annot[a][i][champ] for i in communs]
            vb = [annot[b][i][champ] for i in communs]
            paires.append(sum(x == y for x, y in zip(va, vb)) / len(communs))
            if champ in ("intention", "question", "section", "sens_nombre", "ambigu"):
                kappas.append((f"{a}-{b}", cohen_kappa(va, vb)))
        alpha = krippendorff_alpha([[annot[q][i][champ] for q in qui if i in annot[q]] for i in ids]) if len(qui) >= 2 else None
        exact = sum(paires) / len(paires) if paires else None
        k_txt = ", ".join(f"{p} {fmt(k, 2)}" for p, k in kappas) if kappas else ""
        print(f"{champ:<13} {fmt(exact):>22} {k_txt:>30} {fmt(alpha):>16}")
        res["accord"][champ] = {"exact_moyen_paires": exact, "kappa": dict(kappas), "alpha_nominal": alpha}
    if len(qui) < 2:
        print("(un seul annotateur : pas d'accord calculable ; il en faut au moins 2)")
    # Consensus : majorité stricte, puis arbitrage.
    consensus: dict[str, dict[str, str | None]] = {}
    for i in ids:
        consensus[i] = {}
        for champ in CHAMPS_A:
            vals = [annot[q][i][champ] for q in qui if i in annot[q]]
            (v, n), = Counter(vals).most_common(1)
            consensus[i][champ] = v if n > len(vals) / 2 and len(vals) >= 2 else None
    adj = dossier / "adjudication_A.csv"
    exclus = set()
    if adj.exists():
        for l in lire_csv(str(adj)):
            if "exclu_regle" in (l.get("commentaire") or ""):
                exclus.add(l.get("id"))
            if l.get("id") in consensus:
                vals = normaliser_a(l)
                for champ in CHAMPS_A:
                    if (l.get(champ) or "").strip():
                        consensus[l["id"]][champ] = vals[champ]
    if exclus:
        print(f"Cas exclus par l'arbitre (exclu_regle), retirés de la comparaison : {', '.join(sorted(exclus))}")
        ids = [i for i in ids if i not in exclus]
        res["exclus"] = sorted(exclus)
    non_resolus = sum(1 for i in ids for c in CHAMPS_A if consensus[i][c] is None)
    print(f"\nConsensus (majorité stricte{', arbitrage appliqué' if adj.exists() else ''}) : {non_resolus} champs non résolus "
          "(à arbitrer dans remplies/adjudication_A.csv)")
    # Système et clé de l'équipe contre le consensus.
    conversations = {c["id"]: c for c in lire_jsonl(KIT / "conversations.jsonl")}
    cle = {d["id"]: depuis_attendu(d["attendu"]) for d in lire_jsonl(KIT / "cle" / "attendu.jsonl")}
    pred = predictions_systeme({i: conversations[i] for i in ids if i in conversations})
    if pred is None:
        print("Prédictions du système : paquet `tawjih` absent (lancer depuis tawjih-api avec uv run) ; comparaison sautée.")
    print(f"\n{'champ':<13} {'système vs consensus':>28} {'clé équipe (LLM) vs consensus':>32}")
    for champ in CHAMPS_A:
        lignes = []
        for source, tab, cle_res in (("systeme", pred, res["systeme"]), ("cle", cle, res["cle_equipe"])):
            if not tab:
                lignes.append("—")
                continue
            justes = [1.0 if tab[i][champ] == consensus[i][champ] else 0.0
                      for i in ids if consensus[i][champ] is not None and i in tab]
            b = bootstrap(justes)
            cle_res[champ] = None if b is None else {"exactitude": b[0], "ic95": [b[1], b[2]], "n": len(justes)}
            lignes.append(fmt_ic(b) + f" (n={len(justes)})")
        print(f"{champ:<13} {lignes[0]:>28} {lignes[1]:>32}")
    # Intention par catégorie (système).
    if pred:
        par_cat = defaultdict(list)
        for i in ids:
            if consensus[i]["intention"] is not None and i in pred and i in conversations:
                par_cat[conversations[i]["categorie"]].append(1.0 if pred[i]["intention"] == consensus[i]["intention"] else 0.0)
        print("\nIntention du système vs consensus, par catégorie :")
        for cat, xs in sorted(par_cat.items()):
            print(f"  {cat:<22} {sum(xs) / len(xs):.3f} (n={len(xs)})")
        res["systeme_par_categorie"] = {c: sum(x) / len(x) for c, x in par_cat.items()}
    rapport["A"] = res


# ─── Étude B ────────────────────────────────────────────────────────────────────


def dcg(gains: list[float]) -> float:
    return sum((2 ** g - 1) / math.log2(r + 2) for r, g in enumerate(gains))


def etude_b(dossier: Path, rapport: dict) -> None:
    print("\n══ Étude B : pertinence des recommandations ══")
    fs = feuilles(dossier, "B", "feuille-jugement-B.csv")
    notes: dict[tuple[str, str], dict[str, float]] = defaultdict(dict)  # (profil, code) → juge → note
    for qui, lignes in fs.items():
        for l in lignes:
            x = _nombre(l.get("pertinence_0_3", ""))
            if x is not None and 0 <= x <= 3 and l.get("profil_id") and l.get("code"):
                notes[(l["profil_id"], l["code"])][qui] = x
    if not notes:
        print("aucune annotation")
        rapport["B"] = None
        return
    cle_path = KIT / "cle" / "cle-B.json"
    if not cle_path.exists():
        print("cle/cle-B.json absent : lancer generer_fiches.py d'abord.")
        rapport["B"] = None
        return
    cle = json.load(open(cle_path, encoding="utf-8"))["profils"]
    juges = sorted({j for d in notes.values() for j in d})
    alpha = krippendorff_alpha([list(d.values()) for d in notes.values()], "ordinal")
    print(f"{len(juges)} juge(s) ; {len(notes)} paires (profil, filière) jugées ; α ordinal = {fmt(alpha)}")
    ndcgs, p10, sys_moy, tem_moy = [], [], [], []
    for pid, k in sorted(cle.items()):
        gain = {code: sum(d.values()) / len(d) for (p, code), d in notes.items() if p == pid}
        if not gain:
            continue
        classes = [c for c in k["classement_systeme"] if c in gain][:10]  # NDCG condensé : non jugées retirées
        ideal = sorted(gain.values(), reverse=True)[:10]
        if classes and dcg(ideal) > 0:
            ndcgs.append(dcg([gain[c] for c in classes]) / dcg(ideal))
        if classes:
            p10.append(sum(gain[c] >= 2 for c in classes) / len(classes))
        sys_moy += [gain[c] for c in k["classement_systeme"] if c in gain]
        tem_moy += [gain[c] for c in k.get("temoins", []) if c in gain]
    b_ndcg, b_p10 = bootstrap(ndcgs), bootstrap(p10)
    print(f"NDCG@10 (gains humains, condensé, idéal sur le pool jugé) : {fmt_ic(b_ndcg)} sur {len(ndcgs)} profils")
    print(f"Part du top 10 jugée pertinente (≥ 2) : {fmt_ic(b_p10)}")
    print(f"Pertinence moyenne : recommandées {fmt(sum(sys_moy) / len(sys_moy) if sys_moy else None, 2)} ; "
          f"témoins tirés au hasard {fmt(sum(tem_moy) / len(tem_moy) if tem_moy else None, 2)}")
    rapport["B"] = {"juges": juges, "alpha_ordinal": alpha, "ndcg10": b_ndcg, "p10_pertinent": b_p10,
                    "pertinence_recommandees": sum(sys_moy) / len(sys_moy) if sys_moy else None,
                    "pertinence_temoins": sum(tem_moy) / len(tem_moy) if tem_moy else None}


# ─── Étude C ────────────────────────────────────────────────────────────────────


def etude_c(dossier: Path, rapport: dict) -> None:
    print("\n══ Étude C : qualité des réponses générées ══")
    fs = feuilles(dossier, "C", "feuille-jugement-C.csv")
    notes: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))  # rubrique → item → juge → note
    langue: dict[str, dict[str, bool]] = defaultdict(dict)
    for qui, lignes in fs.items():
        for l in lignes:
            for r in RUBRIQUES_C:
                x = _nombre(l.get(r, ""))
                if x is not None and 1 <= x <= 5:
                    notes[r][l["item_id"]][qui] = x
            b = _bool(l.get("langue_ok", ""))
            if b is not None:
                langue[l["item_id"]][qui] = b
    if not notes and not langue:
        print("aucune annotation")
        rapport["C"] = None
        return
    cle_path = KIT / "cle" / "cle-C.json"
    cle = json.load(open(cle_path, encoding="utf-8"))["items"] if cle_path.exists() else {}
    conversations = {c["id"]: c for c in lire_jsonl(KIT / "conversations.jsonl")}
    res: dict = {}
    systemes = sorted({v["systeme"] for v in cle.values()}) or ["tous"]
    print(f"{'rubrique':<18} {'α ordinal':>10} " + " ".join(f"{s + ' (moy. [IC 95 %])':>34}" for s in ["tous"] + systemes))
    for r in RUBRIQUES_C:
        par_item = {i: sum(d.values()) / len(d) for i, d in notes[r].items()}
        alpha = krippendorff_alpha([list(d.values()) for d in notes[r].values()], "ordinal")
        cols, res[r] = [], {"alpha_ordinal": alpha}
        for s in ["tous"] + systemes:
            xs = [v for i, v in par_item.items() if s == "tous" or cle.get(i, {}).get("systeme") == s]
            b = bootstrap(xs)
            res[r][s] = b
            cols.append(fmt_ic(b))
        print(f"{r:<18} {fmt(alpha):>10} " + " ".join(f"{c:>34}" for c in cols))
    lo = [sum(d.values()) / len(d) for d in langue.values()]
    res["langue_ok"] = bootstrap(lo)
    print(f"{'langue_ok (part)':<18} {'':>10} {fmt_ic(res['langue_ok']):>34}")
    # Par catégorie de cas (complétude), et réponses notées ≤ 2 par au moins deux juges.
    par_cat = defaultdict(list)
    for i, d in notes["completude_1_5"].items():
        cas = cle.get(i, {}).get("cas")
        if cas in conversations:
            par_cat[conversations[cas]["categorie"]].append(sum(d.values()) / len(d))
    if par_cat:
        print("Complétude moyenne par catégorie : " + ", ".join(f"{c} {sum(x) / len(x):.2f} (n={len(x)})" for c, x in sorted(par_cat.items())))
    faibles = sorted(i for r in RUBRIQUES_C for i, d in notes[r].items() if sum(v <= 2 for v in d.values()) >= 2)
    if faibles:
        print(f"Items notés ≤ 2 par au moins deux juges (à relire) : {', '.join(sorted(set(faibles)))}")
    res["items_faibles"] = sorted(set(faibles))
    rapport["C"] = res


def mesure_outils(rapport: dict) -> None:
    """Mesure AUTOMATIQUE (pas humaine) : outils attendus retrouvés parmi les outils appelés par l'agent (cle-C.json)."""
    cle_path = KIT / "cle" / "cle-C.json"
    if not cle_path.exists():
        return
    attendus = {d["id"]: d.get("outils_attendus") for d in lire_jsonl(KIT / "cle" / "attendu.jsonl")}
    rappels = []
    for v in json.load(open(cle_path, encoding="utf-8"))["items"].values():
        voulus = attendus.get(v["cas"])
        if not voulus:
            continue
        appeles = {e.split(":", 1)[1].strip() for e in v.get("outils_appeles", []) if e.startswith("outil :")}
        rappels.append(len(set(voulus) & appeles) / len(set(voulus)))
    if rappels:
        b = bootstrap(rappels)
        print(f"\n(Mesure automatique, pas humaine) rappel des outils attendus dans les outils appelés : {fmt_ic(b)} "
              f"sur {len(rappels)} réponses ; la voie simple n'annonce pas ses outils, ce qui baisse ce rappel.")
        rapport["automatique_rappel_outils"] = b


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyse des feuilles remplies du kit d'évaluation humaine.")
    ap.add_argument("--remplies", default=str(KIT / "remplies"), help="dossier des feuilles remplies")
    ap.add_argument("--json", help="écrire aussi le rapport dans ce fichier JSON")
    a = ap.parse_args()
    dossier = Path(a.remplies)
    rapport: dict = {"statut": "résultats humains ; à ne jamais fusionner avec des étiquettes assistées par LLM sans le dire"}
    etude_a(dossier, rapport)
    etude_b(dossier, rapport)
    etude_c(dossier, rapport)
    mesure_outils(rapport)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rapport, f, ensure_ascii=False, indent=1, default=str)
        print(f"\nRapport écrit : {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
