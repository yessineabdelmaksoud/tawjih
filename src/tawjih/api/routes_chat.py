"""Routes de conversation et de profil (P2). Le client affiche ; toute la logique est ici."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from tawjih.chat import faits as F
from tawjih.chat.memoire import memoire, purger_si_du, retention
from tawjih.chat.service import EtatProfil, FaitVue, RequeteChat, ReponseChat, tour, vue_faits, vue_profil

routeur = APIRouter(prefix="/api", tags=["conversation"])


def _absent(eleve_id: str) -> JSONResponse:
    return JSONResponse(status_code=404, content={"erreur": "eleve_inconnu", "message": f"Élève {eleve_id} inconnu.",
                                                  "details": None})


@routeur.post("/chat", response_model=ReponseChat)
def chat(req: RequeteChat) -> ReponseChat:
    """Un tour : message tapé, réponse à une carte de clarification, ou réponse à une demande de confirmation.

    Réponse : blocs typés à afficher tels quels, suggestions, sources, état du profil et du dialogue.
    Le LLM n'est appelé que si TAWJIH_LLM_DANS_API=1 (et ne reçoit aucun nombre de l'élève)."""
    purger_si_du(memoire())
    return tour(req)


class RequeteAgent(BaseModel):
    message: str
    eleve_id: str | None = None
    historique: list[dict] = []


@routeur.post("/agent")
def agent(req: RequeteAgent):
    """Expérimental (P6/P7), désactivé par défaut (TAWJIH_AGENT=1) : graphe LangGraph pour les demandes composées.

    Lit le profil de l'élève (sans l'écrire) ; rend les blocs, la trace du graphe et la validation du texte."""
    import os

    if os.environ.get("TAWJIH_AGENT", "0") != "1":
        return JSONResponse(status_code=404, content={"erreur": "agent_desactive", "message": "TAWJIH_AGENT=1 pour l'activer.",
                                                      "details": None})
    from tawjih.agent import executer_agent

    mem = memoire()
    profil = F.profil(mem.faits(req.eleve_id)) if req.eleve_id and mem.eleve_existe(req.eleve_id) else F.Profil()
    e = executer_agent(req.message, profil, req.historique[-8:])
    return {"reponse": e["reponse"].model_dump(), "mode": e["mode"], "trace": e["trace"], "validation": e.get("validation"),
            "ms": e["ms"]}


class ProfilComplet(BaseModel):
    eleve_id: str
    profil: EtatProfil
    faits: list[FaitVue]
    retention_jours: int


@routeur.post("/eleves", response_model=ProfilComplet, status_code=201)
def creer_eleve():
    """Crée un élève vide (pour remplir son profil avant toute conversation)."""
    mem = memoire()
    return lire_profil(mem.creer_eleve())


@routeur.get("/eleves/{eleve_id}/profil", response_model=ProfilComplet)
def lire_profil(eleve_id: str, historique: bool = False):
    """Ce que Tawjih sait de l'élève : le profil dérivé et les faits (avec `historique`, aussi les faits remplacés
    ou rejetés), chacun avec son statut : confirmé, déduit ou à confirmer."""
    mem = memoire()
    if not mem.eleve_existe(eleve_id):
        return _absent(eleve_id)
    faits = vue_faits(mem, eleve_id)
    if not historique:
        faits = [f for f in faits if f.remplace_par is None and not f.rejete]
    return ProfilComplet(eleve_id=eleve_id, profil=vue_profil(F.profil(mem.faits(eleve_id))), faits=faits,
                         retention_jours=retention().days)


class Correction(BaseModel):
    cle: str
    valeur: Any = None


@routeur.put("/eleves/{eleve_id}/faits", response_model=ProfilComplet)
def corriger(eleve_id: str, corr: Correction):
    """Correction par l'élève : la nouvelle valeur est confirmée et remplace l'ancienne (gardée dans l'historique).
    `valeur: null` oublie le fait."""
    mem = memoire()
    if not mem.eleve_existe(eleve_id):
        return _absent(eleve_id)
    if not F.cle_valide(corr.cle, corr.valeur):
        return JSONResponse(status_code=422, content={"erreur": "fait_invalide", "message": f"Clé ou valeur invalide : {corr.cle}",
                                                      "details": None})
    if corr.valeur is None:
        F.oublier(mem, eleve_id, corr.cle)
    else:
        F.choisir(mem, eleve_id, corr.cle, corr.valeur, source="correction")
    return lire_profil(eleve_id)


@routeur.post("/eleves/{eleve_id}/faits/{fait_id}/confirmation", response_model=ProfilComplet)
def confirmer(eleve_id: str, fait_id: int, accepte: bool):
    mem = memoire()
    if not mem.eleve_existe(eleve_id):
        return _absent(eleve_id)
    F.confirmer(mem, eleve_id, fait_id, accepte)
    return lire_profil(eleve_id)


@routeur.delete("/eleves/{eleve_id}")
def effacer(eleve_id: str) -> dict:
    """Effacement complet : élève, conversations, tours et faits. Rien n'est gardé."""
    mem = memoire()
    return {"efface": mem.eleve_existe(eleve_id), "lignes": mem.effacer_eleve(eleve_id)}


class RequeteReco(BaseModel):
    eleve_id: str | None = None
    profil: dict | None = None  # sans élève : section, notes, interets, sujets_aimes, sujets_refuses, universites…
    categorie: str | None = None
    limite: int = 50


class RaisonReco(BaseModel):
    texte: str
    champ: str


class ItemRecoApi(BaseModel):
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
    faisabilite: dict
    alignement: dict
    notes: dict
    contraintes: dict
    raisons: list[RaisonReco]
    ecarts: list[RaisonReco]


class ReponseReco(BaseModel):
    items: list[ItemRecoApi]
    total: int
    par_categorie: dict[str, int]
    categories: dict[str, dict[str, str]]
    poids: dict[str, float]
    profil_incomplet: list[str]


@routeur.post("/recommandations", response_model=ReponseReco)
def recommandations(req: RequeteReco):
    """Filières recommandées pour un élève (profil stocké) ou un profil fourni.

    Chaque item porte ses critères calculés (faisabilité, alignement, notes, contraintes) et des raisons dont
    chacune renvoie à un champ de l'item (`champ`, chemin pointé : `faisabilite.annees_au_dessus`…)."""
    from tawjih.reco import CATEGORIES, POIDS, ProfilReco, depuis_profil, evaluer

    if req.eleve_id:
        mem = memoire()
        if not mem.eleve_existe(req.eleve_id):
            return _absent(req.eleve_id)
        p = depuis_profil(F.profil(mem.faits(req.eleve_id)))
    else:
        d = req.profil or {}
        p = ProfilReco(**{k: v for k, v in d.items() if k in ProfilReco.__dataclass_fields__})
    items = evaluer(p)
    par_cat: dict[str, int] = {}
    for i in items:
        par_cat[i.categorie] = par_cat.get(i.categorie, 0) + 1
    choisis = [i for i in items if not req.categorie or i.categorie == req.categorie][: max(1, min(req.limite, 800))]
    from tawjih.chat.gabarits import manquantes_fg

    notes_ok = bool(p.section) and not manquantes_fg(p.section, p.notes)
    manque = [x for x, ok in (("section", p.section), ("notes", notes_ok), ("preferences", p.sujets_aimes or p.interets))
              if not ok]
    return ReponseReco(items=[ItemRecoApi(**i.dict()) for i in choisis], total=len(items), par_categorie=par_cat,
                       categories={k: {"titre": t, "description": d} for k, (t, d) in CATEGORIES.items()},
                       poids=POIDS, profil_incomplet=manque)
