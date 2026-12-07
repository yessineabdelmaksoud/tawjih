"""Évaluation du moteur de recommandation (P4).

  uv run tawjih-eval reco profils      # 80 profils synthétiques variés → reco/profils.jsonl (30 réglage, 50 test)
  uv run tawjih-eval reco pool         # candidats à juger : top-10 de chaque système → reco/lots/lot-*.jsonl
  uv run tawjih-eval reco regler       # grille de poids du moteur, sur les profils de RÉGLAGE seulement
  uv run tawjih-eval reco noter        # NDCG@10 (IC bootstrap), écarts appariés, contraintes, raisons → resultats/p4/

Jugements : pertinence 0–3 de chaque (profil, filière) du pool, annotation LLM assistée (reco/GUIDE_jugement.md),
dans reco/jugements.jsonl. Les profils sont synthétiques : aucune donnée d'élève réel.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
from pathlib import Path

from .donnees import RACINE
from .stats import bootstrap, moyenne

DOSSIER = RACINE / "reco"
SORTIE = RACINE / "resultats" / "p4"
SYSTEMES = ("moteur", "marge", "alignement", "aleatoire", "front")
K = 10
GRAINE = 2026


# ─── Profils ─────────────────────────────────────────────────────────────────


def _matieres(section: str) -> list[str]:
    from tawjih.moteur import catalogue
    from tawjih.reco.scores import _regles

    ms = set(_regles().coefficients_fg[section])
    for f in catalogue().filieres.values():
        o = f.offres.get(section)
        if o and o.formule:
            ms |= set(o.formule.matieres)
    return sorted(ms)


def generer_profils(n: int = 80) -> list[dict]:
    from tawjih.moteur import catalogue
    from tawjih.moteur.matieres import SECTIONS
    from tawjih.nlu import filieres_par_sujet, sujets

    rnd = random.Random(GRAINE)
    cat = catalogue()
    tous = [k for k, s in sujets().items() if not s.hors_guide]
    univs = sorted({f.tutelle for f in cat.filieres.values()})
    gouvs = sorted({f.gouvernorat for f in cat.filieres.values() if f.gouvernorat})
    poids_sections = {"mathematiques": 3, "sciences_experimentales": 4, "economie_gestion": 3, "lettres": 3,
                      "sciences_techniques": 2, "sciences_informatique": 2, "sport": 1}
    sections = [s for s, w in poids_sections.items() for _ in range(w)]
    profils = []
    for i in range(n):
        section = sections[i % len(sections)] if i < len(sections) else rnd.choice(sections)
        niveau = rnd.choice([9.5, 11, 12.5, 14, 15.5, 17])
        notes = {m: round(min(20, max(4, rnd.gauss(niveau, 2.2))) * 4) / 4 for m in _matieres(section)}
        notes["MG"] = round(min(19, max(9, rnd.gauss(niveau, 0.8))), 2)
        # Sujets aimés : surtout parmi ceux ouverts à la section (comme un vrai élève), parfois un sujet fermé.
        ouverts = [k for k in tous if any(section in cat.filieres[c].offres for c in filieres_par_sujet(k)
                                          if c in cat.filieres)]
        aimes = rnd.sample(ouverts, rnd.choice([0, 1, 1, 2, 2, 3]))
        refuses = rnd.sample([k for k in ouverts if k not in aimes], rnd.choice([0, 0, 1, 2]))
        interets = sorted({x for k in aimes for x in sujets()[k].interets}) if aimes and rnd.random() < 0.6 else (
            rnd.sample(["tech", "science", "sante", "business", "creativite", "aider", "langues", "sport"],
                       rnd.choice([1, 2])) if not aimes else [])
        mobilite = rnd.choice(["peut_bouger", "peut_bouger", "reste"])
        gouv = rnd.choice(gouvs) if rnd.random() < 0.6 else None
        u = rnd.sample(univs, rnd.choice([0, 0, 1, 2]))
        profils.append({
            "id": f"p{i + 1:03d}", "split": "reglage" if i % 8 in (0, 3, 6) else "test",
            "section": section, "notes": notes, "sujets_aimes": aimes, "sujets_refuses": refuses,
            "interets": interets, "universites": u, "gouvernorat": gouv, "mobilite": mobilite,
            "description": _decrire(section, notes, aimes, refuses, interets, u, gouv, mobilite),
        })
    return profils


def _decrire(section, notes, aimes, refuses, interets, u, gouv, mobilite) -> str:
    from tawjih.moteur.matieres import SECTIONS
    from tawjih.nlu import sujets

    s = sujets()
    morceaux = [f"Bac {SECTIONS[section]}, moyenne {notes['MG']}."]
    if aimes:
        morceaux.append("Aime : " + ", ".join(s[k].libelle for k in aimes) + ".")
    if refuses:
        morceaux.append("Ne veut pas : " + ", ".join(s[k].libelle for k in refuses) + ".")
    if interets:
        morceaux.append("Intérêts : " + ", ".join(interets) + ".")
    if gouv:
        morceaux.append(f"Habite le gouvernorat de {gouv}.")
    if u:
        morceaux.append("Universités préférées : " + ", ".join(u) + ".")
    morceaux.append("Veut rester dans sa région." if mobilite == "reste" else "Peut changer de ville.")
    return " ".join(morceaux)


def profil_reco(p: dict):
    from tawjih.reco import ProfilReco

    return ProfilReco(**{k: p[k] for k in ("section", "notes", "interets", "sujets_aimes", "sujets_refuses",
                                           "universites", "gouvernorat", "mobilite")})


def charger(nom: str) -> list[dict]:
    f = DOSSIER / nom
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []


def ecrire(chemin: Path, lignes: list[dict]) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text("".join(json.dumps(l, ensure_ascii=False) + "\n" for l in lignes), encoding="utf-8")


# ─── Pool à juger ────────────────────────────────────────────────────────────


def fiche(code: str, p: dict) -> dict:
    """Ce que voit le juge pour une filière : identité, ville, et son score T face aux seuils (calculés par le moteur)."""
    from tawjih.moteur import catalogue
    from tawjih.moteur.libelles import DOMAINES_FR, intitule
    from tawjih.reco.scores import resultat

    f = catalogue().filieres[code]
    o = f.offres.get(p["section"])
    r = resultat(code, p["section"], p["notes"])
    return {"code": code, "intitule": intitule(f.nom), "etablissement": f.etablissement, "universite": f.tutelle,
            "gouvernorat": f.gouvernorat or "?", "domaine": DOMAINES_FR.get(f.domaine, f.domaine),
            "t_eleve": r.t, "seuils_passes": {str(a): s for a, s in (o.seuils if o else {}).items()}}


def pool() -> None:
    from tawjih.reco.moteur import classement

    profils = charger("profils.jsonl")
    lots: list[list[dict]] = [[] for _ in range(8)]
    total = 0
    for i, p in enumerate(profils):
        pr = profil_reco(p)
        codes: list[str] = []
        for s in SYSTEMES:
            for c in classement(s, pr, graine=GRAINE + i)[:K]:
                if c not in codes:
                    codes.append(c)
        random.Random(i).shuffle(codes)  # le juge ne voit pas quel système a proposé quoi
        total += len(codes)
        lots[i % 8].append({"profil_id": p["id"], "profil": p["description"],
                            "candidats": [fiche(c, p) for c in codes]})
    for j, lot in enumerate(lots):
        ecrire(DOSSIER / "lots" / f"lot-{j + 1}.jsonl", lot)
    print(f"{len(profils)} profils, {total} paires à juger → {DOSSIER / 'lots'}")


# ─── Mesures ─────────────────────────────────────────────────────────────────


def ndcg(classes: list[str], gains: dict[str, int], k: int = K) -> float:
    """NDCG@k « condensé » (Sakai 2007) : les filières non jugées sont retirées du classement avant le calcul.
    Sans cela, tout système autre que ceux du pool est puni pour des filières que personne n'a jugées."""
    import math

    classes = [c for c in classes if c in gains]

    dcg = sum((2 ** gains.get(c, 0) - 1) / math.log2(r + 2) for r, c in enumerate(classes[:k]))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum((2 ** g - 1) / math.log2(r + 2) for r, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def jugements() -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for l in charger("jugements.jsonl"):
        out.setdefault(l["profil_id"], {})[l["code"]] = int(l["pertinence"])
    return out


def violations(p: dict, codes: list[str]) -> list[str]:
    """Filières du top-K qui violent une contrainte dure : section, sujet refusé, lieu si l'élève reste."""
    from tawjih.moteur import catalogue
    from tawjih.nlu import filieres_par_sujet

    cat = catalogue()
    refuses = set().union(*(set(filieres_par_sujet(k)) for k in p["sujets_refuses"])) if p["sujets_refuses"] else set()
    out = []
    for c in codes[:K]:
        f = cat.filieres[c]
        lieu_ok = p["mobilite"] != "reste" or not (p["universites"] or p["gouvernorat"]) or (
            f.tutelle in p["universites"] or f.gouvernorat == p["gouvernorat"])
        if p["section"] not in f.offres or c in refuses or not lieu_ok:
            out.append(c)
    return out


def mesurer(profils: list[dict], juges: dict, poids: dict | None = None) -> dict[str, list[float]]:
    from tawjih.reco import moteur

    ancien = dict(moteur.POIDS)
    if poids:
        moteur.POIDS.update(poids)
    try:
        res: dict[str, list[float]] = {s: [] for s in SYSTEMES}
        for i, p in enumerate(profils):
            if p["id"] not in juges:
                continue
            pr = profil_reco(p)
            for s in SYSTEMES:
                res[s].append(ndcg(moteur.classement(s, pr, graine=GRAINE + int(p["id"][1:]) - 1), juges[p["id"]]))
        return res
    finally:
        moteur.POIDS.clear()
        moteur.POIDS.update(ancien)


def _criteres(items) -> list[tuple[str, tuple]]:
    a = lambda i: i.alignement  # noqa: E731
    return [(i.code, (bool(a(i)["sujets_correspondants"]), bool(a(i)["interets_correspondants"]), a(i)["semantique"],
                      i.faisabilite["proba"], i.notes["fit"], i.contraintes["score"])) for i in items]


def _classer(crit, poids: dict, echelle: dict | None = None) -> list[str]:
    from tawjih.reco.moteur import alignement

    w = (poids["alignement"], poids["faisabilite"], poids["notes"], poids["contraintes"])

    def score(c):
        vals = (alignement(c[0], c[1], c[2], echelle), *c[3:])
        return sum(x * (v if v is not None else 0.5) for x, v in zip(w, vals))

    return [k for k, _ in sorted(crit, key=lambda kc: (-score(kc[1]), kc[0]))]


def regler() -> dict:
    """Grille de poids sur les profils de RÉGLAGE ; les critères de chaque filière sont calculés une seule fois."""
    from tawjih.reco import evaluer

    juges = jugements()
    profils = [p for p in charger("profils.jsonl") if p["split"] == "reglage" and p["id"] in juges]
    crits = {p["id"]: _criteres(evaluer(profil_reco(p))) for p in profils}
    grille = [x / 20 for x in range(0, 21)]
    essais = []
    echelles = [{"exact": 1.0, "interet": i, "semantique": s} for i in (0.5, 0.6, 0.7, 0.8)
                for s in (0.4, 0.6, 0.8, 1.0)]
    grille = [x / 10 for x in range(0, 11)]
    for ech in echelles:
        for a, f, n in itertools.product(grille, grille, [0.0, 0.05, 0.1]):
            c = round(1 - a - f - n, 4)
            if c < -1e-9 or a < 0.2:
                continue
            poids = {"alignement": a, "faisabilite": f, "notes": n, "contraintes": max(c, 0.0)}
            v = moyenne([ndcg(_classer(crits[p["id"]], poids, ech), juges[p["id"]]) for p in profils])
            essais.append((round(v, 4), {**poids, "echelle": ech}))
    essais.sort(key=lambda x: -x[0])
    meilleur = essais[0]
    SORTIE.mkdir(parents=True, exist_ok=True)
    (SORTIE / "reglage.json").write_text(json.dumps({"meilleur": meilleur[1], "ndcg_reglage": meilleur[0],
                                                     "top10": essais[:10], "n_profils": len(profils)}, indent=1))
    print(f"meilleurs poids (réglage, {len(profils)} profils) : {meilleur[1]} → NDCG@10 {meilleur[0]:.3f}")
    for v, w in essais[:5]:
        print(f"  {v:.3f}  {w}")
    return meilleur[1]


def verifier_raisons(profils: list[dict]) -> tuple[int, int, list[str]]:
    """Chaque raison affichée renvoie à un champ calculé, présent et non vide, cohérent avec le texte."""
    from tawjih.reco import evaluer
    from tawjih.reco.moteur import resoudre

    n = ok = 0
    erreurs = []
    for p in profils:
        for it in evaluer(profil_reco(p))[:K]:
            d = it.dict()
            for r in d["raisons"] + d["ecarts"]:
                n += 1
                try:
                    v = resoudre(d, r["champ"])
                except KeyError:
                    erreurs.append(f"{p['id']} {it.code} champ absent {r['champ']}")
                    continue
                if v is None or v == [] or v is False and not r["texte"].startswith("Hors"):
                    erreurs.append(f"{p['id']} {it.code} champ vide {r['champ']}")
                    continue
                ok += 1
    return ok, n, erreurs


def noter() -> int:
    juges = jugements()
    tous = charger("profils.jsonl")
    test = [p for p in tous if p["split"] == "test" and p["id"] in juges]
    res = mesurer(test, juges)
    SORTIE.mkdir(parents=True, exist_ok=True)
    lignes = [f"# P4 — moteur de recommandation, profils de test ({len(test)} profils jugés)\n",
              "| Système | NDCG@10 | IC 95 % | violations de contraintes (top-10) |", "|---|---|---|---|"]
    resume = {}
    for s in SYSTEMES:
        lo, hi = bootstrap(res[s], moyenne)
        v = sum(len(violations(p, __import__("tawjih.reco.moteur", fromlist=["x"]).classement(
            s, profil_reco(p), graine=GRAINE + int(p["id"][1:]) - 1))) for p in test)
        resume[s] = {"ndcg10": moyenne(res[s]), "ic": [lo, hi], "violations": v}
        lignes.append(f"| {s} | {moyenne(res[s]):.3f} | [{lo:.3f}, {hi:.3f}] | {v} |")
    meilleure = max((s for s in SYSTEMES if s != "moteur"), key=lambda s: resume[s]["ndcg10"])
    diffs = [a - b for a, b in zip(res["moteur"], res[meilleure])]
    lo, hi = bootstrap(diffs, moyenne)
    resume["ecart_vs_meilleure_baseline"] = {"baseline": meilleure, "diff": moyenne(diffs), "ic": [lo, hi]}
    ok, n, err = verifier_raisons(test)
    resume["raisons_verifiables"] = {"ok": ok, "n": n, "erreurs": err[:20]}
    lignes += ["", f"Moteur − meilleure baseline ({meilleure}) : {moyenne(diffs):+.3f} [IC 95 % {lo:+.3f}, {hi:+.3f}]"
               f" (bootstrap apparié, {len(diffs)} profils).",
               f"Raisons vérifiables par un champ calculé : {ok}/{n}."]
    (SORTIE / "rapport.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    (SORTIE / "resultats.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print("\n".join(lignes))
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="tawjih-eval reco")
    ap.add_argument("commande", choices=["profils", "pool", "regler", "noter"])
    a = ap.parse_args(argv)
    if a.commande == "profils":
        ps = generer_profils()
        ecrire(DOSSIER / "profils.jsonl", ps)
        print(f"{len(ps)} profils → {DOSSIER / 'profils.jsonl'} "
              f"({sum(p['split'] == 'reglage' for p in ps)} réglage, {sum(p['split'] == 'test' for p in ps)} test)")
    elif a.commande == "pool":
        pool()
    elif a.commande == "regler":
        regler()
    else:
        return noter()
    return 0
