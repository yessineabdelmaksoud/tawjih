"""Tests sur le vrai catalogue officiel 2026 extrait par tawjih-data."""

from __future__ import annotations

import pytest

from tawjih.moteur import calculer_fg, calculer_t, catalogue, comparer, dossier_donnees, regles
from tawjih.moteur.matieres import LIBELLES

CAT = catalogue()
R = regles(dossier_donnees() / "clean/regles_2026.json")
TOUTES_LES_NOTES = {m: 12.0 for m in LIBELLES}


def test_taille_du_catalogue():
    assert len(CAT.filieres) == 723
    assert sum(len(f.offres) for f in CAT.filieres.values()) == 3276


def test_toutes_les_formules_sont_lues_sauf_celles_a_verifier():
    illisibles = sorted(
        (f.code, o.type_bac) for f in CAT.filieres.values() for o in f.offres.values() if o.formule is None
    )
    # Seule la formule IHEC (10377), illisible dans le PDF officiel, reste à vérifier à la main.
    assert {code for code, _ in illisibles} == {"10377"}


def test_toutes_les_formules_se_calculent():
    for f in CAT.filieres.values():
        for o in f.offres.values():
            if o.formule is None:
                continue
            t = calculer_t(o.formule, 100.0, TOUTES_LES_NOTES)
            assert 100 <= t.valeur <= 100 + 20, (f.code, o.type_bac, o.formule_texte)


def test_licence_arabe_tunis_bac_lettres():
    f = CAT.filiere("10101")
    assert "العربية" in f.nom and f.tutelle == "جامعة تونس"
    o = f.offres["lettres"]
    assert o.formule_texte == "FG+AR"
    assert o.capacite == 78
    assert o.seuils == {2023: pytest.approx(95.6117), 2024: pytest.approx(97.875), 2025: pytest.approx(99.8685)}


def test_parcours_complet_d_un_eleve():
    """Un élève de lettres : FG → T pour 10101 → position face à 2023–2025."""
    notes = {"MG": 11.5, "A": 13, "PH": 11, "HG": 12, "F": 10, "Ang": 12}
    fg = calculer_fg("lettres", notes, R).valeur  # 4×11,5 + 1,5×13 + 1,5×11 + 12 + 10 + 12
    assert fg == pytest.approx(116.0)
    o = CAT.filiere("10101").offres["lettres"]
    t = calculer_t(o.formule, fg, notes).valeur  # + AR
    assert t == pytest.approx(129.0)
    assert comparer(t, o.seuils).position == "au-dessus"
