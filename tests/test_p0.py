"""P0 de la feuille de route : préférences déclarées, `candidates` et `details` d'une seule source, LLM coupé
dans l'API servie sauf réglage explicite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app
from tawjih.nlu import cascade, comprendre

client = TestClient(app)


def prefs(message: str) -> list[tuple[str, str]]:
    return [(p.sujet, p.polarite) for p in comprendre(message).preferences]


@pytest.mark.parametrize("message", [
    "n7eb informatique",
    "ena bac math w n7eb informatique, chnowa na9ra ?",
    "نحب الإعلامية",
    "j'aime l'informatique",
    "I love computer science",
])
def test_gout_declare_est_un_interet(message):
    c = comprendre(message)
    assert ("informatique", "positive") in prefs(message)
    assert "tech" in c.interets


@pytest.mark.parametrize("message, attendu", [
    ("ma n7ebch el medecine, n7eb informatique", [("medecine", "negative"), ("informatique", "positive")]),
    ("je n'aime pas la medecine mais j aime le droit", [("medecine", "negative"), ("droit", "positive")]),
    ("I don't like law, I want to study computer science", [("droit", "negative"), ("informatique", "positive")]),
    ("ما نحبش الطب، نحب الإعلامية", [("medecine", "negative"), ("informatique", "positive")]),
])
def test_refus_et_gout(message, attendu):
    from tawjih.nlu import filieres_par_sujet, sujets

    c = comprendre(message)
    assert prefs(message) == attendu
    (refuse, _), (aime, _) = attendu
    # Le sujet aimé est visé, le sujet refusé ne l'est pas ; seul le goût donne des intérêts.
    assert c.candidates and set(c.candidates) <= set(filieres_par_sujet(aime))
    assert not set(c.candidates) & set(filieres_par_sujet(refuse))
    assert set(c.interets) == set(sujets()[aime].interets)


def test_un_sujet_refuse_n_est_jamais_vise():
    from tawjih.nlu import filieres_par_sujet

    c = comprendre("ma n7ebch el medecine, n7eb informatique")
    assert c.candidates and not set(c.candidates) & set(filieres_par_sujet("medecine"))
    assert set(c.candidates) <= set(filieres_par_sujet("informatique"))


def test_sans_verbe_de_gout_pas_de_preference():
    assert prefs("chnowa behya informatique ?") == []
    assert comprendre("chnowa behya informatique ?").interets == []


MESSAGES = [
    "salam", "a7sebli score fil pharma, ena sc exp", "najem nodkhel 10700 b 160 ?", "chnowa behya informatique fi sousse ?",
    "pharma wala dentaire fi Monastir ?", "bac math w n7eb informatique, chnowa na9ra ?", "ma na3rech chnowa n7eb",
    "a3tini les filieres fi sfax", "ma n7ebch el medecine, n7eb informatique", "30311 wala 10700 ?", "chkoun rbe7 el match",
]


@pytest.mark.parametrize("message", MESSAGES)
def test_candidates_et_details_concordent(message):
    """Une seule source : codes cités, sinon les filières du premier sujet visé (celles de `details`)."""
    j = client.post("/api/comprendre", json={"message": message}).json()
    refuses = {p["sujet"] for p in j["preferences"] if p["polarite"] == "negative"}
    vises = [d for d in j["details"] if d["cle"] not in refuses]
    if j["codes"]:
        assert j["candidates"] == j["codes"]
    elif vises:
        assert j["candidates"] == vises[0]["codes"][:50] and j["candidates"]
    else:
        assert j["candidates"] == []


def test_api_sans_llm_par_defaut(monkeypatch):
    """L'API servie n'envoie rien au LLM sans TAWJIH_LLM_DANS_API=1, même avec un modèle configuré (NLU v5)."""
    from tawjih import llm

    appels = []
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "faux/modele")
    monkeypatch.setattr(llm, "disponible", lambda: True)
    monkeypatch.setattr(llm, "_completion", lambda **k: appels.append(1))
    assert client.post("/api/comprendre", json={"message": "chnowa behya informatique w kifech nsajel ?"}).status_code == 200
    assert appels == []
    monkeypatch.setenv("TAWJIH_LLM_DANS_API", "1")
    client.post("/api/comprendre", json={"message": "chnowa behya informatique w kifech nsajel ?"})
    assert appels == []  # le drapeau seul ne suffit pas : profils fictifs (démo) ou fournisseur validé
    monkeypatch.setenv("TAWJIH_DEMO_FICTIF", "1")
    client.post("/api/comprendre", json={"message": "chnowa behya informatique w kifech nsajel ?"})
    assert appels == []  # démo sans mémoire vive : refusé (les profils seraient gardés en base)
    monkeypatch.setenv("TAWJIH_MEMOIRE", "ram")
    client.post("/api/comprendre", json={"message": "chnowa behya informatique w kifech nsajel ?"})
    assert appels  # démo sur profils fictifs, rien n'est gardé : la voie LLM de la v5 est essayée
