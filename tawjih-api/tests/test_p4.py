"""P4 : moteur de recommandation — contraintes dures jamais violées, chaque raison vérifiable par un champ calculé."""

from __future__ import annotations

import pytest

from tawjih.moteur import catalogue
from tawjih.nlu import filieres_par_sujet
from tawjih.reco import ProfilReco, evaluer
from tawjih.reco.moteur import faisabilite, resoudre

NOTES_SE = {"MG": 14, "A": 12, "F": 13, "Ang": 15, "PH": 12, "M": 14, "SP": 15, "SVT": 17, "HG": 12, "Info": 13}

PROFILS = [
    ProfilReco(section="sciences_experimentales", notes=NOTES_SE, sujets_aimes=["pharmacie"], interets=["sante"],
               sujets_refuses=["medecine", "dentaire"]),
    ProfilReco(section="mathematiques", notes={}, sujets_aimes=["informatique"], mobilite="reste", gouvernorat="Sousse"),
    ProfilReco(section="economie_gestion", notes={}, interets=["business"], universites=["جامعة صفاقس"], mobilite="reste"),
    ProfilReco(section="lettres", notes={}, sujets_refuses=["droit"]),
]


@pytest.mark.parametrize("p", PROFILS)
def test_aucune_contrainte_dure_violee(p):
    cat = catalogue()
    refuses = set().union(*(set(filieres_par_sujet(k)) for k in p.sujets_refuses)) if p.sujets_refuses else set()
    items = evaluer(p)
    assert items
    for it in items:
        f = cat.filieres[it.code]
        assert p.section in f.offres
        assert it.code not in refuses
        if p.mobilite == "reste" and (p.universites or p.gouvernorat):
            assert f.tutelle in p.universites or f.gouvernorat == p.gouvernorat


@pytest.mark.parametrize("p", PROFILS)
def test_chaque_raison_renvoie_a_un_champ_calcule(p):
    for it in evaluer(p)[:30]:
        d = it.dict()
        for r in d["raisons"] + d["ecarts"]:
            v = resoudre(d, r.champ if hasattr(r, "champ") else r["champ"])
            assert v not in (None, []), (it.code, r)


def test_raisons_coherentes_avec_les_nombres():
    for it in evaluer(PROFILS[0])[:50]:
        fa = it.faisabilite
        for r in it.raisons + it.ecarts:
            if r.champ == "faisabilite.annees_au_dessus":
                n, k = fa["annees_connues"], fa["annees_au_dessus"]
                assert str(n) in r.texte
                assert ("sous" in r.texte) == (k == 0)
                # le texte dit la même chose que les nombres du moteur
                seuils = [s for s in catalogue().filieres[it.code].offres[PROFILS[0].section].seuils.values() if s]
                assert k == sum(1 for s in seuils if it.t >= s)


def test_faisabilite_monotone_et_historique_court():
    s = {2023: 150.0, 2024: 152.0, 2025: 149.0}
    assert faisabilite(140, s)["proba"] < faisabilite(150, s)["proba"] < faisabilite(160, s)["proba"]
    court = faisabilite(150, {2023: None, 2024: None, 2025: 150.0})
    assert court["historique_court"] and court["sigma"] > faisabilite(150, s)["sigma"]
    assert faisabilite(150, {2023: None})["proba"] is None


def test_sujet_aime_en_tete_ou_ambitieux():
    pharma = set(filieres_par_sujet("pharmacie"))
    fort = {k: 19.0 for k in NOTES_SE} | {"MG": 18.5}
    items = evaluer(ProfilReco(section="sciences_experimentales", notes=fort, sujets_aimes=["pharmacie"]))
    assert any(i.code in pharma for i in items[:10])  # aimé et atteignable : en tête
    items = evaluer(ProfilReco(section="sciences_experimentales", notes=NOTES_SE, sujets_aimes=["pharmacie"]))
    assert all(i.categorie == "ambitieux" for i in items if i.code in pharma)  # aimé mais loin : dit « ambitieux »


def test_route_recommandations():
    from fastapi.testclient import TestClient

    from tawjih.api.app import app

    r = TestClient(app).post("/api/recommandations", json={"profil": {"section": "lettres", "sujets_refuses": ["droit"]},
                                                           "limite": 5}).json()
    assert len(r["items"]) == 5 and r["categories"] and "notes" in r["profil_incomplet"]
