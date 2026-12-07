"""Moteur de recommandation (P4) : filtre dur → faisabilité → alignement → classement multicritère documenté.

1. Filtre dur. Filière ouverte à la section de l'élève ; aucune filière d'un sujet refusé ; si l'élève reste sur
   place (`mobilite = reste`) et a donné des universités ou un gouvernorat, seulement celles-là.
2. Faisabilité. Le score T (moteur, seule source des nombres) contre la distribution des seuils passés :
   seuil de l'an prochain ~ Normale(moyenne des seuils publiés, σ), σ = max(écart-type observé, σ_min) ;
   σ_min = variation médiane d'une année à l'autre sur tout le catalogue. Une ou zéro année publiée : drapeau
   `historique_court` (σ doublé avec une année, probabilité inconnue sans aucune).
3. Alignement.
   - sujets : la filière appartient à un sujet aimé (règles du catalogue, exactes) ;
   - sémantique : similarité BGE-M3 entre la fiche de la filière et les sujets aimés / intérêts (vecteurs calculés
     hors ligne, tawjih-data/scripts/vecteurs_reco.py), ramenée à [0, 1] sur les filières éligibles ;
   - notes : les matières de la formule T où l'élève est au-dessus de sa moyenne (points forts) ;
   - contraintes souples : université préférée, même gouvernorat.
4. Classement. score = Σ poids × critère (POIDS ci-dessous, réglés sur les 30 profils de réglage seulement,
   NDCG@10 condensé 0,910) ; un critère inconnu vaut 0,5 (neutre). Les contraintes souples ont un poids nul au
   réglage : elles restent affichées comme raisons, et le filtre dur couvre l'élève qui ne veut pas bouger. Chaque raison affichée renvoie à un champ calculé (`Raison.champ`).
"""

from __future__ import annotations

import math
import random
import statistics
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from tawjih.moteur import catalogue, dossier_donnees
from tawjih.nlu import filieres_par_sujet, sujets

from .scores import fg, resultat

POIDS = {"alignement": 0.8, "faisabilite": 0.1, "notes": 0.1, "contraintes": 0.0}
SEUIL_ALIGNE = 0.6
# Échelle d'alignement : sujet aimé (règle exacte du catalogue) ; intérêt déclaré (domaine) : au moins `interet` ;
# sinon proximité sémantique × `semantique`. Réglée avec POIDS sur les profils de réglage (tawjih-eval reco regler).
ECHELLE = {"exact": 1.0, "interet": 0.7, "semantique": 0.8}


def alignement(exact: bool, interet: bool, sem: float | None, echelle: dict | None = None) -> float | None:
    e = echelle or ECHELLE
    if exact:
        return e["exact"]
    s = None if sem is None else e["semantique"] * sem
    if interet:
        return max(e["interet"], s or 0.0)
    return s  # alignement à partir duquel une filière « correspond »
CATEGORIES = {
    "correspond": ("Correspondent à ce que tu cherches", "Liées à ce que tu aimes, et atteignables d'après les seuils passés."),
    "ambitieux": ("Ambitieux", "Liées à ce que tu aimes, mais ton score est sous les seuils passés : à tenter sans tout miser."),
    "repli": ("Options de repli", "Ton score dépasse nettement les seuils passés ; moins liées à ce que tu as dit aimer."),
    "explorer": ("À explorer", "Ouvertes à ta section, un peu à côté de tes préférences."),
}


@dataclass
class ProfilReco:
    section: str | None
    notes: dict[str, float] = field(default_factory=dict)
    interets: list[str] = field(default_factory=list)
    sujets_aimes: list[str] = field(default_factory=list)
    sujets_refuses: list[str] = field(default_factory=list)
    universites: list[str] = field(default_factory=list)
    gouvernorat: str | None = None
    mobilite: str = "peut_bouger"


@dataclass
class Raison:
    texte: str
    champ: str


@dataclass
class Item:
    code: str
    nom: str
    etablissement: str
    tutelle: str
    gouvernorat: str
    categorie: str
    score: float
    t: float | None
    position: str | None
    marge: float | None
    faisabilite: dict[str, Any]
    alignement: dict[str, Any]
    notes: dict[str, Any]
    contraintes: dict[str, Any]
    raisons: list[Raison]
    ecarts: list[Raison]

    def dict(self) -> dict:
        return asdict(self)


# ─── Données précalculées ────────────────────────────────────────────────────


@lru_cache(maxsize=1)
def _vecteurs():
    import numpy as np

    chemin = Path(dossier_donnees()) / "clean/reco_vecteurs.npz"
    if not chemin.exists():
        return None
    d = np.load(chemin)
    return {
        "np": np,
        "index": {str(k): i for i, k in enumerate(d["codes"])},
        "F": d["filieres"].astype(np.float32),
        "sujets": {str(k): v.astype(np.float32) for k, v in zip(d["sujets_cles"], d["sujets"])},
        "interets": {str(k): v.astype(np.float32) for k, v in zip(d["interets_cles"], d["interets"])},
    }


@lru_cache(maxsize=1)
def sigma_min() -> float:
    """Variation médiane d'une année à l'autre du score du dernier orienté, sur tout le catalogue."""
    deltas = []
    for f in catalogue().filieres.values():
        for o in f.offres.values():
            v = [o.seuils[a] for a in sorted(o.seuils) if o.seuils[a] is not None]
            deltas += [abs(b - a) for a, b in zip(v, v[1:])]
    return statistics.median(deltas) if deltas else 5.0


# ─── Critères ────────────────────────────────────────────────────────────────


def faisabilite(t: float | None, seuils: dict[int, float | None]) -> dict[str, Any]:
    connus = {a: s for a, s in sorted(seuils.items()) if s is not None}
    d: dict[str, Any] = {"annees_connues": len(connus), "historique_court": len(connus) <= 1, "proba": None,
                         "annees_au_dessus": None, "moyenne_seuils": None, "sigma": None}
    if connus:
        moy = sum(connus.values()) / len(connus)
        sd = statistics.pstdev(connus.values()) if len(connus) > 1 else 0.0
        sigma = max(sd, sigma_min()) * (2 if len(connus) == 1 else 1)
        d.update(moyenne_seuils=round(moy, 3), sigma=round(sigma, 3))
        if t is not None:
            d["proba"] = round(0.5 * (1 + math.erf((t - moy) / (sigma * math.sqrt(2)))), 3)
            d["annees_au_dessus"] = sum(1 for s in connus.values() if t >= s)
    return d


def points_forts(formule, notes: dict[str, float]) -> dict[str, Any]:
    if formule is None or "MG" not in notes:
        return {"fit": None, "points_forts": [], "matieres_formule": sorted(formule.matieres) if formule else []}
    ms = sorted(m for m in formule.matieres if m in notes)
    if not ms:
        return {"fit": None, "points_forts": [], "matieres_formule": sorted(formule.matieres)}
    ecart = sum(notes[m] - notes["MG"] for m in ms) / len(ms)
    return {"fit": round(1 / (1 + math.exp(-ecart / 1.5)), 3), "points_forts": [m for m in ms if notes[m] > notes["MG"]],
            "matieres_formule": sorted(formule.matieres)}


def manquantes(section: str, formule, notes: dict[str, float]) -> list[str]:
    from .scores import _regles

    besoin = set(_regles().coefficients_fg.get(section, {})) | (set(formule.matieres) if formule else set())
    return sorted(m for m in besoin if m not in notes)


def _sujets_de(code: str, cles: list[str]) -> list[str]:
    return [k for k in cles if code in set(filieres_par_sujet(k))]


def _semantique(codes: list[str], p: ProfilReco) -> dict[str, float | None]:
    v = _vecteurs()
    prefs = []
    if v is not None:
        prefs = [(v["sujets"][k], 1.0) for k in p.sujets_aimes if k in v["sujets"]] + [
            (v["interets"][i], 0.8) for i in p.interets if i in v["interets"]]
    if not prefs:
        return {c: None for c in codes}
    np = v["np"]
    idx = [v["index"].get(c) for c in codes]
    brut = {}
    for c, i in zip(codes, idx):
        if i is not None:
            brut[c] = max(w * float(v["F"][i] @ q) for q, w in prefs)
    if not brut:
        return {c: None for c in codes}
    lo, hi = min(brut.values()), max(brut.values())
    return {c: (round((brut[c] - lo) / (hi - lo), 3) if hi > lo else 0.5) if c in brut else None for c in codes}


# ─── Moteur ──────────────────────────────────────────────────────────────────


def eligibles(p: ProfilReco) -> list[str]:
    """Filtre dur : section, sujets refusés, et lieux si l'élève reste sur place."""
    if not p.section:
        return []
    refuses = set().union(*(set(filieres_par_sujet(k)) for k in p.sujets_refuses)) if p.sujets_refuses else set()
    out = []
    for f in catalogue().filieres.values():
        if p.section not in f.offres or f.code in refuses:
            continue
        if p.mobilite == "reste" and (p.universites or p.gouvernorat):
            if not (f.tutelle in p.universites or (p.gouvernorat and f.gouvernorat == p.gouvernorat)):
                continue
        out.append(f.code)
    return out


def evaluer(p: ProfilReco, codes: list[str] | None = None) -> list[Item]:
    cat = catalogue()
    codes = eligibles(p) if codes is None else codes
    fg_ = fg(p.section, p.notes) if p.section else None
    sem = _semantique(codes, p)
    noms_sujets = {k: s.libelle for k, s in sujets().items()}
    from .baseline_front import INTERETS_PAR_DOMAINE
    from tawjih.chat.faits import INTERETS_LABEL

    items = []
    for code in codes:
        f = cat.filieres[code]
        o = f.offres.get(p.section)
        r = resultat(code, p.section, p.notes, fg_) if fg_ is not None else None
        t = r.t if r else None
        fa = faisabilite(t, o.seuils if o else {})
        nf = points_forts(o.formule if o else None, p.notes)
        exacts = _sujets_de(code, p.sujets_aimes)
        interets = [i for i in INTERETS_PAR_DOMAINE.get(f.domaine, []) if i in p.interets]
        al = {"sujets_correspondants": exacts, "interets_correspondants": interets, "semantique": sem.get(code)}
        a = alignement(bool(exacts), bool(interets), sem.get(code))
        al["score"] = a
        ct = {"universite_preferee": (f.tutelle in p.universites) if p.universites else None,
              "meme_gouvernorat": (f.gouvernorat == p.gouvernorat) if p.gouvernorat and f.gouvernorat else None}
        connus = [x for x in ct.values() if x is not None]
        c_score = (sum(connus) / len(connus)) if connus else None
        ct["score"] = c_score
        crit = {"alignement": a, "faisabilite": fa["proba"], "notes": nf["fit"], "contraintes": c_score}
        score = sum(POIDS[k] * (v if v is not None else 0.5) for k, v in crit.items())
        marge = round(t - fa["moyenne_seuils"], 3) if t is not None and fa["moyenne_seuils"] is not None else None

        raisons: list[Raison] = []
        ecarts: list[Raison] = []
        if exacts:
            raisons.append(Raison("Correspond à ce que tu aimes : " + ", ".join(noms_sujets.get(k, k) for k in exacts),
                                  "alignement.sujets_correspondants"))
        elif interets:
            raisons.append(Raison("Liée à tes intérêts : " + ", ".join(INTERETS_LABEL.get(i, i) for i in interets),
                                  "alignement.interets_correspondants"))
        elif al["semantique"] is not None and al["semantique"] >= 0.7:
            raisons.append(Raison("Proche de ce que tu as dit aimer (contenu de la fiche)", "alignement.semantique"))
        if fa["proba"] is not None:
            n, k = fa["annees_connues"], fa["annees_au_dessus"]
            phrase = (f"Ton score T dépasse le dernier orienté des {n} années publiées" if k == n else
                      f"Ton score T dépasse le dernier orienté {k} année(s) sur {n}" if k else
                      f"Ton score T est sous le dernier orienté des {n} années publiées")
            (raisons if k else ecarts).append(Raison(phrase, "faisabilite.annees_au_dessus"))
        elif t is None and p.section:
            nf["manquantes"] = manquantes(p.section, o.formule if o else None, p.notes)
            if nf["manquantes"]:
                ecarts.append(Raison("Score T pas encore calculable : il manque des notes (" +
                                     ", ".join(nf["manquantes"]) + ")", "notes.manquantes"))
        if fa["historique_court"]:
            ecarts.append(Raison("Peu d'historique de seuils : chances estimées avec prudence", "faisabilite.historique_court"))
        if nf["points_forts"]:
            raisons.append(Raison("Tes points forts comptent dans son score : " + ", ".join(nf["points_forts"]),
                                  "notes.points_forts"))
        if ct["universite_preferee"]:
            raisons.append(Raison("Dans une de tes universités", "contraintes.universite_preferee"))
        elif ct["universite_preferee"] is False:
            ecarts.append(Raison("Hors de tes universités", "contraintes.universite_preferee"))
        if ct["meme_gouvernorat"]:
            raisons.append(Raison("Dans ton gouvernorat", "contraintes.meme_gouvernorat"))

        proba = fa["proba"]
        if a is not None and a >= SEUIL_ALIGNE:
            categorie = "ambitieux" if proba is not None and proba < 0.4 else "correspond"
        elif proba is not None and proba >= 0.8:
            categorie = "repli"
        else:
            categorie = "explorer"
        items.append(Item(code=code, nom=f.nom, etablissement=f.etablissement, tutelle=f.tutelle,
                          gouvernorat=f.gouvernorat, categorie=categorie, score=round(score, 4), t=t,
                          position=r.position if r else None, marge=marge, faisabilite=fa, alignement=al, notes=nf,
                          contraintes=ct, raisons=raisons, ecarts=ecarts))
    items.sort(key=lambda x: (-x.score, x.code))
    return items


# ─── Baselines (évaluation P4) ───────────────────────────────────────────────


def classement(systeme: str, p: ProfilReco, graine: int = 0) -> list[str]:
    """Codes classés par un système : moteur | marge | alignement | aleatoire | front."""
    if systeme == "moteur":
        return [i.code for i in evaluer(p)]
    if systeme == "front":
        from .baseline_front import classer

        ref = set(eligibles(ProfilReco(section=p.section)))
        return [c for c, *_ in classer(p.section, p.interets, p.notes) if c in ref] if p.section else []
    items = evaluer(p)
    if systeme == "marge":
        return [i.code for i in sorted(items, key=lambda i: (-(i.marge if i.marge is not None else -1e9), i.code))]
    if systeme == "alignement":
        return [i.code for i in sorted(items, key=lambda i: (-(i.alignement["score"] or 0), i.code))]
    if systeme == "aleatoire":
        codes = sorted(i.code for i in items)
        random.Random(graine).shuffle(codes)
        return codes
    raise ValueError(systeme)


def resoudre(item: dict, champ: str) -> Any:
    """Valeur d'un champ pointé par une raison (`faisabilite.proba`, `t`…)."""
    v: Any = item
    for k in champ.split("."):
        if not isinstance(v, dict) or k not in v:
            raise KeyError(champ)
        v = v[k]
    return v
