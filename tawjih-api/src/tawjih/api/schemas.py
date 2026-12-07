"""Contrat de l'API : ce que le front et l'assistant reçoivent. Les nombres viennent du moteur."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from tawjih.moteur.matieres import canonique

Section = Literal[
    "lettres", "mathematiques", "sciences_experimentales", "economie_gestion",
    "sciences_techniques", "sciences_informatique", "sport",
]
PositionApi = Literal["au-dessus", "certaines-annees", "en-dessous"]
Gouvernorat = Literal[
    "Tunis", "Ariana", "Ben Arous", "Manouba", "Nabeul", "Zaghouan", "Bizerte", "Béja", "Jendouba",
    "Le Kef", "Siliana", "Sousse", "Monastir", "Mahdia", "Sfax", "Kairouan", "Kasserine", "Sidi Bouzid",
    "Gabès", "Médenine", "Tataouine", "Gafsa", "Tozeur", "Kébili",
]
CHAMP_GOUVERNORAT = Field(
    default=None,
    description="Gouvernorat d'origine de l'élève (lycée ou centre d'examen). S'il est donné, le bonus "
                "géographique est décidé filière par filière et remplace bonus_geographique.",
)


class Source(BaseModel):
    document: str
    url: str
    page: int | None = None


class LigneCalcul(BaseModel):
    libelle: str
    detail: str
    valeur: float


class Notes(BaseModel):
    """Notes du bac sur 20, par code de matière (MG, M, SP, SVT, F, Ang, A, PH…)."""

    notes: dict[str, float] = Field(examples=[{"MG": 12.5, "M": 13, "SP": 12, "SVT": 14, "F": 11, "Ang": 13}])

    @field_validator("notes")
    @classmethod
    def verifier(cls, v: dict[str, float]) -> dict[str, float]:
        propres: dict[str, float] = {}
        for code, note in v.items():
            try:
                c = canonique(code)
            except KeyError:
                raise ValueError(f"matière inconnue : {code}") from None
            if not 0 <= note <= 20:
                raise ValueError(f"note hors de 0–20 pour {code} : {note}")
            propres[c] = note
        return propres

    @model_validator(mode="after")
    def matieres_de_la_section(self):
        """Une note d'une matière qui n'existe pas dans la section (SVT en économie-gestion) est refusée : ignorée,
        elle donnerait un score faux sans que l'élève le voie."""
        section = getattr(self, "section", None)
        if section:
            from tawjih.moteur.matieres import NotesInvalides, valider_notes

            try:
                valider_notes(self.notes, section)
            except NotesInvalides as x:
                raise ValueError(str(x)) from None
        return self


class FgRequete(Notes):
    section: Section


class FgReponse(BaseModel):
    section: Section
    fg: float
    lignes: list[LigneCalcul]
    sources: list[Source]


class ScoreRequete(Notes):
    code: str = Field(pattern=r"^\d{5}$", examples=["10101"])
    section: Section
    bonus_geographique: bool = Field(
        default=False,
        description="La filière est dans la wilaya d'origine de l'élève et ouvre droit au bonus de 7 %.",
    )
    gouvernorat: Gouvernorat | None = CHAMP_GOUVERNORAT


class ScoreReponse(BaseModel):
    code: str
    filiere: str
    etablissement: str
    section: Section
    fg: float
    fg_lignes: list[LigneCalcul]
    formule: str
    t: float
    t_lignes: list[LigneCalcul]
    capacite: int
    seuils: dict[int, float | None] = Field(description="Score du dernier orienté par année ; null = pas de score publié.")
    position: PositionApi | None
    ecarts: dict[int, float]
    annees_sans_score: list[int]
    avertissement: str
    sources: list[Source]
    bonus_applique: bool | None = Field(
        default=None, description="Bonus de 7 % appliqué (true), refusé (false) ou indécidable (null).")
    bonus_raison: str | None = None


class Offre(BaseModel):
    type_bac: Section
    formule: str
    formule_a_verifier: bool
    capacite: int
    matiere_exigee: bool
    seuils: dict[int, float | None]


class FiliereResume(BaseModel):
    code: str
    nom: str
    etablissement: str
    tutelle: str
    domaine: str
    types_bac: list[Section]
    gouvernorat: str | None = Field(default=None, description="Gouvernorat de l'établissement ; null : à vérifier.")
    bonus_geo: bool = Field(default=True, description="False : filière exclue du bonus géographique (guide p. 68).")


class FiliereDetail(FiliereResume):
    conditions: str
    restriction: str
    note_etablissement: str
    specialites: str
    offres: list[Offre]
    sources: list[Source]


class PageFilieres(BaseModel):
    total: int
    elements: list[FiliereResume]


class Erreur(BaseModel):
    erreur: str
    message: str
    details: dict | None = None


class FiliereCatalogue(BaseModel):
    """Une filière telle que le front l'affiche : intitulé officiel, libellés lus dans le guide."""

    code: str
    nom: str = Field(description="Intitulé officiel complet, en arabe.")
    intitule: str = Field(description="Intitulé sans la durée.")
    diplome: str | None
    duree: int | None = Field(description="Durée en années, lue dans l'intitulé.")
    etablissement: str
    universite: str
    universite_fr: str | None
    domaine: str
    domaine_fr: str | None
    restriction: str
    page_guide: int
    offres: list[Offre]
    gouvernorat: str | None = None
    bonus_geo: bool = True


class CatalogueReponse(BaseModel):
    annee: int
    total: int
    filieres: list[FiliereCatalogue]
    sources: list[Source]


class ScoresRequete(Notes):
    section: Section
    bonus_geographique: bool = False
    gouvernorat: Gouvernorat | None = CHAMP_GOUVERNORAT
    codes: list[str] | None = Field(
        default=None, description="Filières à calculer ; toutes celles ouvertes à la section si absent."
    )


class ResultatFiliere(BaseModel):
    code: str
    t: float | None
    position: PositionApi | None
    ecarts: dict[int, float]
    moyenne_seuils: float | None
    erreur: str | None = Field(
        default=None, description="non_ouverte_a_la_section, formule_a_verifier ou notes_manquantes."
    )
    manquantes: list[str] = []
    bonus_applique: bool | None = None


class ScoresReponse(BaseModel):
    section: Section
    fg: float
    fg_lignes: list[LigneCalcul]
    resultats: list[ResultatFiliere]
    avertissement: str
    sources: list[Source]


class ComparerRequete(BaseModel):
    code: str = Field(pattern=r"^\d{5}$")
    section: Section
    t: float = Field(ge=0, le=300, description="Score T donné par l'élève (non recalculé).")


class ComparerReponse(BaseModel):
    code: str
    section: Section
    t: float
    seuils: dict[int, float | None]
    position: PositionApi | None
    ecarts: dict[int, float]
    annees_sans_score: list[int]
    avertissement: str
    sources: list[Source]
