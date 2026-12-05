"""Les huit outils de l'agent (P6). Entrées et sorties Pydantic ; chaque nombre vient du moteur ou de la base.

chercher_filieres · calculer_score · verifier_eligibilite · seuils_historiques · chercher_documents · recommander ·
comparer · mettre_a_jour_profil

Chaque sortie porte des `faits` : des phrases courtes et vérifiables (« T(10700) = 167.25 »), qui forment le dossier
de faits donné à la rédaction (P7) et que le validateur compare à la réponse.
"""

from __future__ import annotations

from typing import Any, Callable

from pydantic import BaseModel, Field

from tawjih.moteur import catalogue
from tawjih.moteur.libelles import intitule


def f2(x: float | None) -> str:
    return "—" if x is None else f"{x:.2f}"


class Sortie(BaseModel):
    ok: bool = True
    erreur: str | None = None
    faits: list[str] = Field(default_factory=list)
    donnees: dict[str, Any] = Field(default_factory=dict)


# ─── 1. chercher_filieres ────────────────────────────────────────────────────


class EntreeFilieres(BaseModel):
    sujets: list[str] = Field(default_factory=list)
    ville: str | None = None
    section: str | None = None
    codes: list[str] = Field(default_factory=list, description="Codes déjà connus (cités, référencés, d'une école).")
    limite: int = 10


def chercher_filieres(e: EntreeFilieres) -> Sortie:
    from tawjih.nlu import politique

    cat = catalogue().filieres
    codes = [c for c in e.codes if c in cat] or list(politique.candidates(e.sujets, [], e.ville))
    hors_section = False
    if e.section:
        ouvertes = [c for c in codes if e.section in cat[c].offres]
        hors_section = bool(codes) and not ouvertes  # rien d'ouvert à sa section : on montre quand même, en le disant
        codes = ouvertes or codes
    codes = codes[: e.limite]
    items = [{"code": c, "intitule": intitule(cat[c].nom), "etablissement": cat[c].etablissement,
              "gouvernorat": cat[c].gouvernorat} for c in codes]
    return Sortie(ok=bool(items), erreur=None if items else "aucune_filiere",
                  faits=[f"filière {i['code']} : {i['intitule']} ({i['etablissement']})" for i in items],
                  donnees={"codes": codes, "items": items, "aucune_ouverte_a_la_section": hors_section})


# ─── 2. calculer_score ───────────────────────────────────────────────────────


class EntreeScore(BaseModel):
    section: str
    notes: dict[str, float]
    code: str


def calculer_score(e: EntreeScore) -> Sortie:
    from tawjih.chat.gabarits import manquantes_fg
    from tawjih.reco.scores import fg, resultat

    manque = manquantes_fg(e.section, e.notes)
    if manque:
        return Sortie(ok=False, erreur="notes_manquantes", donnees={"manquantes": manque})
    r = resultat(e.code, e.section, e.notes)
    if r.t is None:
        d: dict[str, Any] = {"code": e.code}
        if r.erreur == "notes_manquantes":  # dire lesquelles : matières de la formule T de cette filière
            o = catalogue().filieres[e.code].offres.get(e.section)
            d["manquantes"] = sorted(m for m in (o.formule.matieres if o and o.formule else ()) if m not in e.notes)
        return Sortie(ok=False, erreur=r.erreur, donnees=d)
    g = fg(e.section, e.notes)
    return Sortie(faits=[f"FG = {f2(g)}", f"T({e.code}) = {f2(r.t)}"],
                  donnees={"code": e.code, "fg": g, "t": r.t, "position": r.position})


# ─── 3. verifier_eligibilite ─────────────────────────────────────────────────


class EntreeEligibilite(BaseModel):
    section: str
    code: str


def verifier_eligibilite(e: EntreeEligibilite) -> Sortie:
    f = catalogue().filieres.get(e.code)
    if f is None:
        return Sortie(ok=False, erreur="code_inconnu")
    ouverte = e.section in f.offres
    faits = [f"{e.code} {'ouverte' if ouverte else 'non ouverte'} à la section {e.section}"]
    if f.conditions:
        faits.append(f"conditions {e.code} : {f.conditions[:120]}")
    return Sortie(faits=faits, donnees={"code": e.code, "ouverte": ouverte, "conditions": f.conditions,
                                         "sections": sorted(f.offres)})


# ─── 4. seuils_historiques ───────────────────────────────────────────────────


class EntreeSeuils(BaseModel):
    code: str
    section: str
    t: float | None = None


def seuils_historiques(e: EntreeSeuils) -> Sortie:
    from tawjih.moteur import comparer as comparer_t

    f = catalogue().filieres.get(e.code)
    o = f.offres.get(e.section) if f else None
    if o is None:
        return Sortie(ok=False, erreur="non_ouverte_a_la_section")
    connus = {a: s for a, s in sorted(o.seuils.items()) if s is not None}
    faits = [f"seuil {a} ({e.code}) = {f2(s)}" for a, s in connus.items()] or [f"pas de seuil publié pour {e.code}"]
    d: dict[str, Any] = {"code": e.code, "seuils": connus}
    if e.t is not None and connus:
        c = comparer_t(e.t, o.seuils)
        d["position"] = c.position
        faits.append(f"position de T({e.code}) : {c.position}")
    return Sortie(faits=faits, donnees=d)


# ─── 5. chercher_documents ───────────────────────────────────────────────────


class EntreeDocuments(BaseModel):
    question: str
    etat: dict | None = None


def chercher_documents(e: EntreeDocuments) -> Sortie:
    try:
        from tawjih import rag

        r = rag.chercher_documents(e.question, e.etat)
    except Exception as x:  # noqa: BLE001 — base ou modèle indisponible : l'agent le dit, sans inventer
        return Sortie(ok=False, erreur=f"recherche_indisponible:{type(x).__name__}")
    if not r.suffisant:
        return Sortie(ok=False, erreur="preuve_insuffisante", donnees={"raison": r.raison, "requete": r.requete})
    return Sortie(faits=[f"source : {c.document} p.{c.page}" for c in r.citations],
                  donnees={"citations": [c.__dict__ for c in r.citations], "requete": r.requete, "reclasse": r.reclasse})


# ─── 6. recommander ──────────────────────────────────────────────────────────


class EntreeReco(BaseModel):
    section: str | None
    notes: dict[str, float] = Field(default_factory=dict)
    interets: list[str] = Field(default_factory=list)
    sujets_aimes: list[str] = Field(default_factory=list)
    sujets_refuses: list[str] = Field(default_factory=list)
    ville: str | None = None
    limite: int = 3


def recommander(e: EntreeReco) -> Sortie:
    from tawjih.reco import ProfilReco, evaluer

    if not e.section:
        return Sortie(ok=False, erreur="section_manquante")
    items = evaluer(ProfilReco(section=e.section, notes=e.notes, interets=e.interets, sujets_aimes=e.sujets_aimes,
                               sujets_refuses=e.sujets_refuses))
    aucune_locale = False
    if e.ville:
        locaux = [i for i in items if i.gouvernorat == e.ville]
        aucune_locale = bool(items) and not locaux
        items = locaux or items
    top = items[: e.limite]
    return Sortie(ok=bool(top), erreur=None if top else "aucune_recommandation",
                  faits=[f"recommandée {i.code} ({i.categorie})" for i in top],
                  donnees={"items": [i.dict() for i in top], "aucune_locale": aucune_locale, "ville": e.ville})


# ─── 7. comparer ─────────────────────────────────────────────────────────────


class EntreeComparer(BaseModel):
    codes: list[str] = Field(min_length=2)
    section: str | None = None
    notes: dict[str, float] = Field(default_factory=dict)


def comparer(e: EntreeComparer) -> Sortie:
    cat = catalogue().filieres
    lignes, faits, inconnus = [], [], []
    for c in e.codes[:4]:
        if c not in cat:
            inconnus.append(c)
            continue
        f = cat[c]
        ligne: dict[str, Any] = {"code": c, "intitule": intitule(f.nom), "etablissement": f.etablissement,
                                 "ouverte": bool(e.section and e.section in f.offres)}
        if e.section and e.section in f.offres:
            s = calculer_score(EntreeScore(section=e.section, notes=e.notes, code=c)) if e.notes else None
            if s and s.ok:
                ligne["t"] = s.donnees["t"]
                faits.append(f"T({c}) = {f2(s.donnees['t'])}")
            elif s is not None:
                ligne["t_erreur"] = s.erreur
            h = seuils_historiques(EntreeSeuils(code=c, section=e.section, t=ligne.get("t")))
            ligne["seuils"] = h.donnees.get("seuils", {})
            faits += [x for x in h.faits if x.startswith("seuil 2025") or x.startswith("position")]
        lignes.append(ligne)
    return Sortie(ok=len(lignes) >= 2, erreur=None if len(lignes) >= 2 else "moins_de_deux_filieres", faits=faits,
                  donnees={"lignes": lignes, "codes_inconnus": inconnus})


# ─── 8. mettre_a_jour_profil ─────────────────────────────────────────────────


class EntreeProfil(BaseModel):
    eleve_id: str
    faits: dict[str, Any] = Field(description="Clé de fait → valeur (section, note:M, gout:informatique…).")


def mettre_a_jour_profil(e: EntreeProfil) -> Sortie:
    from tawjih.chat import faits as F
    from tawjih.chat.memoire import memoire

    mem = memoire()
    if not mem.eleve_existe(e.eleve_id):
        return Sortie(ok=False, erreur="eleve_inconnu")
    ecrits = []
    for cle, v in e.faits.items():
        if F.cle_valide(cle, v):
            F.choisir(mem, e.eleve_id, cle, v, source="agent")
            ecrits.append(cle)
    return Sortie(ok=bool(ecrits), faits=[f"profil mis à jour : {', '.join(ecrits)}"] if ecrits else [],
                  donnees={"cles": ecrits})


OUTILS: dict[str, tuple[type[BaseModel], Callable[[Any], Sortie]]] = {
    "chercher_filieres": (EntreeFilieres, chercher_filieres),
    "calculer_score": (EntreeScore, calculer_score),
    "verifier_eligibilite": (EntreeEligibilite, verifier_eligibilite),
    "seuils_historiques": (EntreeSeuils, seuils_historiques),
    "chercher_documents": (EntreeDocuments, chercher_documents),
    "recommander": (EntreeReco, recommander),
    "comparer": (EntreeComparer, comparer),
    "mettre_a_jour_profil": (EntreeProfil, mettre_a_jour_profil),
}


def appeler(nom: str, entree: dict) -> Sortie:
    """Appel validé : une entrée invalide est une erreur rendue, jamais une exception qui casse le graphe."""
    from tawjih.moteur.matieres import NotesInvalides, valider_notes

    modele, fn = OUTILS[nom]
    try:
        m = modele.model_validate(entree)
        if getattr(m, "notes", None):
            m = m.model_copy(update={"notes": valider_notes(m.notes, getattr(m, "section", None))})
        return fn(m)
    except NotesInvalides as x:  # une note mal rangée donnerait un score faux : on refuse et on dit pourquoi
        return Sortie(ok=False, erreur="notes_invalides", donnees={"erreurs": x.erreurs})
    except Exception as x:  # noqa: BLE001
        return Sortie(ok=False, erreur=f"entree_invalide:{type(x).__name__}:{str(x)[:120]}")
