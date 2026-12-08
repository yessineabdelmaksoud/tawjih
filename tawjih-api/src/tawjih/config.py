"""Configuration locale : les secrets restent dans tawjih-api/.env, ignoré par Git."""

import os
from pathlib import Path


def charger_env() -> None:
    """Charge le fichier au démarrage, sans remplacer les variables du processus."""
    fichier = Path(__file__).resolve().parents[2] / ".env"
    if not fichier.exists():
        return
    for ligne in fichier.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if ligne and not ligne.startswith("#") and "=" in ligne:
            cle, valeur = ligne.split("=", 1)
            os.environ.setdefault(cle.strip(), valeur.strip().strip('"').strip("'"))
