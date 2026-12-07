"""Ce que le NLU rend : intention, informations extraites du message, première question à poser."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Intention = Literal[
    "salutation", "calcul_score", "question_admission", "info_filiere", "comparaison", "recommandations",
    "decouverte", "explorer", "detresse", "hors_sujet", "inconnue",
]
Section = Literal[
    "lettres", "mathematiques", "sciences_experimentales", "economie_gestion",
    "sciences_techniques", "sciences_informatique", "sport",
]
Question = Literal["type_nombre", "section", "filiere", "notes", "interets"]
SensNombre = Literal["fg", "score", "note", "moyenne", "inconnu"]
Interet = Literal["tech", "science", "sante", "business", "creativite", "aider", "langues", "sport"]


class ProfilConnu(BaseModel):
    """Ce que Tawjih sait déjà avant le message (profil confirmé par l'élève)."""

    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict)
    interets: list[Interet] = Field(default_factory=list)


class Tour(BaseModel):
    role: Literal["eleve", "assistant"]
    texte: str


class Preference(BaseModel):
    """Un goût déclaré pour un sujet (« n7eb informatique ») ou un refus (« ma n7ebch el medecine »)."""
    sujet: str
    polarite: Literal["positive", "negative"]


class Reference(BaseModel):
    """Une expression qui renvoie à un élément d'un tour précédent (« el thenya » → la 2e filière listée)."""
    expression: str
    type: Literal["filiere", "sujet", "ville", "nombre", "option"]
    valeur: str


class Etat(BaseModel):
    """État du dialogue après ce tour : profil + historique + message (une correction remplace l'ancienne valeur)."""
    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict)
    interets: list[Interet] = Field(default_factory=list)
    sujets_vises: list[str] = Field(default_factory=list)
    sujets_refuses: list[str] = Field(default_factory=list)
    ville: str | None = None
    codes: list[str] = Field(default_factory=list)


class EcoleCitee(BaseModel):
    alias: str
    sujet: str | None = None
    codes: list[str] = Field(default_factory=list, description="Filières du guide de cet établissement.")


class Comprehension(BaseModel):
    intention: Intention
    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict, description="Code matière (MG, M, SP…) → note sur 20.")
    sujets: list[str] = Field(default_factory=list, description="Clés de sujets.json, dans l'ordre du message.")
    codes: list[str] = Field(default_factory=list)
    ville: str | None = None
    interets: list[Interet] = Field(default_factory=list)
    preferences: list[Preference] = Field(default_factory=list, description="Goûts et refus déclarés, par sujet.")
    nombre: float | None = Field(default=None, description="Score ou FG cité (pas une note sur 20).")
    sens_nombre: SensNombre | None = None
    hors_guide: bool = False
    question: Question | None = Field(default=None, description="Première chose à demander, calculée par la politique.")
    candidates: list[str] = Field(default_factory=list, description=(
        "Filières liées à la demande : codes cités, sinon celles du premier sujet (filtrées par la ville).",
    )[0])
    source: Literal["regles", "classifieur", "llm"] = "regles"
    alerte_detresse: bool = Field(default=False, description="Le filet détresse a vu un signal faible : ajouter du soutien.")
    confiance: float | None = Field(default=None, description="Confiance de l'étage qui a conclu (0 à 1).")
    # NLU v5 (contextuelle).
    intentions: list[Intention] = Field(default_factory=list, description="Toutes les demandes ; la principale d'abord.")
    references: list[Reference] = Field(default_factory=list)
    ambigu: bool = False
    options: list[str] = Field(default_factory=list, description="Lectures possibles d'un message ambigu.")
    ecoles: list[EcoleCitee] = Field(default_factory=list)
    etat: Etat | None = None
