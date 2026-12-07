"""Cascade NLU : chaque étage ne passe la main qu'en cas de doute ; le filet détresse lève une alerte."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app
from tawjih.nlu import cascade

REGLAGES = {"seuils": {"regles": 0.85, "classifieur": 0.75, "detresse": 0.07},
            "precision_regles": {"comparaison": 0.95, "info_filiere": 0.6}, "repli_sans_llm": "classifieur"}
COMPARAISON = "pharma wala dentaire fi Monastir ?"  # règles : comparaison
INFO = "chnowa behya informatique ?"


@pytest.fixture
def etages(monkeypatch):
    """Classifieur factice (probabilités choisies par le test) et LLM espion."""
    etat = {"p": {}, "llm": None, "appels": 0}
    monkeypatch.setattr(cascade, "_classifieur", lambda: (None, REGLAGES))
    monkeypatch.setattr(cascade, "probabilites", lambda m: etat["p"])

    def llm(message, historique=None, profil=None):
        etat["appels"] += 1
        return etat["llm"]

    monkeypatch.setattr(cascade.etage_llm, "comprendre", llm)
    return etat


def test_regles_sures_sans_llm(etages):
    etages["p"] = {"comparaison": 0.4, "info_filiere": 0.5, "detresse": 0.01}
    r = cascade.comprendre(COMPARAISON)
    assert r.intention == "comparaison" and r.source == "regles" and r.confiance == 0.95
    assert etages["appels"] == 0 and not r.alerte_detresse


def test_classifieur_sur_impose_son_intention(etages):
    etages["p"] = {"recommandations": 0.9, "info_filiere": 0.08, "detresse": 0.02}
    r = cascade.comprendre(INFO)
    assert r.intention == "recommandations" and r.source == "classifieur" and r.confiance == 0.9
    assert etages["appels"] == 0


def test_doute_va_au_llm(etages):
    etages["p"] = {"recommandations": 0.5, "info_filiere": 0.45, "detresse": 0.05}
    etages["llm"] = cascade.regles(INFO).model_copy(update={"intention": "explorer", "source": "llm"})
    r = cascade.comprendre(INFO)
    assert etages["appels"] == 1 and r.source == "llm" and r.intention == "explorer"


def test_doute_sans_llm_repli_choisi_sur_validation(etages):
    etages["p"] = {"recommandations": 0.5, "info_filiere": 0.45, "detresse": 0.05}
    r = cascade.comprendre(INFO)  # le LLM rend None (pas de clé)
    assert etages["appels"] == 1 and r.source == "classifieur" and r.intention == "recommandations"
    assert cascade.comprendre(INFO, avec_llm=False).source == "classifieur" and etages["appels"] == 1


def test_alerte_detresse_court_circuite_les_regles(etages):
    """Probabilité modeste + indice d'émotion : même des règles sûres passent la main ; l'intention n'est pas forcée."""
    etages["p"] = {"comparaison": 0.8, "detresse": 0.2}
    r = cascade.comprendre(COMPARAISON + ", 5ayef barcha")
    assert etages["appels"] == 1  # le LLM aurait tranché
    assert r.intention == "comparaison" and r.alerte_detresse


def test_probabilite_modeste_sans_emotion_pas_d_alerte(etages):
    """« w fi Sousse ? », « ma n7ebch el tob » : 36 fausses alertes sur 160 cas du dev v2 avec l'ancien filet."""
    etages["p"] = {"comparaison": 0.8, "detresse": 0.2}
    r = cascade.comprendre(COMPARAISON)
    assert r.intention == "comparaison" and not r.alerte_detresse


def test_detresse_par_defaut_remplacee_par_la_classe_suivante(etages):
    etages["p"] = {"detresse": 0.5, "info_filiere": 0.3, "comparaison": 0.2}
    r = cascade.comprendre("et l'autre ?", avec_llm=False)
    assert r.intention == "info_filiere" and not r.alerte_detresse


def test_idees_noires_toujours_detresse(etages):
    """Le lexique des règles l'emporte sur le classifieur, même quand celui-ci n'y voit presque rien."""
    etages["p"] = {"decouverte": 0.9, "detresse": 0.01}
    for m in ("ما عادش نحب نعيش، سقطت في الباك", "my life is over, bac info 2026", "nheb nmout, sa9att"):
        assert cascade.comprendre(m, avec_llm=False).intention == "detresse", m


def test_lexique_seul_alerte_sans_voler_la_question(etages):
    """« im so lost » dans une vraie question d'orientation : alerte (phrase de soutien), la question est traitée."""
    etages["p"] = {"recommandations": 0.9, "detresse": 0.01}
    r = cascade.comprendre("should i try IHEC or ISG ? what should i pursue ? im so lost", avec_llm=False)
    assert r.intention == "recommandations" and r.alerte_detresse


def test_deux_indices_d_emotion_alertent(etages):
    etages["p"] = {"recommandations": 0.9, "detresse": 0.01}
    r = cascade.comprendre("bac sc w ayest, khayfa barcha, chnouwa na9ra ?", avec_llm=False)
    assert r.alerte_detresse


def test_sans_modele_la_cascade_se_reduit_aux_regles(monkeypatch):
    monkeypatch.setattr(cascade, "_classifieur", lambda: None)
    r = cascade.comprendre(COMPARAISON)
    assert r.intention == "comparaison" and r.source == "regles" and r.confiance is None


@pytest.mark.skipif(cascade._classifieur() is None, reason="modèle non entraîné (scripts/entrainer_nlu.py)")
def test_vrai_modele_par_la_route():
    j = TestClient(app).post("/api/comprendre", json={"message": COMPARAISON}).json()
    assert j["source"] in {"regles", "classifieur"} and 0 < j["confiance"] <= 1
    assert j["intention"] == "comparaison" and j["alerte_detresse"] is False
    p = cascade.probabilites("ma3adech najem, kol chay yheb ytih 3liya w bouya bech yo9tolni ken ma nnajjahch")
    assert max(p, key=p.get) == "detresse" or p["detresse"] >= 0.07
