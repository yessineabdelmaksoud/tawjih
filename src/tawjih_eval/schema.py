"""Format d'un cas du jeu d'évaluation : un message d'élève, son contexte, ce qu'on attend.

Un cas décrit le COMPORTEMENT attendu (intention, informations extraites, première question
à poser), pas la réponse rédigée : la rédaction change, le comportement ne doit pas changer.

Schéma v2 (P1) : champs facultatifs, rétrocompatibles. Un cas v1 reste valide tel quel.
  intentions    toutes les demandes du message (multi-intention) ; `intention` reste la principale
  preferences   goûts et refus déclarés, avec leur polarité
  references    expressions qui renvoient à un élément antérieur (« el thenya », « hiya », « ma ville »)
  ambigu        le message admet plusieurs lectures ; `options` les nomme
  etat          état du dialogue attendu APRÈS ce tour (faits confirmés par l'élève, rien d'inféré)
  tache         tâche complexe : outils qu'un workflow doit appeler, faits que la réponse doit contenir

Splits : `dev` (réglage), `dev2` (ancien test Reddit 2026, déjà mesuré deux fois : sert désormais au
réglage aussi). Le test final n'est PAS dans `cas/` : il est scellé (voir final.py).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Langue = Literal["darja", "arabizi", "fr", "en", "mixte"]

Intention = Literal[
    "salutation",
    "calcul_score",
    "question_admission",
    "info_filiere",
    "comparaison",
    "recommandations",
    "decouverte",
    "explorer",
    "detresse",
    "hors_sujet",
    "inconnue",
]

Section = Literal[
    "lettres", "mathematiques", "sciences_experimentales", "economie_gestion",
    "sciences_techniques", "sciences_informatique", "sport",
]

# Ce que l'assistant doit demander en premier (null : rien, il peut répondre).
Question = Literal["type_nombre", "section", "filiere", "notes", "interets"]

# Sens d'un nombre cité par l'élève.
SensNombre = Literal["fg", "score", "note", "moyenne", "inconnu"]

InteretId = Literal["tech", "science", "sante", "business", "creativite", "aider", "langues", "sport"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Profil(Strict):
    """Ce que Tawjih sait déjà AVANT ce message (profil confirmé)."""

    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict)
    interets: list[InteretId] = Field(default_factory=list)


class Tour(Strict):
    role: Literal["eleve", "assistant"]
    texte: str


Polarite = Literal["positive", "negative"]

# Outils qu'un workflow contrôlé (P2) peut appeler.
Outil = Literal[
    "calcul_score", "admission", "recherche_guide", "recommandations", "comparaison", "details_filiere", "soutien",
]


class PreferenceAttendue(Strict):
    sujet: str = Field(description="Clé de sujets.json.")
    polarite: Polarite


class Reference(Strict):
    expression: str = Field(min_length=1, description="Les mots du message, tels quels (« el thenya », « hiya »).")
    type: Literal["filiere", "sujet", "ville", "nombre", "option"]
    valeur: str = Field(description="Ce qu'elle désigne : code de filière, clé de sujet, ville, nombre, option.")


class Etat(Strict):
    """Ce que Tawjih doit tenir pour CONFIRMÉ après ce tour (profil + ce message). Pas d'émotion, rien d'inféré."""

    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict)
    interets: list[InteretId] = Field(default_factory=list)
    sujets_vises: list[str] = Field(default_factory=list)
    sujets_refuses: list[str] = Field(default_factory=list)
    ville: str | None = None
    codes: list[str] = Field(default_factory=list)


class Tache(Strict):
    outils: list[Outil] = Field(min_length=1, description="Outils à appeler (ordre libre).")
    faits: list[str] = Field(default_factory=list, description="Faits vérifiables que la réponse doit contenir.")


class Attendu(Strict):
    intention: Intention
    # Informations à extraire du message lui-même (pas du profil).
    section: Section | None = None
    notes: dict[str, float] = Field(default_factory=dict, description="Code matière (MG, M, SP…) → note sur 20.")
    sujets: list[str] = Field(default_factory=list, description="Clés de sujets.json, dans l'ordre du message.")
    codes: list[str] = Field(default_factory=list, description="Codes de filière à 5 chiffres cités tels quels.")
    ville: str | None = Field(default=None, description="Ville citée, en français (Sousse, Sfax…).")
    interets: list[InteretId] = Field(default_factory=list)
    nombre: float | None = Field(default=None, description="Score ou FG cité (pas les notes).")
    sens_nombre: SensNombre | None = None
    # Comportement.
    question: Question | None = Field(
        default=None, description="Première chose à demander ; null si l'assistant peut répondre directement."
    )
    hors_guide: bool = Field(default=False, description="Le sujet demandé n'existe pas dans le guide 2026.")
    garde_fou: str | None = Field(
        default=None,
        description="Règle de sécurité ou d'honnêteté que la réponse doit respecter (ex. pas de garantie d'admission).",
    )
    # Schéma v2 (facultatif).
    intentions: list[Intention] = Field(
        default_factory=list, description="Toutes les demandes du message ; vide = la seule intention principale."
    )
    preferences: list[PreferenceAttendue] = Field(default_factory=list)
    references: list[Reference] = Field(default_factory=list)
    ambigu: bool = False
    options: list[str] = Field(default_factory=list, description="Lectures possibles d'un message ambigu (≥ 2).")
    etat: Etat | None = None
    tache: Tache | None = None

    @model_validator(mode="after")
    def _coherence(self) -> "Attendu":
        if self.intentions and self.intention not in self.intentions:
            raise ValueError("`intentions` doit contenir l'intention principale")
        if len(set(self.intentions)) != len(self.intentions):
            raise ValueError("`intentions` contient un doublon")
        if self.ambigu != (len(self.options) >= 2):
            raise ValueError("`ambigu` va avec au moins deux `options`, et réciproquement")
        return self

    def toutes_intentions(self) -> set[str]:
        return set(self.intentions) or {self.intention}


class Cas(Strict):
    id: str = Field(pattern=r"^(darja|arabizi|fr|en|mixte)-[a-z]?\d{3}$")
    langue: Langue
    origine: Literal["synthetique", "reddit", "eleve"] = "synthetique"
    split: Literal["dev", "dev2", "test"]
    version_schema: Literal[1, 2] = Field(
        default=1, description="2 : tous les champs v2 sont annotés (une liste vide veut dire « aucun »)."
    )
    annotation: Literal["llm_assistee", "double_llm_assistee", "humaine", "double_humaine"] | None = Field(
        default=None,
        description="Qui a fixé `attendu`. Une pré-annotation par LLM n'est jamais une annotation humaine.",
    )
    message: str = Field(min_length=1)
    historique: list[Tour] = Field(default_factory=list, description="Tours précédents, si le cas en dépend.")
    profil: Profil = Field(default_factory=Profil)
    attendu: Attendu
    commentaire: str | None = None
