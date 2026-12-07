"""Moteur de calcul déterministe de Tawjih : aucun chiffre ne vient du modèle de langage."""

from .donnees import Catalogue, Filiere, Offre, catalogue, dossier_donnees
from .formules import Formule, FormuleInvalide, lire
from .score import (
    Comparaison,
    NotesManquantes,
    Regles,
    Resultat,
    calculer_fg,
    calculer_t,
    comparer,
    note_apres_controle,
    regles,
)

__all__ = [
    "Catalogue", "Comparaison", "Filiere", "Formule", "FormuleInvalide", "NotesManquantes",
    "Offre", "Regles", "Resultat", "calculer_fg", "calculer_t", "catalogue", "comparer",
    "dossier_donnees", "lire", "note_apres_controle", "regles",
]
