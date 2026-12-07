"""Compréhension des messages d'élèves (NLU) : intention, informations, question à poser.

Une cascade (cascade.comprendre) qui ne passe à l'étage suivant qu'en cas de doute :
  - comprendre.comprendre : règles et lexiques (darja, arabizi, français, anglais), sans réseau ;
  - classifieur d'intention TF-IDF (nlu/modeles/, entraîné par scripts/entrainer_nlu.py) ;
  - llm.comprendre : LLM externe via LiteLLM (tawjih.llm), si un modèle et sa clé sont configurés.
Quel que soit l'étage, la question à poser est décidée par politique.question (du code).
"""

from .comprendre import comprendre
from .modele import Comprehension, ProfilConnu, Tour
from .politique import candidates, filieres_du_sujet, question
from .vocabulaire import VILLES, filieres_par_sujet, sujets

__all__ = [
    "Comprehension", "ProfilConnu", "Tour", "VILLES", "candidates", "comprendre", "filieres_du_sujet", "filieres_par_sujet",
    "question", "sujets",
]
