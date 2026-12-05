"""Tests du moteur : exemples officiels du guide 2026 (p. 19), formules, position."""

from __future__ import annotations

import pytest

from tawjih.moteur import (
    FormuleInvalide,
    NotesManquantes,
    calculer_fg,
    calculer_t,
    comparer,
    dossier_donnees,
    lire,
    note_apres_controle,
    regles,
)

R = regles(dossier_donnees() / "clean/regles_2026.json")

ASMA = {"MG": 10.32, "M": 7.25, "SP": 5.75, "SVT": 11.5, "F": 12.5, "Ang": 11.75}
QAIS = {"MG": 11, "M": 6, "SP": 8.75, "TE": 13.37, "F": 9.25, "Ang": 13}


# --- Exemples officiels du guide (p. 19) ----------------------------------------

def test_fg_asma_bac_maths():
    assert calculer_fg("mathematiques", ASMA, R).valeur == pytest.approx(94.405)


def test_fg_qais_bac_technique():
    assert calculer_fg("sciences_techniques", QAIS, R).valeur == pytest.approx(104.055)


def test_t_qais_licence_genie_electrique():
    fg = calculer_fg("sciences_techniques", QAIS, R).valeur
    assert calculer_t("FG+(SP+TE)/2", fg, QAIS).valeur == pytest.approx(115.115)


def test_t_qais_avec_bonus_geographique():
    fg = calculer_fg("sciences_techniques", QAIS, R).valeur
    t = calculer_t("FG+(SP+TE)/2", fg, QAIS, bonus_geographique=True)
    assert t.valeur == pytest.approx(123.17305)  # le guide affiche 123,1731
    assert t.lignes[-1].libelle.startswith("Bonus géographique")


def test_detail_fg_lisible():
    r = calculer_fg("mathematiques", ASMA, R)
    assert [l.libelle for l in r.lignes][:2] == ["Moyenne générale", "Mathématiques"]
    assert r.lignes[0].detail == "4 × 10,32"
    assert sum(l.valeur for l in r.lignes) == pytest.approx(r.valeur)


# --- Notes manquantes -----------------------------------------------------------

def test_fg_signale_les_notes_manquantes():
    with pytest.raises(NotesManquantes) as e:
        calculer_fg("mathematiques", {"MG": 12, "M": 10}, R)
    assert set(e.value.manquantes) == {"SP", "SVT", "F", "Ang"}


def test_t_signale_les_notes_manquantes():
    with pytest.raises(NotesManquantes) as e:
        calculer_t("FG+(M+Info)/2", 100, {"M": 12})
    assert e.value.manquantes == ["Info"]


# --- Formules -------------------------------------------------------------------

@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("FG", 100),
        ("FG+PH", 112),
        ("FG+(M+SP)/2", 113),
        ("FG+(2AR+ANG+F)/4", 112.75),  # coefficient implicite : 2AR = 2 × AR
        ("FG+(AR+FR)/2", 113.5),  # FR et F désignent le français
        ("FG+Max(M-12,0)", 102),
        ("FG + Max((M-12),0) + Max((Ang-15),0)", 102),
        ("FG+Spt", 111),
        ("FG+Sp-sport", 111),
    ],
)
def test_formules(texte, attendu):
    notes = {"FG": 100, "PH": 12, "M": 14, "SP": 12, "A": 13, "Ang": 11, "F": 14, "SpSport": 11}
    assert lire(texte).evaluer(notes) == pytest.approx(attendu)


def test_alias_ramenes_au_code_canonique():
    assert lire("FG+(AR+ANG+FR+Inf+ECO+GEST)/6").matieres == {"A", "Ang", "F", "Info", "Ec", "Ge"}


@pytest.mark.parametrize(
    "texte",
    ["__import__('os')", "FG+XYZ", "FG+(M+SP", "FG+M)", "FG;M", "-FG+Max((Ang (Max((M-12),0+(0,(15"],
)
def test_formules_refusees(texte):
    with pytest.raises(FormuleInvalide):
        lire(texte)


# --- Session de contrôle et position ----------------------------------------------

def test_note_apres_controle():
    assert note_apres_controle(8, 14) == pytest.approx(10)


def test_position():
    assert comparer(120, {2023: 110, 2024: 115, 2025: 119}).position == "au-dessus"
    assert comparer(100, {2023: 110, 2024: 115, 2025: 119}).position == "en-dessous"
    c = comparer(116, {2023: 110, 2024: 115, 2025: 119})
    assert c.position == "certaines-annees"
    assert c.ecarts == pytest.approx({2023: 6, 2024: 1, 2025: -3})


def test_position_ignore_les_annees_sans_score():
    c = comparer(120, {2023: None, 2024: 115, 2025: 119})
    assert c.position == "au-dessus"
    assert c.annees_sans_score == (2023,)
    assert comparer(120, {2023: None, 2024: None, 2025: None}).position is None
