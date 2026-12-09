"""Contrat de /api/chat : blocs typés (repris des types `Bloc` du front), sources, état.

Les nombres d'un score ne sont pas dans les blocs : le bloc `score` porte les entrées (code, section, notes) et la
carte du front appelle /api/score à l'affichage ; la seule source des nombres reste le moteur.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

ClarifMode = Literal["type_nombre", "section", "filiere", "notes", "interets", "parcours", "villes"]


class _B(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class Texte(_B):
    type: Literal["texte"] = "texte"
    texte: str


class Programme(_B):
    type: Literal["programme"] = "programme"
    code: str


class Score(_B):
    type: Literal["score"] = "score"
    code: str
    section: str
    notes: dict[str, float]


class Seuils(_B):
    type: Literal["seuils"] = "seuils"
    code: str
    section: str
    t: float
    origine: Literal["eleve", "calcule"] = "eleve"  # T donné par l'élève, ou calculé par le moteur de score


class Choix(_B):
    valeur: str
    label: str
    description: str = ""


class Clarif(_B):
    type: Literal["clarif"] = "clarif"
    id: str
    mode: ClarifMode
    suite: str
    codes: list[str] = Field(default_factory=list)
    nombre: float | None = None
    scoreIndique: float | None = None
    options: list[Choix] = Field(default_factory=list)
    titre: str | None = None
    etape: str | None = None
    resume: list[str] = Field(default_factory=list)
    validerLabel: str | None = None
    passerLabel: str | None = None
    reponse: str | None = None


class Comparaison(_B):
    type: Literal["comparaison"] = "comparaison"
    codes: list[str]


class Raison(_B):
    texte: str
    champ: str = Field(description="Champ calculé qui justifie la raison (vérifiable).")


class ItemReco(_B):
    code: str
    categorie: str
    raisons: list[Raison] = Field(default_factory=list)
    ecarts: list[str] = Field(default_factory=list)


class Recommandations(_B):
    type: Literal["recommandations"] = "recommandations"
    codes: list[str]
    items: list[ItemReco] = Field(default_factory=list)


class Soutien(_B):
    type: Literal["soutien"] = "soutien"


class Action(_B):
    type: Literal["action"] = "action"
    label: str
    route: str


class Citation(_B):
    type: Literal["citation"] = "citation"
    document: str
    page: int | None = None
    extrait: str


class Confirmation(_B):
    """Un fait contradictoire attend l'accord de l'élève avant de remplacer l'ancien."""

    type: Literal["confirmation"] = "confirmation"
    id: str
    fait_id: int
    cle: str
    ancienne: str
    nouvelle: str
    reponse: str | None = None


Bloc = Annotated[
    Texte | Programme | Score | Seuils | Clarif | Comparaison | Recommandations | Soutien | Action | Citation | Confirmation,
    Field(discriminator="type"),
]


class RefSource(_B):
    docId: str
    page: int | None = None
    extrait: str | None = None


class Debug(_B):
    intention: str
    source: str | None = None
    regles: list[str] = Field(default_factory=list)


class Reponse(_B):
    etapes: list[str] = Field(default_factory=list)
    blocs: list[Bloc] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    sources: list[RefSource] = Field(default_factory=list)
    debug: Debug | None = None
