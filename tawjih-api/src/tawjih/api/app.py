"""API HTTP de Tawjih : catalogue officiel et moteur de calcul.

Lancer : uv run uvicorn tawjih.api.app:app --reload --port 8000
Documentation interactive : http://localhost:8000/docs
"""

from __future__ import annotations

import os
import unicodedata

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse

from tawjih.moteur import (
    NotesManquantes,
    calculer_fg,
    calculer_t,
    catalogue,
    comparer,
    dossier_donnees,
    regles,
)
from tawjih.moteur.donnees import Filiere
from tawjih.moteur import libelles
from tawjih.moteur.matieres import LIBELLES, SECTIONS

from tawjih import nlu
from tawjih import llm
from tawjih.nlu import cascade

from .schemas import (
    CatalogueReponse,
    ComparerReponse,
    ComparerRequete,
    FiliereCatalogue,
    ResultatFiliere,
    ScoresReponse,
    ScoresRequete,
    Erreur,
    FgReponse,
    FgRequete,
    FiliereDetail,
    FiliereResume,
    LigneCalcul,
    Offre,
    PageFilieres,
    ScoreReponse,
    ScoreRequete,
    Section,
    Source,
)

GUIDE = Source(document="Guide d'orientation universitaire 2026", url="https://www.orientation.tn/orient/pdf/guide2026.pdf")
CAPACITE = "Guide de capacité, session principale 2026"
URL_CAPACITE = "https://www.orientation.tn/orient/pdf/guide_2026_tp.pdf"
HISTORIQUE = Source(
    document="Scores du dernier orienté 2023–2025, par type de bac",
    url="https://www.orientation.tn/orient/pdf/sd_par_typbac_23_24_25.pdf",
)
AVERTISSEMENT = (
    "Le score du dernier orienté change chaque année selon les places et les candidats : "
    "c'est un repère, pas une garantie."
)

app = FastAPI(
    title="Tawjih API",
    version="0.1.0",
    description="Catalogue officiel des filières 2026 et calcul déterministe du score d'orientation.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("TAWJIH_ORIGINES", "http://localhost:5173").split(","),
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)


def _regles():
    return regles(dossier_donnees() / "clean/regles_2026.json")


def erreur(statut: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=statut, content=Erreur(erreur=code, message=message, details=details).model_dump())


def _sans_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))


def _resume(f: Filiere) -> FiliereResume:
    return FiliereResume(
        code=f.code, nom=f.nom, etablissement=f.etablissement, tutelle=f.tutelle,
        domaine=f.domaine, types_bac=list(f.offres), gouvernorat=f.gouvernorat or None, bonus_geo=f.bonus_geo,
    )


def _bonus(code: str, gouvernorat: str | None, coche: bool) -> tuple[bool | None, str | None]:
    """Bonus géographique : décidé par Tawjih si l'élève donne son gouvernorat, sinon sa case cochée."""
    if gouvernorat is None:
        if coche and not catalogue().filiere(code).bonus_geo:  # la case ne passe pas outre la liste d'exclusion
            return False, "filière de la liste officielle sans bonus géographique (guide p. 68)"
        return coche, None
    return catalogue().bonus(code, gouvernorat)


def _lignes(resultat) -> list[LigneCalcul]:
    return [LigneCalcul(libelle=l.libelle, detail=l.detail, valeur=round(l.valeur, 4)) for l in resultat.lignes]


@app.get("/", include_in_schema=False)
def accueil() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/api/sante")
def sante() -> dict:
    cat = catalogue()
    from tawjih.chat.memoire import memoire

    from tawjih import stt

    return {"statut": "ok", "filieres": len(cat.filieres), "annee_regles": _regles().annee,
            "memoire": type(memoire()).__name__, "llm_dans_api": llm.dans_api(),
            "llm_disponible": llm.disponible(), "stt_disponible": stt.disponible()}


@app.get("/api/regles")
def lire_regles() -> dict:
    """Formules FG par section et libellés des matières, tels que publiés dans le guide."""
    r = _regles()
    return {
        "annee": r.annee,
        "sections": SECTIONS,
        "matieres": LIBELLES,
        "coefficients_fg": r.coefficients_fg,
        "sources": [GUIDE.model_copy(update={"page": 16})],
    }


@app.get("/api/filieres", response_model=PageFilieres)
def lister_filieres(
    type_bac: Section | None = None,
    q: str | None = Query(None, description="Recherche dans le nom, l'établissement, l'université ou le code."),
    domaine: str | None = None,
    tutelle: str | None = None,
    limite: int = Query(50, ge=1, le=500),
    decalage: int = Query(0, ge=0),
) -> PageFilieres:
    filieres = list(catalogue().filieres.values())
    if type_bac:
        filieres = [f for f in filieres if type_bac in f.offres]
    if domaine:
        filieres = [f for f in filieres if f.domaine == domaine]
    if tutelle:
        filieres = [f for f in filieres if f.tutelle == tutelle]
    if q:
        cible = _sans_accents(q)
        filieres = [
            f for f in filieres
            if cible in _sans_accents(" ".join((f.code, f.nom, f.etablissement, f.tutelle, f.specialites)))
        ]
    filieres.sort(key=lambda f: f.code)
    return PageFilieres(total=len(filieres), elements=[_resume(f) for f in filieres[decalage : decalage + limite]])


@app.get("/api/filieres/{code}", response_model=FiliereDetail, responses={404: {"model": Erreur}})
def detail_filiere(code: str):
    f = catalogue().filieres.get(code)
    if f is None:
        return erreur(404, "filiere_inconnue", f"Aucune filière avec le code {code} dans le guide 2026.")
    return FiliereDetail(
        **_resume(f).model_dump(),
        conditions=f.conditions, restriction=f.restriction,
        note_etablissement=f.note_etablissement, specialites=f.specialites,
        offres=_offres(f),
        sources=[Source(document=CAPACITE, url=URL_CAPACITE, page=f.page_guide), HISTORIQUE],
    )


def _offres(f: Filiere) -> list[Offre]:
    return [
        Offre(
            type_bac=o.type_bac, formule=o.formule_texte, formule_a_verifier=o.formule is None,
            capacite=o.capacite, matiere_exigee=o.matiere_exigee, seuils=o.seuils,
        )
        for o in f.offres.values()
    ]


@app.get("/api/catalogue", response_model=CatalogueReponse)
def lire_catalogue() -> CatalogueReponse:
    """Tout le catalogue 2026 en une fois (≈ 720 filières) : intitulés, offres par bac, scores passés."""
    filieres = sorted(catalogue().filieres.values(), key=lambda f: f.code)
    return CatalogueReponse(
        annee=_regles().annee,
        total=len(filieres),
        filieres=[
            FiliereCatalogue(
                code=f.code, nom=libelles.propre(f.nom), intitule=libelles.intitule(f.nom),
                diplome=libelles.diplome(f.nom), duree=libelles.duree(f.nom),
                etablissement=libelles.propre(f.etablissement), universite=f.tutelle,
                universite_fr=libelles.UNIVERSITES_FR.get(f.tutelle), domaine=f.domaine,
                domaine_fr=libelles.DOMAINES_FR.get(f.domaine), restriction=f.restriction,
                page_guide=f.page_guide, offres=_offres(f), gouvernorat=f.gouvernorat or None,
                bonus_geo=f.bonus_geo,
            )
            for f in filieres
        ],
        sources=[Source(document=CAPACITE, url=URL_CAPACITE), HISTORIQUE],
    )


@app.post("/api/scores", response_model=ScoresReponse, responses={422: {"model": Erreur}})
def scores(req: ScoresRequete):
    """Score T et position pour plusieurs filières d'un coup (recommandations, comparaisons).

    Le FG est calculé une fois ; chaque filière garde sa propre erreur au lieu de tout bloquer."""
    try:
        r_fg = calculer_fg(req.section, req.notes, _regles())
    except NotesManquantes as e:
        return _manquantes(e)
    cat = catalogue().filieres
    codes = req.codes if req.codes is not None else [c for c, f in sorted(cat.items()) if req.section in f.offres]
    resultats: list[ResultatFiliere] = []
    for code in codes:
        f = cat.get(code)
        o = f.offres.get(req.section) if f else None
        vide = dict(t=None, position=None, ecarts={}, moyenne_seuils=None)
        if f is None:
            resultats.append(ResultatFiliere(code=code, erreur="filiere_inconnue", **vide))
            continue
        connus = [s for s in o.seuils.values() if s is not None] if o else []
        vide["moyenne_seuils"] = round(sum(connus) / len(connus), 4) if connus else None
        if o is None:
            resultats.append(ResultatFiliere(code=code, erreur="non_ouverte_a_la_section", **vide))
        elif o.formule is None:
            resultats.append(ResultatFiliere(code=code, erreur="formule_a_verifier", **vide))
        else:
            bonus, _ = _bonus(code, req.gouvernorat, req.bonus_geographique)
            try:
                r_t = calculer_t(o.formule, r_fg.valeur, req.notes, bonus_geographique=bool(bonus))
            except NotesManquantes as e:
                resultats.append(ResultatFiliere(code=code, erreur="notes_manquantes", manquantes=e.manquantes, **vide))
                continue
            c = comparer(r_t.valeur, o.seuils)
            resultats.append(ResultatFiliere(
                code=code, t=round(r_t.valeur, 4), position=c.position,
                ecarts={a: round(e, 4) for a, e in c.ecarts.items()},
                moyenne_seuils=vide["moyenne_seuils"], bonus_applique=bonus,
            ))
    return ScoresReponse(
        section=req.section, fg=round(r_fg.valeur, 4), fg_lignes=_lignes(r_fg), resultats=resultats,
        avertissement=AVERTISSEMENT,
        sources=[GUIDE.model_copy(update={"page": 16}), Source(document=CAPACITE, url=URL_CAPACITE), HISTORIQUE],
    )


@app.post("/api/fg", response_model=FgReponse, responses={422: {"model": Erreur}})
def fg(req: FgRequete):
    try:
        r = calculer_fg(req.section, req.notes, _regles())
    except NotesManquantes as e:
        return _manquantes(e)
    return FgReponse(
        section=req.section, fg=round(r.valeur, 4), lignes=_lignes(r),
        sources=[GUIDE.model_copy(update={"page": 16})],
    )


@app.post("/api/score", response_model=ScoreReponse, responses={404: {"model": Erreur}, 409: {"model": Erreur}, 422: {"model": Erreur}})
def score(req: ScoreRequete):
    """Score T d'un élève pour une filière, et sa position face aux trois dernières années."""
    f = catalogue().filieres.get(req.code)
    if f is None:
        return erreur(404, "filiere_inconnue", f"Aucune filière avec le code {req.code} dans le guide 2026.")
    o = f.offres.get(req.section)
    if o is None:
        return erreur(
            409, "non_ouverte_a_la_section",
            f"La filière {req.code} n'est pas ouverte au bac {SECTIONS[req.section]} en 2026.",
            {"types_bac_acceptes": list(f.offres)},
        )
    if o.formule is None:
        return erreur(
            409, "formule_a_verifier",
            "La formule de cette filière est illisible dans le document officiel ; on ne calcule pas de score approximatif.",
            {"formule_brute": o.formule_texte},
        )
    bonus, raison = _bonus(f.code, req.gouvernorat, req.bonus_geographique)
    try:
        r_fg = calculer_fg(req.section, req.notes, _regles())
        r_t = calculer_t(o.formule, r_fg.valeur, req.notes, bonus_geographique=bool(bonus))
    except NotesManquantes as e:
        return _manquantes(e)
    c = comparer(r_t.valeur, o.seuils)
    return ScoreReponse(
        code=f.code, filiere=f.nom, etablissement=f.etablissement, section=req.section,
        fg=round(r_fg.valeur, 4), fg_lignes=_lignes(r_fg),
        formule=o.formule_texte, t=round(r_t.valeur, 4), t_lignes=_lignes(r_t),
        capacite=o.capacite, seuils=o.seuils, position=c.position,
        ecarts={a: round(e, 4) for a, e in c.ecarts.items()},
        annees_sans_score=list(c.annees_sans_score), avertissement=AVERTISSEMENT,
        bonus_applique=bonus, bonus_raison=raison,
        sources=[
            GUIDE.model_copy(update={"page": 16}),
            Source(document=CAPACITE, url=URL_CAPACITE, page=f.page_guide),
            HISTORIQUE,
        ],
    )


@app.post("/api/comparer", response_model=ComparerReponse, responses={404: {"model": Erreur}, 409: {"model": Erreur}})
def comparer_score(req: ComparerRequete):
    """Place un score T donné par l'élève face aux derniers orientés, sans le recalculer."""
    f = catalogue().filieres.get(req.code)
    if f is None:
        return erreur(404, "filiere_inconnue", f"Aucune filière avec le code {req.code} dans le guide 2026.")
    o = f.offres.get(req.section)
    if o is None:
        return erreur(
            409, "non_ouverte_a_la_section",
            f"La filière {req.code} n'est pas ouverte au bac {SECTIONS[req.section]} en 2026.",
            {"types_bac_acceptes": list(f.offres)},
        )
    c = comparer(req.t, o.seuils)
    return ComparerReponse(
        code=f.code, section=req.section, t=req.t, seuils=o.seuils, position=c.position,
        ecarts={a: round(e, 4) for a, e in c.ecarts.items()}, annees_sans_score=list(c.annees_sans_score),
        avertissement=AVERTISSEMENT, sources=[HISTORIQUE],
    )


def _manquantes(e: NotesManquantes) -> JSONResponse:
    return erreur(
        422, "notes_manquantes", str(e),
        {"manquantes": [{"code": m, "libelle": LIBELLES[m]} for m in e.manquantes]},
    )


class RequeteComprendre(nlu.modele.BaseModel):
    message: str = nlu.modele.Field(min_length=1, max_length=4000)
    historique: list[nlu.Tour] = nlu.modele.Field(default_factory=list, max_length=20)
    profil: nlu.ProfilConnu = nlu.modele.Field(default_factory=nlu.ProfilConnu)


class SujetCompris(nlu.modele.BaseModel):
    cle: str
    libelle: str
    hors_guide: bool
    codes: list[str] = nlu.modele.Field(description="Filières du guide pour ce sujet (le premier : filtrées par la ville).")


class ReponseComprendre(nlu.Comprehension):
    details: list[SujetCompris] = nlu.modele.Field(default_factory=list, description="Un par sujet, dans l'ordre.")


@app.post("/api/comprendre", response_model=ReponseComprendre)
def comprendre_message(req: RequeteComprendre) -> ReponseComprendre:
    """Intention, informations extraites et première question à poser : la NLU v5 contextuelle, la même que
    `/api/chat` (une seule compréhension servie). Outil de diagnostic : le front passe par `/api/chat`.

    `source` dit quel étage a conclu et `confiance` sa confiance ; le LLM n'est appelé que si
    TAWJIH_LLM_DANS_API=1, et ne reçoit aucun nombre de l'élève.

    Le profil sert seulement à décider la question : section, notes et intérêts déjà confirmés.
    `details` donne au client le libellé et les filières de chaque sujet, pour qu'un seul appel suffise."""
    from tawjih.nlu import v5

    c = v5.comprendre(req.message, req.historique, req.profil, avec_llm=llm.dans_api())
    tous = nlu.sujets()
    refuses = {p.sujet for p in c.preferences if p.polarite == "negative"}
    vise = next((cle for cle in c.sujets if cle not in refuses), None)  # même choix que `candidates`
    details = [
        SujetCompris(
            cle=cle, libelle=tous[cle].libelle, hors_guide=tous[cle].hors_guide,
            codes=list(nlu.filieres_du_sujet(cle, c.ville) if cle == vise else nlu.filieres_par_sujet(cle)),
        )
        for cle in c.sujets
    ]
    return ReponseComprendre(**c.model_dump(), details=details)


from .routes_chat import routeur as _routeur_chat  # noqa: E402
from .routes_audio import routeur as _routeur_audio  # noqa: E402

app.include_router(_routeur_chat)
app.include_router(_routeur_audio)
