"""Tests de l'API HTTP."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app

client = TestClient(app)
LETTRES = {"MG": 11.5, "A": 13, "PH": 11, "HG": 12, "F": 10, "Ang": 12}


def test_sante():
    r = client.get("/api/sante")
    assert r.status_code == 200
    j = r.json()
    assert {k: j[k] for k in ("statut", "filieres", "annee_regles")} == {"statut": "ok", "filieres": 723, "annee_regles": 2026}
    assert j["memoire"] in ("MemoireRAM", "MemoirePG") and j["llm_dans_api"] is False


def test_regles():
    r = client.get("/api/regles").json()
    assert r["coefficients_fg"]["mathematiques"] == {"MG": 4, "M": 2, "SP": 1.5, "SVT": 0.5, "F": 1, "Ang": 1}
    assert r["sources"][0]["page"] == 16


def test_lister_et_filtrer():
    tout = client.get("/api/filieres").json()
    assert tout["total"] == 723 and len(tout["elements"]) == 50
    sport = client.get("/api/filieres", params={"type_bac": "sport", "limite": 500}).json()
    assert 0 < sport["total"] < 723
    assert all("sport" in f["types_bac"] for f in sport["elements"])
    par_code = client.get("/api/filieres", params={"q": "10101"}).json()
    assert [f["code"] for f in par_code["elements"]] == ["10101"]


def test_detail_filiere():
    r = client.get("/api/filieres/10101").json()
    lettres = next(o for o in r["offres"] if o["type_bac"] == "lettres")
    assert lettres == {
        "type_bac": "lettres", "formule": "FG+AR", "formule_a_verifier": False,
        "capacite": 78, "matiere_exigee": False,
        "seuils": {"2023": 95.6117, "2024": 97.875, "2025": 99.8685},
    }
    assert r["sources"][0]["page"] == 2


def test_filiere_inconnue():
    r = client.get("/api/filieres/99999")
    assert r.status_code == 404 and r.json()["erreur"] == "filiere_inconnue"


def test_fg_exemple_officiel_asma():
    r = client.post("/api/fg", json={"section": "mathematiques",
                                      "notes": {"MG": 10.32, "M": 7.25, "SP": 5.75, "SVT": 11.5, "F": 12.5, "Ang": 11.75}})
    assert r.status_code == 200
    assert r.json()["fg"] == pytest.approx(94.405)


def test_score_complet():
    r = client.post("/api/score", json={"code": "10101", "section": "lettres", "notes": LETTRES})
    assert r.status_code == 200
    d = r.json()
    assert (d["fg"], d["t"], d["position"], d["capacite"]) == (116.0, 129.0, "au-dessus", 78)
    assert d["ecarts"]["2025"] == pytest.approx(29.1315)
    assert {s["document"] for s in d["sources"]} >= {"Guide d'orientation universitaire 2026"}
    assert "pas une garantie" in d["avertissement"]


def test_score_avec_bonus():
    sans = client.post("/api/score", json={"code": "10101", "section": "lettres", "notes": LETTRES}).json()
    avec = client.post("/api/score", json={"code": "10101", "section": "lettres", "notes": LETTRES,
                                           "bonus_geographique": True}).json()
    assert avec["t"] == pytest.approx(sans["t"] * 1.07)


def test_bonus_decide_par_gouvernorat():
    """10101 (FSHS Tunis) : bonus pour un élève de Tunis, pas pour Sfax (la formation existe à Sfax)."""
    base = {"code": "10101", "section": "lettres", "notes": LETTRES}
    sans = client.post("/api/score", json=base).json()
    tunis = client.post("/api/score", json=base | {"gouvernorat": "Tunis"}).json()
    sfax = client.post("/api/score", json=base | {"gouvernorat": "Sfax", "bonus_geographique": True}).json()
    assert tunis["bonus_applique"] is True and tunis["t"] == pytest.approx(sans["t"] * 1.07)
    assert sfax["bonus_applique"] is False and sfax["t"] == sans["t"]  # le gouvernorat l'emporte sur la case
    assert "40101" in sfax["bonus_raison"]


def test_bonus_exclu_et_indecidable():
    from tawjih.moteur import catalogue
    cat = catalogue()
    medecine = next(c for c, f in cat.filieres.items() if f.code_national == "700")
    assert cat.bonus(medecine, cat.filieres[medecine].gouvernorat)[0] is False  # liste p. 68
    # Sport au Kef pour un élève de Jendouba : pas de STAPS à Jendouba → règle du plus proche, non calculée.
    assert cat.bonus("82450", "Jendouba")[0] is None
    assert cat.filieres["82450"].nom.startswith("الإجازة في علوم وتقنيات الأنشطة البدنية")


def test_score_notes_manquantes():
    r = client.post("/api/score", json={"code": "10101", "section": "lettres", "notes": {"MG": 12}})
    assert r.status_code == 422
    d = r.json()
    assert d["erreur"] == "notes_manquantes"
    assert {m["code"] for m in d["details"]["manquantes"]} == {"A", "PH", "HG", "F", "Ang"}


def test_score_section_non_ouverte():
    ouvertes = client.get("/api/filieres/10101").json()["types_bac"]
    fermee = next(s for s in ["sport", "sciences_techniques", "mathematiques"] if s not in ouvertes)
    from tawjih.nlu import politique

    notes = {m: 12 for m in politique.coefficients_fg()[fermee]}
    r = client.post("/api/score", json={"code": "10101", "section": fermee, "notes": notes})
    assert r.status_code == 409
    assert r.json()["details"]["types_bac_acceptes"] == ouvertes


def test_score_formule_illisible_refusee():
    r = client.post("/api/score", json={"code": "10377", "section": "mathematiques", "notes": {"MG": 12}})
    assert r.status_code == 409 and r.json()["erreur"] == "formule_a_verifier"


@pytest.mark.parametrize(
    "notes", [{"MG": 25}, {"MG": -1}, {"XYZ": 10}],
)
def test_notes_invalides(notes):
    r = client.post("/api/fg", json={"section": "lettres", "notes": notes})
    assert r.status_code == 422


def test_cors_front_local():
    r = client.options("/api/sante", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_catalogue_complet():
    r = client.get("/api/catalogue", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers.get("content-encoding") == "gzip"
    d = r.json()
    assert d["total"] == len(d["filieres"]) == 723
    f = next(x for x in d["filieres"] if x["code"] == "10101")
    assert (f["intitule"], f["diplome"], f["duree"]) == ("الإجازة في العربية", "Licence", 3)
    assert f["universite_fr"] and f["domaine_fr"]
    medecine = [x for x in d["filieres"] if x["diplome"] == "Doctorat en médecine"]
    assert len(medecine) == 4 and all("ـ" not in x["nom"] for x in medecine)


def test_scores_en_lot():
    r = client.post("/api/scores", json={"section": "lettres", "notes": LETTRES})
    assert r.status_code == 200
    d = r.json()
    assert d["fg"] == 116.0
    par_code = {x["code"]: x for x in d["resultats"]}
    assert par_code["10101"]["t"] == 129.0 and par_code["10101"]["position"] == "au-dessus"
    assert all(x["erreur"] in (None, "notes_manquantes", "formule_a_verifier") for x in d["resultats"])
    unitaire = client.post("/api/score", json={"code": "10101", "section": "lettres", "notes": LETTRES}).json()
    assert par_code["10101"]["ecarts"] == unitaire["ecarts"]


def test_scores_codes_choisis_et_erreurs_par_filiere():
    ouvertes = client.get("/api/filieres/10101").json()["types_bac"]
    fermee = next(s for s in ["sport", "sciences_techniques"] if s not in ouvertes)
    from tawjih.moteur.matieres import matieres_de_section

    notes = {m: 12 for m in ["MG", "TE", "M", "SP", "F", "Ang", "SB", "SpSport", "EP", "PH"] if m in matieres_de_section(fermee)}
    d = client.post("/api/scores", json={"section": fermee, "notes": notes, "codes": ["10101", "99999"]}).json()
    assert [x["erreur"] for x in d["resultats"]] == ["non_ouverte_a_la_section", "filiere_inconnue"]


def test_scores_fg_incomplet():
    r = client.post("/api/scores", json={"section": "lettres", "notes": {"MG": 12}})
    assert r.status_code == 422 and r.json()["erreur"] == "notes_manquantes"


def test_comparer_score_indique():
    d = client.post("/api/comparer", json={"code": "10101", "section": "lettres", "t": 98}).json()
    assert d["position"] == "certaines-annees"
    assert d["ecarts"]["2023"] == pytest.approx(2.3883)
    assert client.post("/api/comparer", json={"code": "10101", "section": "lettres", "t": 999}).status_code == 422


def test_notes_d_une_autre_section_refusees():
    """Une matière qui n'existe pas dans la section est refusée, jamais ignorée en silence."""
    r = client.post("/api/score", json={"code": "10101", "section": "mathematiques", "notes": {**LETTRES, "Ec": 12}})
    assert r.status_code == 422 and "Économie" in r.text
    r = client.post("/api/fg", json={"section": "lettres", "notes": {"Math": 12}})
    assert r.status_code == 422 and "matière inconnue" in r.text
