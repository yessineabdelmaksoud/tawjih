"""P1 : schéma v2 rétrocompatible, notation v2, test final scellé (empreinte, jalons, registre)."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from tawjih_eval import final, noter
from tawjih_eval.schema import Attendu, Cas

BASE = {"id": "fr-f001", "langue": "fr", "split": "test", "message": "je n'aime pas la médecine, l'info ça me plaît ?",
        "attendu": {"intention": "info_filiere", "sujets": ["medecine", "informatique"]}}


def cas(**attendu) -> dict:
    return {**BASE, "version_schema": 2, "attendu": {**BASE["attendu"], **attendu}}


def test_un_cas_v1_reste_valide():
    c = Cas.model_validate(BASE)
    assert c.version_schema == 1 and c.attendu.toutes_intentions() == {"info_filiere"}


def test_intentions_contient_la_principale():
    with pytest.raises(ValidationError):
        Attendu.model_validate({"intention": "comparaison", "intentions": ["info_filiere", "calcul_score"]})
    a = Attendu.model_validate({"intention": "calcul_score", "intentions": ["calcul_score", "question_admission"]})
    assert a.toutes_intentions() == {"calcul_score", "question_admission"}


def test_ambigu_va_avec_options():
    with pytest.raises(ValidationError):
        Attendu.model_validate({"intention": "info_filiere", "ambigu": True, "options": ["x"]})
    with pytest.raises(ValidationError):
        Attendu.model_validate({"intention": "info_filiere", "options": ["x", "y"]})


def test_notation_v2_seulement_sur_les_cas_v2():
    c1, c2 = Cas.model_validate(BASE), Cas.model_validate(cas(preferences=[{"sujet": "medecine", "polarite": "negative"}]))
    p = {"intention": "info_filiere", "sujets": ["medecine", "informatique"]}
    assert "preferences" not in noter.comparer(c1, p)
    assert noter.comparer(c2, p)["preferences"] is False
    assert noter.comparer(c2, {**p, "preferences": [{"sujet": "medecine", "polarite": "negative"}]})["preferences"]


@pytest.fixture
def scelle(tmp_path, monkeypatch):
    f = tmp_path / "test-final" / "cas.jsonl"
    f.parent.mkdir()
    f.write_text(json.dumps(cas(), ensure_ascii=False) + "\n", encoding="utf-8")
    monkeypatch.setenv("TAWJIH_TEST_FINAL", str(f))
    monkeypatch.setattr(final, "SCEAU", tmp_path / "sceau.json")
    monkeypatch.setattr(final, "REGISTRE", tmp_path / "registre.jsonl")
    assert final.main(["sceller"]) == 0
    return f


def test_sceller_une_seule_fois(scelle):
    assert final.main(["sceller"]) == 1
    assert final.main(["sceller", "--remplacer"]) == 1  # motif obligatoire


def test_jalon_hors_liste_refuse(scelle):
    assert final.main(["passer", "--jalon", "P2", "--systeme", "regles", "--mode", "regles"]) == 1
    assert final.passages() == []


def test_un_passage_par_jalon_et_systeme(scelle):
    assert final.main(["passer", "--jalon", "P3", "--systeme", "regles", "--mode", "regles"]) == 0
    assert final.main(["passer", "--jalon", "P3", "--systeme", "regles", "--mode", "regles"]) == 1
    (p,) = final.passages()
    assert p["jalon"] == "P3" and p["mesures"]["n"] == 1 and "message" not in json.dumps(p)


def test_fichier_modifie_rien_ne_passe(scelle):
    scelle.write_text(scelle.read_text() + json.dumps({**cas(), "id": "fr-f002"}) + "\n")
    assert final.main(["passer", "--jalon", "P3", "--systeme", "regles", "--mode", "regles"]) == 1
    assert final.passages() == []
