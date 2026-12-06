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
