"""Évaluation de l'agent (P6) : tâches complexes, faits attendus calculés par le code, ablation.

  uv run tawjih-eval agent taches      # 2 × 40 tâches complexes (6 familles, faits attendus) : agent/taches-dev.jsonl
                                       # (graine 2026, sert au réglage) et agent/taches-test.jsonl (graine 7, mesurée)
  uv run tawjih-eval agent mesurer [--jeu dev|test]   # graphe LangGraph vs passe unique déterministe → resultats/p6/
  uv run tawjih-eval agent redaction [--jeu dev|test] # P7 : rédaction LLM + validateur + repli → resultats/p7/

Limite connue : les deux jeux partagent les mêmes gabarits de phrases (codes, profils, villes différents) ; la
généralisation à d'autres formulations relève du test final scellé et des tests humains.

Une tâche réussit si TOUS ses faits attendus se retrouvent dans ce que l'élève voit (blocs de la réponse,
développés par les mêmes outils que le front : une carte « score » montre le T, une carte « seuils » les
derniers orientés…). Les faits attendus sont calculés directement par le moteur, pas par l'agent.
Simples : les cas à une seule demande du dev v2 doivent tous passer par la voie simple (sans planificateur).
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from .donnees import RACINE
from .stats import bootstrap, moyenne

DOSSIER = RACINE / "agent"
SORTIE = RACINE / "resultats" / "p6"
GRAINE = 2026


def _profil(section: str, rnd: random.Random) -> dict:
    from .reco import _matieres

    niveau = rnd.choice([12.5, 14, 15.5, 17])
    notes = {m: round(min(20, max(6, rnd.gauss(niveau, 2))) * 4) / 4 for m in _matieres(section)}
    notes["MG"] = round(niveau + rnd.uniform(-0.5, 0.5), 2)
    return {"section": section, "notes": notes}


def generer(graine: int = GRAINE) -> list[dict]:
    from tawjih.moteur import catalogue
    from tawjih.nlu import politique, sujets

    rnd = random.Random(graine)
    cat = catalogue().filieres
    sections = ["sciences_experimentales", "mathematiques", "economie_gestion", "lettres", "sciences_informatique"]

    def avec_seuils(section):
        return [c for c, f in cat.items() if section in f.offres and f.offres[section].formule
                and sum(v is not None for v in f.offres[section].seuils.values()) == 3]

    taches = []

    def ajouter(famille, message, profil, attendus, historique=None):
        taches.append({"id": f"t{len(taches) + 1:03d}", "famille": famille, "message": message, "profil": profil,
                       "historique": historique or [], "attendus": attendus})

    A = ["a7sebli score fil {c} w najem nodkhel ?", "calcule mon score pour {c} et dis-moi si ça passe",
         "compute my score for {c} and tell me if I can get in", "9adech score mte3i fi {c} ? w ywasselni ?"]
    for i in range(10):
        s = sections[i % 5]
        c = rnd.choice(avec_seuils(s))
        ajouter("score+admission", A[i % 4].format(c=c), _profil(s, rnd), [["T", c], ["seuil2025", c]])
    B = ["{a} wala {b} ? a7sebli score fi zouz w 9olli chnowa a7sen", "{a} ou {b} ? calcule mes scores et compare",
         "{a} or {b}, compute both scores and compare"]
    for i in range(10):
        s = sections[i % 5]
        a, b = rnd.sample(avec_seuils(s), 2)
        ajouter("comparaison+scores", B[i % 3].format(a=a, b=b), _profil(s, rnd),
                [["T", a], ["T", b], ["seuil2025", a], ["seuil2025", b]])
    C = ["{c} ouverte l bac {lib} ? w a7sebli score fiha", "est-ce que {c} est ouverte au bac {lib} ? et calcule mon score",
         "is {c} open to bac {lib}? compute my score too"]
    from tawjih.moteur.matieres import SECTIONS

    libs = {"sciences_experimentales": "sc exp", "mathematiques": "math", "economie_gestion": "eco",
            "lettres": "lettres", "sciences_informatique": "info"}
    for i in range(5):
        s = sections[i % 5]
        ouverte = i % 2 == 0
        pool = avec_seuils(s) if ouverte else [k for k, f in cat.items() if s not in f.offres]
        c = rnd.choice(pool)
        att = [["eligible", c, ouverte]] + ([["T", c]] if ouverte else [])
        ajouter("eligibilite+score", C[i % 3].format(c=c, lib=libs[s]), _profil(s, rnd), att)
    D = [("n7eb {lib}, chnowa tnasa7ni w a3tini les filieres fi {v}", "informatique"),
         ("j'aime {lib}, qu'est-ce que tu me conseilles ? et liste les filières à {v}", "gestion"),
         ("I love {lib}, what do you recommend? list the programs in {v}", "pharmacie")]
    villes = ["Sousse", "Sfax", "Tunis", "Monastir", "Gabès"]
    k = 0
    while sum(t["famille"] == "reco+ville" for t in taches) < 5 and k < 200:
        k += 1
        gab, cle = D[k % 3]
        s = rnd.choice(sections[:3])
        v = rnd.choice(villes)
        possibles = [c for c in politique.filieres_du_sujet(cle, v) if s in cat[c].offres and cat[c].gouvernorat == v]
        if not possibles:
            continue
        ajouter("reco+ville", gab.format(lib=sujets()[cle].libelle.lower(), v=v), _profil(s, rnd),
                [["reco_parmi", sorted(possibles)]])
    E = ["kifech nsajel fil orientation en ligne w 9adech score mte3i fil {c} ?",
         "comment remplir la fiche de choix en ligne ? et calcule mon score pour {c}",
         "what is the procedure to submit my choices online, and what's my score for {c}?"]
    for i in range(5):
        s = sections[i % 5]
        c = rnd.choice(avec_seuils(s))
        ajouter("documents+score", E[i % 3].format(c=c), _profil(s, rnd), [["T", c], ["source"]])
    F = ["a7sebli score el thenya w 9arenha bel loula", "calcule mon score pour la deuxième et compare avec la première",
         "compute my score for the second one and compare it with the first one"]
    for i in range(5):
        s = sections[i % 5]
        a, b = rnd.sample(avec_seuils(s), 2)
        hist = [{"role": "eleve", "texte": "chnowa les filieres elli tnajem tsalla7li ?"},
                {"role": "assistant", "texte": f"Fama zouz : {a} ({cat[a].etablissement}) w {b} ({cat[b].etablissement})."}]
        ajouter("reference+comparaison", F[i % 3], _profil(s, rnd), [["T", b], ["T", a]], hist)
    return taches


# ─── Ce que l'élève voit ─────────────────────────────────────────────────────


def faits_vus(blocs: list, profil: dict) -> set[tuple]:
    """Développe les blocs comme le front : score → T ; seuils → derniers orientés ; comparaison → T + seuils."""
    from tawjih.moteur import catalogue
    from tawjih.reco.scores import resultat

    cat = catalogue().filieres
    vus: set[tuple] = set()

    def t_de(code, section, notes):
        r = resultat(code, section, notes)
        if r.t is not None:
            vus.add(("T", code))

    def seuils_de(code, section):
        o = cat[code].offres.get(section) if code in cat else None
        if o and o.seuils.get(2025) is not None:
            vus.add(("seuil2025", code))

    for b in blocs:
        d = b if isinstance(b, dict) else b.model_dump()
        t = d["type"]
        if t == "score":
            t_de(d["code"], d["section"], d["notes"])
        elif t == "seuils":
            seuils_de(d["code"], d["section"])
            vus.add(("T", d["code"]))
        elif t == "comparaison":
            for c in d["codes"]:
                if profil.get("section") and profil["section"] in cat[c].offres:
                    t_de(c, profil["section"], profil["notes"])
                    seuils_de(c, profil["section"])
        elif t == "citation":
            vus.add(("source",))
        elif t == "recommandations":
            for c in d["codes"]:
                vus.add(("reco", c))
        elif t == "texte":
            import re

            for c, mot in re.findall(r"(\d{5})[^.]{0,40}?\b(ouverte|fermée|non ouverte|pas ouverte)", d["texte"]):
                vus.add(("eligible", c, mot == "ouverte"))
    return vus


def reussie(tache: dict, vus: set[tuple]) -> bool:
    for a in tache["attendus"]:
        if a[0] == "reco_parmi":
            if not any(("reco", c) in vus for c in a[1]):
                return False
        elif tuple(a) not in vus:
            return False
    return True


# ─── Systèmes ────────────────────────────────────────────────────────────────


def _profil_faits(p: dict):
    from tawjih.chat.faits import Profil

    return Profil(section=p["section"], notes=dict(p["notes"]))


def par_agent(t: dict) -> dict:
    from tawjih.agent import executer_agent

    e = executer_agent(t["message"], _profil_faits(t["profil"]), t["historique"])
    return {"blocs": [b.model_dump() for b in e["reponse"].blocs], "mode": e["mode"], "etapes": len(e.get("plan") or []),
            "ms": e["ms"], "trace": e["trace"], "validation": e.get("validation")}


def par_passe_unique(t: dict) -> dict:
    """Ablation : la voie déterministe de P2 (cascade v4, une intention, un gabarit), sur les mêmes tâches.

    Depuis l'intégration, /api/chat passe par le graphe : l'ablation appelle donc directement l'ancienne voie
    (cascade.comprendre + service.repondre), sans graphe ni outils."""
    from tawjih.chat.service import repondre
    from tawjih.nlu import Tour, cascade

    profil = _profil_faits(t["profil"])
    hist = [Tour(**h) for h in t["historique"]]
    t0 = time.perf_counter()
    c = cascade.comprendre(t["message"], hist, profil.connu(), avec_llm=False)
    r = repondre(c, profil, {})
    return {"blocs": [b.model_dump() for b in r.blocs], "mode": "passe_unique", "etapes": 1,
            "ms": round(1000 * (time.perf_counter() - t0), 1)}


def mesurer(jeu: str = "test") -> int:
    from tawjih.agent.graphe import MAX_ETAPES

    taches = [json.loads(l) for l in (DOSSIER / f"taches-{jeu}.jsonl").read_text("utf-8").splitlines() if l.strip()]
    res = {"agent": [], "passe_unique": []}
    lignes = []
    for t in taches:
        a, s = par_agent(t), par_passe_unique(t)
        ra, rs = reussie(t, faits_vus(a["blocs"], t["profil"])), reussie(t, faits_vus(s["blocs"], t["profil"]))
        res["agent"].append(float(ra))
        res["passe_unique"].append(float(rs))
        lignes.append({"id": t["id"], "famille": t["famille"], "agent": ra, "passe_unique": rs, "mode": a["mode"],
                       "etapes": a["etapes"], "ms_agent": a["ms"], "ms_passe": s["ms"], "trace": a["trace"],
                       "validation": a["validation"]})
    # Requêtes simples : les cas à une seule demande du dev v2 ne doivent jamais passer par le planificateur.
    from .donnees import cas_valides

    from tawjih.agent.graphe import _besoin_documents, router
    from tawjih.nlu import ProfilConnu, Tour, v5

    simples = [c for c in cas_valides(RACINE / "annotation/dev-v2/cas.jsonl")
               if len(c.attendu.toutes_intentions()) == 1 and not _besoin_documents(c.message)]
    sans_planif = 0
    for c in simples:
        cc = v5.comprendre(c.message, [Tour(role=x.role, texte=x.texte) for x in c.historique],
                           ProfilConnu.model_validate(c.profil.model_dump()), avec_llm=False)
        sans_planif += router({"c": cc, "message": c.message}) == "simple"
    fam: dict[str, list] = {}
    for l in lignes:
        fam.setdefault(l["famille"], []).append(l)
    diffs = [a - b for a, b in zip(res["agent"], res["passe_unique"])]
    ms = sorted(l["ms_agent"] for l in lignes)
    resume = {
        "jeu": jeu, "n_taches": len(taches),
        "agent": {"reussite": moyenne(res["agent"]), "ic": bootstrap(res["agent"], moyenne)},
        "passe_unique": {"reussite": moyenne(res["passe_unique"]), "ic": bootstrap(res["passe_unique"], moyenne)},
        "ecart": {"diff": moyenne(diffs), "ic": bootstrap(diffs, moyenne)},
        "par_famille": {k: {"agent": sum(x["agent"] for x in v) / len(v), "passe_unique": sum(x["passe_unique"] for x in v) / len(v),
                            "n": len(v)} for k, v in fam.items()},
        "simples_sans_planificateur": f"{sans_planif}/{len(simples)}",
        "etapes_max_observees": max(l["etapes"] for l in lignes), "borne_etapes": MAX_ETAPES,
        "validation_ok": sum(1 for l in lignes if (l["validation"] or {}).get("ok")),
        "latence_agent_ms": {"p50": ms[len(ms) // 2], "p95": ms[int(0.95 * (len(ms) - 1))]},
    }
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / f"taches-resultats-{jeu}.jsonl").write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), "utf-8")
    (SORTIE / f"resultats-{jeu}.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))
    return 0


def redaction(jeu: str = "test", nlu_llm: bool = False) -> int:
    """P7 : la rédaction LLM sur les tâches de l'agent (TAWJIH_LLM_DANS_API=1 pour cette mesure seulement).

    Mesure : taux de repli (et motifs), nombres non justifiés dans les textes servis (doit être 0), latence de bout
    en bout (lire avec LLM + outils + rédaction + validation). Sans quota LLM, le repli vaut 100 % : c'est mesuré."""
    import os

    # Tâches synthétiques seulement : mode démonstration sur profils fictifs, mémoire vive (rien n'est gardé).
    os.environ.update(TAWJIH_LLM_DANS_API="1", TAWJIH_DEMO_FICTIF="1", TAWJIH_MEMOIRE="ram")
    from tawjih import llm
    from tawjih.agent import redaction as R
    from tawjih.agent.graphe import dossier, executer_agent

    taches = [json.loads(l) for l in (DOSSIER / f"taches-{jeu}.jsonl").read_text("utf-8").splitlines() if l.strip()]
    R.STATS.clear()
    lignes, ms = [], []
    from tawjih.nlu import Tour, v5

    for t in taches:
        profil = _profil_faits(t["profil"])
        # Par défaut la compréhension reste sans LLM : on mesure la rédaction seule, pas l'effet de la NLU.
        c = None if nlu_llm else v5.comprendre(t["message"], [Tour(**h) for h in t["historique"]], profil.connu(),
                                               avec_llm=False)
        e = executer_agent(t["message"], profil, t["historique"], c=c)
        v = R.valider(e["reponse"], dossier(e), e) if e["mode"] == "planifie" else {"ok": True, "nombres_hors_dossier": []}
        ms.append(e["ms"])
        lignes.append({"id": t["id"], "mode": e["mode"], "source": e["reponse"].debug.source if e["reponse"].debug else None,
                       "valide": v["ok"], "hors_dossier": v["nombres_hors_dossier"], "ms": e["ms"],
                       "reussie": reussie(t, faits_vus([b.model_dump() for b in e["reponse"].blocs], t["profil"])),
                       "texte": e["reponse"].blocs[0].texte if e["reponse"].blocs else ""})
    planifiees = [l for l in lignes if l["mode"] == "planifie"]
    ms.sort()
    resume = {
        "jeu": jeu, "modele": llm.modele(), "nlu_avec_llm": nlu_llm, "n": len(lignes), "planifiees": len(planifiees),
        "redaction_llm_servie": sum(l["source"] == "llm" for l in planifiees),
        "taux_repli": round(1 - sum(l["source"] == "llm" for l in planifiees) / max(len(planifiees), 1), 3),
        "motifs_repli": dict(R.STATS),
        "nombres_non_justifies_servis": sum(len(l["hors_dossier"]) for l in lignes),
        "reussite": round(sum(l["reussie"] for l in lignes) / len(lignes), 3),
        "latence_bout_en_bout_ms": {"p50": ms[len(ms) // 2], "p95": ms[int(0.95 * (len(ms) - 1))], "max": ms[-1]},
        "appels_llm": llm.MESURES.resume(),
    }
    SORTIE.parent.joinpath("p7").mkdir(parents=True, exist_ok=True)
    nom = f"redaction-{jeu}-{(llm.modele() or 'sans-llm').split('/')[-1]}"
    (SORTIE.parent / "p7" / f"{nom}.jsonl").write_text(
        "".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), "utf-8")
    (SORTIE.parent / "p7" / f"{nom}.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))
    return 0


def fiche() -> int:
    """Fiche de notation humaine (P7) : réponses LLM et gabarit des tâches de test, à l'aveugle (humain/PROTOCOLE_clarte.md)."""
    import csv

    from tawjih.agent import redaction as R
    from tawjih.agent.graphe import executer_agent

    src = SORTIE.parent / "p7" / "redaction-test.jsonl"
    llm_txt = {l["id"]: l["texte"] for l in map(json.loads, src.read_text("utf-8").splitlines())
               if l["source"] == "llm"} if src.exists() else {}
    taches = [json.loads(l) for l in (DOSSIER / "taches-test.jsonl").read_text("utf-8").splitlines() if l.strip()]
    lignes = []
    from tawjih.nlu import Tour, v5

    for t in taches:
        profil = _profil_faits(t["profil"])
        # Par défaut la compréhension reste sans LLM : on mesure la rédaction seule, pas l'effet de la NLU.
        c = None if nlu_llm else v5.comprendre(t["message"], [Tour(**h) for h in t["historique"]], profil.connu(),
                                               avec_llm=False)
        e = executer_agent(t["message"], profil, t["historique"], c=c)  # sans LLM : gabarit
        cartes = " | ".join(b.type for b in e["reponse"].blocs[1:])
        lignes.append({"tache": t["id"], "source": "gabarit", "message": t["message"], "section": t["profil"]["section"],
                       "reponse": e["reponse"].blocs[0].texte, "cartes": cartes})
        if t["id"] in llm_txt:
            lignes.append({**lignes[-1], "source": "llm", "reponse": llm_txt[t["id"]]})
    random.Random(GRAINE).shuffle(lignes)
    dossier = RACINE / "humain"
    with (dossier / "fiche-clarte.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["n", "message_eleve", "section", "reponse", "cartes", "clarte_1_5", "utilite_1_5", "confiance_1_5",
                    "remarque"])
        for i, l in enumerate(lignes, 1):
            w.writerow([i, l["message"], l["section"], l["reponse"], l["cartes"], "", "", "", ""])
    (dossier / "cle-clarte.json").write_text(json.dumps({i: {"tache": l["tache"], "source": l["source"]}
                                                         for i, l in enumerate(lignes, 1)}, indent=1), "utf-8")
    print(f"{len(lignes)} réponses → {dossier / 'fiche-clarte.csv'} (clé à part : cle-clarte.json)")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval agent")
    ap.add_argument("commande", choices=["taches", "mesurer", "redaction", "fiche"])
    ap.add_argument("--jeu", choices=["dev", "test"], default="test")
    ap.add_argument("--nlu-llm", action="store_true", help="redaction : la NLU passe aussi par le LLM.")
    a = ap.parse_args(argv)
    if a.commande == "taches":
        DOSSIER.mkdir(parents=True, exist_ok=True)
        for jeu, graine in (("dev", GRAINE), ("test", 7)):
            ts = generer(graine)
            (DOSSIER / f"taches-{jeu}.jsonl").write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in ts), "utf-8")
            print(f"{len(ts)} tâches → {DOSSIER / f'taches-{jeu}.jsonl'}")
        return 0
    if a.commande == "fiche":
        return fiche()
    return redaction(a.jeu, a.nlu_llm) if a.commande == "redaction" else mesurer(a.jeu)
