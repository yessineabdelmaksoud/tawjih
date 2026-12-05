"""Un tour de conversation, de bout en bout, côté serveur (P2) : lire → mettre à jour l'état → répondre.

    tour(message | clarification | confirmation, eleve_id?, conversation_id?) → ReponseChat

1. Élève et conversation (créés au besoin) ; profil = vue dérivée des faits ; derniers tours en contexte.
2. Une réponse à une carte (clarification, confirmation) reprend l'intention en attente, sans NLU.
3. Sinon : compréhension (cascade ; LLM seulement si TAWJIH_LLM_DANS_API=1), mise à jour des faits (un fait qui
   contredit un fait confirmé attend une confirmation), puis gabarits déterministes.
4. Le tour de l'élève et celui de l'assistant sont enregistrés (un tour de détresse ne garde pas son texte).

Le graphe d'agent de P6 (agent.py) reprend ces mêmes étapes comme nœuds ; ce module reste la voie déterministe.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from tawjih import llm
from tawjih.nlu import Comprehension, Tour, cascade

from . import faits as F
from .blocs import Clarif, Confirmation, Debug, Reponse, Texte
from .gabarits import DEMANDE_FILIERE, Params, construire, hors_guide, sujets_vises
from .memoire import Memoire, memoire


class RepClarif(BaseModel):
    bloc_id: str
    valeur: Any
    label: str | None = None


class RepConfirmation(BaseModel):
    fait_id: int
    accepte: bool


class RequeteChat(BaseModel):
    message: str | None = Field(default=None, max_length=4000)
    eleve_id: str | None = None
    conversation_id: str | None = None
    clarification: RepClarif | None = None
    confirmation: RepConfirmation | None = None


class EtatProfil(BaseModel):
    section: str | None
    notes: dict[str, float]
    interets: list[str]
    sujets_aimes: list[str]
    sujets_refuses: list[str]
    universites: list[str] = Field(default_factory=list)
    gouvernorat: str | None = None
    mobilite: str = "peut_bouger"
    statuts: dict[str, str]


class FaitVue(BaseModel):
    id: int
    cle: str
    valeur: Any
    libelle: str
    statut: Literal["confirme", "deduit", "a_confirmer"]
    source: str
    cree_le: str
    remplace_par: int | None
    rejete: bool


class ReponseChat(Reponse):
    eleve_id: str
    conversation_id: str
    profil: EtatProfil
    contexte: dict = Field(default_factory=dict, description="Contexte du dialogue : sujets, codes et ville en cours.")


def vue_profil(p: F.Profil) -> EtatProfil:
    return EtatProfil(section=p.section, notes=p.notes, interets=p.interets, sujets_aimes=p.sujets_aimes,
                      sujets_refuses=p.sujets_refuses, universites=p.universites, gouvernorat=p.gouvernorat,
                      mobilite=p.mobilite, statuts=p.statuts)


def vue_faits(mem: Memoire, eleve: str) -> list[FaitVue]:
    return [FaitVue(id=f.id, cle=f.cle, valeur=f.valeur, libelle=F.libelle(f.cle, f.valeur), statut=f.statut,
                    source=f.source, cree_le=f.cree_le.isoformat(), remplace_par=f.remplace_par, rejete=f.rejete)
            for f in mem.faits(eleve)]


def texte_assistant(r: Reponse) -> str:
    return " ".join(b.texte for b in r.blocs if isinstance(b, Texte))[:1000]


def repondre(c: Comprehension, profil: F.Profil, contexte: dict) -> Reponse:
    """Réponse à partir de ce qui a été compris (synchrone ; sert aussi à l'évaluation)."""
    refuses = {p.sujet for p in c.preferences if p.polarite == "negative"} | set(profil.sujets_refuses)
    tous = sujets_vises(c.sujets, refuses, c.ville)
    sujets = [s for s in tous if not s.hors_guide and s.codes]
    if c.hors_guide and c.intention in DEMANDE_FILIERE and len(sujets) < (2 if c.intention == "comparaison" else 1):
        r = hors_guide(tous[0] if tous else None)
    else:
        if c.codes:
            from .gabarits import SujetVise
            sujets = [SujetVise("codes", "", list(c.codes))] if len(c.codes) == 1 or c.intention != "comparaison" else [
                SujetVise(k, "", [k]) for k in c.codes]
        codes = sujets[0].codes if len(sujets) == 1 else [s.codes[0] for s in sujets]
        p = Params(codes=codes, sujets=sujets)
        if c.nombre is not None:
            if c.sens_nombre == "score":
                p.score_indique = c.nombre
            elif c.sens_nombre in (None, "inconnu"):
                p.nombre = c.nombre
        r = construire(c.intention, p, profil)
        if c.sens_nombre == "fg" and c.nombre is not None and c.intention in ("calcul_score", "question_admission"):
            r.blocs.insert(0, Texte(texte=f"Merci pour ton FG ({c.nombre}). Le score T ajoute à ce FG certaines de tes "
                                          "notes, selon la filière : je recalcule tout à partir de tes notes, pour que ce "
                                          "soit exact."))
    if c.alerte_detresse and c.intention != "detresse" and not any(b.type == "soutien" for b in r.blocs):
        from .blocs import Soutien
        r.blocs.append(Soutien())
    posee = next((b.mode for b in r.blocs if isinstance(b, Clarif)), None)
    regles = [f"étage {c.source}" + (f" (confiance {c.confiance})" if c.confiance is not None else "")]
    if posee != c.question:
        regles.append(f"écart avec la politique : gabarit {posee or 'rien'}, politique {c.question or 'rien'}")
    r.debug = Debug(intention=c.intention, source=c.source, regles=regles)
    return r


def _reprendre_clarif(mem: Memoire, eleve: str, attente: dict, rep: RepClarif) -> Reponse:
    """Réponse à une carte de clarification : on complète le profil et on reprend l'intention en attente."""
    mode, suite, codes = attente["mode"], attente["suite"], attente.get("codes") or []
    v = rep.valeur
    p = Params(codes=codes, score_indique=attente.get("scoreIndique"))
    if mode == "type_nombre":
        nombre = attente.get("nombre")
        if v == "score" and nombre is not None:
            p.score_indique = nombre
        elif v != "fg":
            return Reponse(blocs=[
                Texte(texte="Pas de souci. Le FG (formule globale) est calculé à partir de toutes tes moyennes du bac ; "
                            "il est écrit sur ton relevé. Le score T, lui, ajoute à ton FG les notes des matières "
                            "importantes pour une filière : il change donc d’une filière à l’autre. Si tu as le relevé "
                            "sous la main, vérifie et réponds :"),
                Clarif(id=attente["id"] + "b", mode="type_nombre", suite=suite, codes=codes, nombre=nombre)])
    elif mode == "notes" and isinstance(v, dict):
        for m, n in v.items():
            F.choisir(mem, eleve, f"note:{m}", float(n))
    elif mode == "section":
        F.choisir(mem, eleve, "section", v)
    elif mode == "interets":
        if isinstance(v, list) and v:
            for i in v:
                F.choisir(mem, eleve, f"interet:{i}", True)
        else:
            from .blocs import Action
            return Reponse(blocs=[Texte(texte="C’est très bien de ne pas encore savoir. Une bonne façon de commencer : "
                                              "parcourir les filières, lire ce qu’on y apprend, et garder celles qui te "
                                              "rendent curieux."), Action(label="Ouvrir l’explorateur", route="explorer")],
                           suggestions=["Chnowa pharmacie ?", "Chnowa design ?", "Informatique fi Sousse kifech ?"])
    elif mode == "filiere":
        p.codes = [str(v)]
    profil = F.profil(mem.faits(eleve))
    return construire(suite, p, profil)


def _repond_a_l_attente(c: Comprehension, attente: dict) -> RepClarif | None:
    """Un message tapé qui répond à la question posée (ex. « sc exp » après « quelle section ? »)."""
    mode = attente.get("mode")
    if mode == "section" and c.section:
        return RepClarif(bloc_id=attente["id"], valeur=c.section)
    if mode == "notes" and c.notes:
        return RepClarif(bloc_id=attente["id"], valeur=c.notes)
    if mode == "interets" and c.interets:
        return RepClarif(bloc_id=attente["id"], valeur=c.interets)
    if mode == "filiere":
        choix = [k for k in c.codes if k in (attente.get("codes") or [])] or (
            c.candidates[:1] if len(c.candidates) == 1 else [])
        if choix:
            return RepClarif(bloc_id=attente["id"], valeur=choix[0])
    if mode == "type_nombre" and c.sens_nombre in ("score", "fg"):
        return RepClarif(bloc_id=attente["id"], valeur=c.sens_nombre)
    return None


def tour(req: RequeteChat, mem: Memoire | None = None, comprendre=None) -> ReponseChat:
    mem = mem or memoire()
    eleve = req.eleve_id if req.eleve_id and mem.eleve_existe(req.eleve_id) else mem.creer_eleve()
    conv = mem.conversation(req.conversation_id) if req.conversation_id else None
    if conv is None or conv.eleve_id != eleve:
        conv = mem.creer_conversation(eleve)
    etat = conv.attente or {}
    attente, contexte = etat.get("clarif"), etat.get("contexte") or {}
    profil = F.profil(mem.faits(eleve))
    historique = [Tour(role=t.role, texte=t.texte) for t in mem.tours(conv.id)]
    demandes: list[Confirmation] = []

    if req.confirmation is not None:
        f = F.confirmer(mem, eleve, req.confirmation.fait_id, req.confirmation.accepte)
        txt = ("C’est noté, j’ai mis à jour ton profil." if f and req.confirmation.accepte else
               "D’accord, je garde ce que j’avais." if f else "Cette information n’attend plus de confirmation.")
        r = Reponse(blocs=[Texte(texte=txt)])
        mem.ajouter_tour(conv.id, "eleve", "oui" if req.confirmation.accepte else "non", None)
    elif req.clarification is not None and attente and attente.get("id") == req.clarification.bloc_id:
        mem.ajouter_tour(conv.id, "eleve", req.clarification.label or str(req.clarification.valeur), None)
        r = _reprendre_clarif(mem, eleve, attente, req.clarification)
    elif req.message and req.message.strip():
        message = req.message.strip()
        c = (comprendre or (lambda m, h, p: cascade.comprendre(m, h, p, avec_llm=llm.dans_api())))(
            message, historique, profil.connu())
        tour_id = mem.ajouter_tour(conv.id, "eleve", message, c.intention)
        demandes = F.enregistrer(mem, eleve, c, tour_id)
        profil = F.profil(mem.faits(eleve))
        rep = _repond_a_l_attente(c, attente) if attente else None
        if rep is not None and c.intention not in ("detresse", "hors_sujet"):
            r = _reprendre_clarif(mem, eleve, attente, rep)
        else:
            r = repondre(c, profil, contexte)
        if c.intention not in ("detresse",):
            contexte = {"sujets": c.sujets or contexte.get("sujets", []), "codes": c.codes or contexte.get("codes", []),
                        "ville": c.ville or contexte.get("ville"), "intention": c.intention}
    else:
        r = Reponse(blocs=[Texte(texte="Ekteb message, w ana n3awnek.")])
    r.blocs.extend(demandes)
    nouvelle = next((b for b in r.blocs if isinstance(b, Clarif)), None)
    mem.fixer_attente(conv.id, {"clarif": nouvelle.model_dump() if nouvelle else None, "contexte": contexte})
    intention = r.debug.intention if r.debug else None
    mem.ajouter_tour(conv.id, "assistant", texte_assistant(r) or "·", None if intention == "detresse" else intention)
    profil = F.profil(mem.faits(eleve))
    return ReponseChat(**r.model_dump(), eleve_id=eleve, conversation_id=conv.id, profil=vue_profil(profil),
                       contexte=contexte)
