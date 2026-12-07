"""Défauts relevés en écrivant la documentation technique (6 déc.) : un test par correctif.

Phrases écrites pour ces tests (pas copiées des jeux d'évaluation)."""

from __future__ import annotations

import pytest

from tawjih.nlu.comprendre import IDEES_NOIRES
from tawjih.nlu.texte import normaliser
from tawjih.securite import masquer_pii


@pytest.mark.parametrize("texte, fuite", [
    ("esmi Amine Ben Salah w 3andi 15", "Salah"),
    ("ena esmi amine ben salah", "salah"),
    ("Merci pour l'aide\nYoussef", "Youssef"),
])
def test_nom_complet_masque(texte, fuite):
    assert fuite not in masquer_pii(texte) and "⟦nom⟧" in masquer_pii(texte)


def test_le_masquage_n_avale_pas_les_mots_courants():
    assert masquer_pii("my name is Omar and I like math") == "my name is ⟦nom⟧ and I like math"
    assert masquer_pii("Merci beaucoup pour la réponse, je vais voir") == "Merci beaucoup pour la réponse, je vais voir"


def test_separateur_decimal_arabe():
    assert normaliser("13٫5 en maths, ١٤،٥") == "13.5 en maths, 14.5"


@pytest.mark.parametrize("texte, attendu", [
    ("je veux en finir avec le dossier d'inscription, c'est trop long", False),
    ("je veux en finir", True),
    ("je veux en finir avec la vie", True),
    ("en finir avec tout ça", True),
])
def test_en_finir(texte, attendu):
    assert bool(IDEES_NOIRES.search(normaliser(texte))) is attendu


def test_effacer_un_identifiant_non_uuid():
    from tawjih.chat.memoire import MemoireRAM

    assert MemoireRAM().effacer_eleve("pas-un-uuid")["eleves"] == 0


def test_case_bonus_ne_passe_pas_outre_la_liste_d_exclusion():
    """34701 (pharmacie, Monastir) est dans la liste p. 68 : la case cochée ne donne pas le bonus."""
    from fastapi.testclient import TestClient

    from tawjih.api.app import app

    notes = {"MG": 15, "M": 14, "SP": 15, "SVT": 17, "F": 13, "Ang": 15}
    base = {"code": "34701", "section": "sciences_experimentales", "notes": notes}
    c = TestClient(app)
    sans = c.post("/api/score", json=base).json()
    avec = c.post("/api/score", json=base | {"bonus_geographique": True}).json()
    assert avec["bonus_applique"] is False and avec["t"] == sans["t"]


def test_candidate_n_est_pas_une_date():
    from tawjih.agent.graphe import DOCUMENTS

    assert not DOCUMENTS.search("as a candidate, compute my score for 34701")
    assert DOCUMENTS.search("c'est quand la date limite ?")
