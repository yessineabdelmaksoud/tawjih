"""NLU v5, finalisation : références contextuelles, ambiguïté, demandes multiples, masquage avant le LLM.

Phrases écrites pour ces tests (pas copiées du dev v2 ni du test scellé).
"""

from __future__ import annotations

import pytest

from tawjih.nlu import v5
from tawjih.nlu.llm import masquer
from tawjih.nlu.modele import ProfilConnu, Tour


def refs(message: str, *tours: tuple[str, str], profil: ProfilConnu | None = None) -> set[tuple[str, str]]:
    h = [Tour(role=r, texte=t) for r, t in tours]
    return {(r.type, r.valeur) for r in v5.comprendre(message, h, profil, avec_llm=False).references}


# ─── Masquage : un chiffre de l'arabizi n'est pas un nombre de l'élève ───────


def test_masquage_garde_les_lettres_arabizi():
    m, v = masquer("a7sebli score fil 34701 b 152, 3andi 13 w 9addech")
    assert "a7sebli" in m and "9addech" in m and "3andi" in m and "34701" in m
    assert sorted(v.values()) == [13.0, 152.0]


def test_masquage_masque_toujours_les_vrais_nombres():
    m, v = masquer("2 options, 17.5 fil maths, bac 2025")
    assert v == {"n1": 2.0, "n2": 17.5, "n3": 2025.0} and "17.5" not in m


# ─── Références ──────────────────────────────────────────────────────────────


def test_ordinal_repond_au_choix_propose():
    assert refs("el thenya, score T", ("eleve", "3andi 150"), ("assistant", "150 hédhi FG wala score T ?")) == {
        ("option", "score T")}


def test_ordinal_arabizi_troisieme():
    assert refs("el tlatha chnouwa seuilha ?", ("assistant", "Fi Sousse : 30311, 30312, 30318.")) == {
        ("filiere", "30318")}


def test_celle_de_l_etablissement_ecrit_a_cote_du_code():
    h = ("assistant", "À Sousse : 30318 (ISG Sousse), 31318 (IHEC Sousse).")
    assert ("filiere", "31318") in refs("et celle de l'IHEC, le seuil ?", h)


def test_l_autre_retrouve_la_paire_d_avant():
    h = [("eleve", "34701 wala 34702 ?"), ("assistant", "34701 : pharmacie à Monastir…"),
         ("eleve", "parle-moi de 34701"), ("assistant", "34701 se fait à la faculté de pharmacie de Monastir.")]
    assert refs("et l'autre ?", *h) == {("filiere", "34702")}


def test_pronom_vise_le_sujet_amene_par_l_eleve():
    h = ("eleve", "chnouwa el biotech ?"), ("assistant", "La biotechnologie mélange biologie et chimie.")
    assert refs("w hiya fiha khedma ?", *h) == {("sujet", "biotech")}


def test_meme_ville_est_celle_de_l_eleve():
    h = ("eleve", "Is there pharmacy in Sfax?"), ("assistant", "No, pharmacy is only in Monastir.")
    assert refs("and nursing in the same city?", *h) == {("ville", "Sfax")}


@pytest.mark.parametrize("message", ["و في صفاقس؟", "et à Sfax plutôt ?", "famma fi Sfax ?"])
def test_ellipse_de_ville_garde_le_sujet(message):
    assert refs(message, ("eleve", "kiné fi Tunis 9addech ?"), ("assistant", "Kiné fi Tunis : 10744.")) == {
        ("sujet", "kine")}


# ─── Ambiguïté ───────────────────────────────────────────────────────────────


def amb(message: str, profil: ProfilConnu | None = None) -> list[str]:
    return v5.comprendre(message, [], profil, avec_llm=False).options


@pytest.mark.parametrize("message", [
    "3andi 12 chnouwa najem na9ra ?",          # moyenne ou note ?
    "je suis en bac sciences, quelles licences ?",  # quelle section de sciences ?
    "fel kimia 9addech coefficient ?",         # dépend de la section
    "c'est quand la date limite ?",            # délai de quelle étape ?
    "ISET Sousse wala ISET Sfax ?",             # (ville donnée : pas ambigu, voir plus bas)
])
def test_lectures_concurrentes(message):
    attendu = "ISET" not in message
    assert bool(amb(message)) is attendu, (message, amb(message))


def test_etablissement_dans_plusieurs_villes():
    assert len(amb("ISG chnouwa el seuil ?")) >= 2


def test_pas_ambigu_quand_le_profil_tranche():
    assert amb("fel kimia 9addech coefficient ?", ProfilConnu(section="sciences_experimentales")) == []


def test_correction_n_est_pas_ambigue():
    assert amb("pardon c 12.5 pas 15.2") == []


def test_calcul_d_une_filiere_a_choisir_n_est_pas_ambigu():
    """La carte de choix de filière y répond ; marquer l'ambiguïté doublerait la question."""
    assert amb("a7sebli score informatique fi Sousse") == []


# ─── Demandes multiples ──────────────────────────────────────────────────────


@pytest.mark.parametrize("message, attendues", [
    ("ISI wala ENSI lel info ? w 9addech el seuil", {"comparaison", "info_filiere"}),
    ("pharma wala dentaire, laquelle a plus de débouchés ? et elles sont où ?", {"comparaison"}),
    ("I like design, what do you suggest and what's available in Sousse?", {"recommandations", "explorer"}),
    ("a7sebli score fil 34701 w kifech nsajel ?", {"calcul_score", "info_filiere"}),
])
def test_toutes_les_demandes(message, attendues):
    assert attendues <= set(v5.comprendre(message, avec_llm=False).intentions)
