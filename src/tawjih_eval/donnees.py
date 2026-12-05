"""Chargement des cas, des sujets et du catalogue officiel ; politique de clarification."""

from __future__ import annotations

import json
from pathlib import Path

from .schema import Attendu, Cas, Profil, Question

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_CAS = RACINE / "cas"

# Vocabulaire et politique : une seule source, dans tawjih-api (tawjih.nlu).
from tawjih.nlu import VILLES, filieres_par_sujet, sujets  # noqa: E402,F401
from tawjih.nlu import politique  # noqa: E402

coefficients_fg = politique.coefficients_fg


def candidates(a: Attendu) -> tuple[str, ...]:
    """Filières qui répondent à la demande : codes cités, sinon premier sujet, filtré par ville."""
    return politique.candidates(a.sujets, a.codes, a.ville)


def question_attendue(profil: Profil, a: Attendu) -> Question | None:
    """Politique de clarification de Tawjih (tawjih.nlu.politique), appliquée telle quelle."""
    return politique.question(
        intention=a.intention,
        section=a.section or profil.section,
        notes={**profil.notes, **a.notes},
        sujets=a.sujets, codes=a.codes, ville=a.ville,
        interets=[*profil.interets, *a.interets],
        nombre=a.nombre, sens_nombre=a.sens_nombre, hors_guide=a.hors_guide,
    )


def charger_cas(dossier: Path = DOSSIER_CAS) -> list[tuple[Path, int, dict]]:
    """(fichier, ligne, objet JSON brut) pour chaque cas d'un dossier ou d'un fichier ; validation à part."""
    lignes = []
    for f in [dossier] if dossier.is_file() else sorted(dossier.glob("*.jsonl")):
        for i, ligne in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if ligne.strip():
                lignes.append((f, i, json.loads(ligne)))
    return lignes


def cas_valides(dossier: Path = DOSSIER_CAS) -> list[Cas]:
    return [Cas.model_validate(o) for _, _, o in charger_cas(dossier)]
