"""Un tour de conversation, de bout en bout : `/api/chat`, le seul point d'entrée conversationnel.

    tour(message | clarification | confirmation, eleve_id?, conversation_id?) → ReponseChat

1. Élève et conversation (créés au besoin, isolés : une conversation d'un autre élève n'est jamais reprise) ;
   profil = vue dérivée des faits ; derniers tours en contexte.
2. Une réponse à une carte (clarification, confirmation) complète le profil et reprend la demande en attente :
   la demande composée d'origine est relancée dans le graphe d'agent, avec le choix de l'élève.
3. Sinon : compréhension NLU v5 contextuelle (références, demandes multiples, préférences ; LLM seulement si
   TAWJIH_LLM_DANS_API=1), mise à jour des faits (notes validées contre la section ; un fait qui contredit un fait
   confirmé attend une confirmation), puis le graphe d'agent LangGraph :
   - une seule demande → voie simple, gabarits déterministes, sans planificateur ;
   - demande composée ou question sur le guide → outils typés (score, seuils, comparaison, recommandation,
     recherche documentaire avec citations), réponse rédigée à partir des seuls faits calculés, validée.
4. Le tour de l'élève et celui de l'assistant sont enregistrés (un tour de détresse ne garde pas son texte).

Une seule source de vérité : les faits (profil) et les tours stockés. L'état du dialogue (sujets, filières, ville en
cours) est recalculé à chaque tour par la NLU v5 à partir d'eux ; `attente` ne garde que la carte posée et la
demande à reprendre.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from tawjih import llm
from tawjih.nlu import Comprehension, Tour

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
        from tawjih.moteur.matieres import NotesInvalides, valider_notes

        section = F.profil(mem.faits(eleve)).section
        try:
            propres = valider_notes(v, section)
        except NotesInvalides as x:
            return Reponse(blocs=[
                Texte(texte="Je n’ai rien enregistré : " + " ; ".join(e["message"] for e in x.erreurs)
                            + ". Corrige et renvoie tes notes :"),
                Clarif(id=attente["id"] + "b", mode="notes", suite=suite, codes=codes)])
        for m, n in propres.items():
            F.choisir(mem, eleve, f"note:{m}", n)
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
    if attente.get("message"):  # carte posée par le graphe : on reprend toute la demande d'origine
        from tawjih.agent import executer_agent

        imposes = {"codes": [str(v)]} if mode == "filiere" else {}
        e = executer_agent(attente["message"], profil, attente.get("historique") or [], eleve_id=eleve, imposes=imposes)
        return e["reponse"]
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


def _accuse_profil(c: Comprehension, r: Reponse) -> Reponse:
    from tawjih.moteur.matieres import SECTIONS

    morceaux = []
    if c.section:
        morceaux.append(f"section {SECTIONS.get(c.section, c.section)}")
    if c.notes:
        morceaux.append("notes " + ", ".join(f"{m} {n:g}" for m, n in c.notes.items()))
    if c.interets:
        morceaux.append("intérêts " + ", ".join(c.interets))
    for p in c.preferences:
        morceaux.append(("tu aimes " if p.polarite == "positive" else "tu ne veux pas ") + p.sujet)
    if c.ville:
        morceaux.append(f"ville {c.ville}")
    return r.model_copy(update={
        "blocs": [Texte(texte="C’est noté : " + " ; ".join(morceaux) + ". Tu peux le corriger à tout moment dans ton "
                              "profil. Qu’est-ce que tu veux savoir ? Ton score pour une filière, tes chances, ou des "
                              "idées de filières ?")],
        "suggestions": ["A7sebli score fil pharma", "Chnowa tnasa7ni ?", "Medecine fi Sfax najem ?"]})


def _notes_de_section(c: Comprehension, profil: F.Profil) -> tuple[Comprehension, list[dict]]:
    """Les notes comprises qui ne vont pas avec la section (matière d'une autre section, note hors 0–20) ne sont
    ni enregistrées ni utilisées ; elles sont rendues pour le dire à l'élève."""
    from tawjih.moteur.matieres import NotesInvalides, valider_notes

    section = c.section or profil.section
    gardees, refusees = {}, []
    for m, n in (c.notes or {}).items():
        try:
            gardees.update(valider_notes({m: n}, section))
        except NotesInvalides as x:
            refusees += x.erreurs
    return (c.model_copy(update={"notes": gardees}) if refusees else c), refusees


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
    attente_message: dict = {}

    if req.confirmation is not None:
        f = F.confirmer(mem, eleve, req.confirmation.fait_id, req.confirmation.accepte)
        txt = ("C’est noté, j’ai mis à jour ton profil." if f and req.confirmation.accepte else
               "D’accord, je garde ce que j’avais." if f else "Cette information n’attend plus de confirmation.")
        r = Reponse(blocs=[Texte(texte=txt)])
        mem.ajouter_tour(conv.id, "eleve", "oui" if req.confirmation.accepte else "non", None)
    elif req.clarification is not None and attente and attente.get("id") == req.clarification.bloc_id:
        mem.ajouter_tour(conv.id, "eleve", req.clarification.label or str(req.clarification.valeur), None)
        r = _reprendre_clarif(mem, eleve, attente, req.clarification)
        if attente.get("message"):  # une nouvelle carte de la même demande la reprendra encore
            attente_message = {"message": attente["message"], "historique": attente.get("historique") or []}
    elif req.message and req.message.strip():
        from tawjih.agent import executer_agent
        from tawjih.nlu import v5

        message = req.message.strip()
        c = (comprendre or (lambda m, h, p: v5.comprendre(m, h, p, avec_llm=llm.dans_api())))(
            message, historique, profil.connu())
        c, refusees = _notes_de_section(c, profil)
        tour_id = mem.ajouter_tour(conv.id, "eleve", message, c.intention)
        demandes = F.enregistrer(mem, eleve, c, tour_id)
        profil = F.profil(mem.faits(eleve))
        rep = _repond_a_l_attente(c, attente) if attente else None
        repris = rep is not None and c.intention not in ("detresse", "hors_sujet")
        if repris:  # réponse tapée à une carte (« sc exp ») : même suite que par la carte
            r = _reprendre_clarif(mem, eleve, attente, rep)
            if attente.get("message"):
                attente_message = {"message": attente["message"], "historique": attente.get("historique") or []}
        else:
            e = executer_agent(message, profil, historique, contexte, eleve_id=eleve, c=c)
            r = e["reponse"]
            if r.debug and e.get("mode") == "simple":
                r.debug.regles = [*r.debug.regles, *e.get("trace", [])]
            if e.get("mode") == "planifie":
                attente_message = {"message": message, "historique": [t.model_dump() for t in historique]}
        if not repris and c.intention == "inconnue" and (c.section or c.notes or c.interets or c.preferences or c.ville):
            r = _accuse_profil(c, r)  # « ena sc exp » : rien à calculer, mais le profil a changé ; on le dit
        if refusees and not any(isinstance(b, Texte) and "ne correspond" in b.texte for b in r.blocs):
            r.blocs.insert(1 if r.blocs else 0, Texte(texte="Je n’ai pas enregistré ces notes, qui ne correspondent pas "
                                                            "à ta section : " + ", ".join(x["matiere"] for x in refusees) + "."))
        if c.intention not in ("detresse",):
            et = c.etat
            contexte = {"sujets": (et.sujets_vises if et else None) or c.sujets or contexte.get("sujets", []),
                        "codes": (et.codes if et else None) or c.codes or contexte.get("codes", []),
                        "ville": (et.ville if et else None) or c.ville or contexte.get("ville"), "intention": c.intention}
    else:
        r = Reponse(blocs=[Texte(texte="Ekteb message, w ana n3awnek.")])
    r.blocs.extend(demandes)
    nouvelle = next((b for b in r.blocs if isinstance(b, Clarif)), None)
    clarif = {**nouvelle.model_dump(), **attente_message} if nouvelle else None
    mem.fixer_attente(conv.id, {"clarif": clarif, "contexte": contexte})
    intention = r.debug.intention if r.debug else None
    mem.ajouter_tour(conv.id, "assistant", texte_assistant(r) or "·", None if intention == "detresse" else intention)
    profil = F.profil(mem.faits(eleve))
    return ReponseChat(**r.model_dump(), eleve_id=eleve, conversation_id=conv.id, profil=vue_profil(profil),
                       contexte=contexte)
