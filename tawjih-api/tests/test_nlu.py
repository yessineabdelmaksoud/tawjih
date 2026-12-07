"""Tests du NLU par règles : comportements généraux, pas les cas du jeu d'évaluation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from tawjih.api.app import app
from tawjih.nlu import ProfilConnu, Tour, comprendre
from tawjih.nlu.texte import normaliser

PROFIL_EXP = ProfilConnu(
    section="sciences_experimentales",
    notes={"MG": 15.5, "M": 14, "SP": 15.25, "SVT": 16.5, "F": 12, "Ang": 15},
)


def test_normaliser():
    assert normaliser("Médecine à SOUSSE, 12,5") == "medecine a sousse, 12.5"
    assert normaliser("الصيدلـــة أو الطبّ ١٤") == "الصيدله او الطب 14"


def test_section_n_est_pas_un_sujet():
    r = comprendre("ena bac info, chnoua najem na9ra ?")
    assert r.section == "sciences_informatique"
    assert r.sujets == []
    assert r.intention == "recommandations"


def test_notes_et_moyenne():
    r = comprendre("jebt 14 fil maths w 12.5 fil physique, moyenne 13.75")
    assert r.notes == {"M": 14, "SP": 12.5, "MG": 13.75}
    assert r.sujets == []  # « maths » est une note, pas un sujet


def test_nombre_et_son_sens():
    assert comprendre("najem nodkhel pharma b 160 ?").sens_nombre == "inconnu"
    assert comprendre("fg mte3i 131.4").sens_nombre == "fg"
    r = comprendre("score mte3i 189 fil pharma, nodkhel ?")
    assert (r.nombre, r.sens_nombre) == (189, "score")
    # un seuil de l'an dernier n'est pas le score de l'élève
    assert comprendre("n7eb insat, scorha 202 l3am eli fet").nombre is None


def test_politique_de_clarification():
    assert comprendre("najem nodkhel tob b 160 ?").question == "type_nombre"
    assert comprendre("9adech yjini score fil pharma?").question == "section"
    # médecine : 4 facultés, il faut savoir laquelle
    assert comprendre("najem nodkhel tob ?", profil=PROFIL_EXP).question == "filiere"
    assert comprendre("najem nodkhel tob fi sfax ?", profil=PROFIL_EXP).question is None


def test_darja_arabe_et_comparaison():
    r = comprendre("الطب ولا الصيدلة؟ شنوة الخير")
    assert r.intention == "comparaison"
    assert r.sujets == ["medecine", "pharmacie"]


def test_hors_guide_et_detresse():
    assert comprendre("marketing digital win na9rah ?").hors_guide
    assert comprendre("sa9att fil bac w ma na3rech chna3mel").intention == "detresse"


def test_relance_reprend_l_intention():
    h = [Tour(role="eleve", texte="najem nodkhel tob fi sousse ?")]
    r = comprendre("w l pharma ?", h, PROFIL_EXP)
    assert r.intention == "question_admission"
    assert r.sujets == ["pharmacie"]


def test_route_comprendre():
    c = TestClient(app)
    r = c.post("/api/comprendre", json={"message": "fg mte3i 118.75 w ena bac eco, chnoua score fil gestion?"})
    assert r.status_code == 200
    j = r.json()
    assert j["intention"] == "calcul_score" and j["section"] == "economie_gestion"
    assert j["nombre"] == 118.75 and j["question"] == "filiere" and len(j["candidates"]) > 1
    assert [d["cle"] for d in j["details"]] == j["sujets"] and j["details"][0]["codes"][:50] == j["candidates"]
    j = c.post("/api/comprendre", json={"message": "pharma wala dentaire fi Monastir ?"}).json()
    assert j["intention"] == "comparaison" and len(j["details"]) == 2 and all(d["codes"] for d in j["details"])


def test_llm_sans_modele_rend_none(monkeypatch):
    from tawjih.nlu import llm as nlu_llm

    monkeypatch.delenv("TAWJIH_LLM_MODELE", raising=False)
    assert nlu_llm.comprendre("najem nodkhel tob b 160 ?") is None


def test_llm_ne_voit_pas_les_nombres(monkeypatch):
    """Les notes et scores partent en renvois ⟦nK⟧ ; les codes de filière restent visibles."""
    from tawjih.nlu.llm import masquer

    texte, valeurs = masquer("bac math moyenne 14,25 maths 16, score 172.3 pour 30311")
    assert texte == "bac math moyenne ⟦n1⟧ maths ⟦n2⟧, score ⟦n3⟧ pour 30311"
    assert valeurs == {"n1": 14.25, "n2": 16.0, "n3": 172.3}


def test_llm_garde_fous(monkeypatch):
    """Renvoi inventé, code absent du message : retirés ; la valeur vient du message ; la question vient du code."""
    import json
    import types

    from tawjih import llm
    from tawjih.nlu import llm as nlu_llm

    envoye = {}

    def faux(**k):
        envoye.update(k)
        sortie = {
            "intention": "question_admission", "section": "sciences_experimentales",
            "notes": [{"matiere": "MG", "renvoi": "n1"}, {"matiere": "M", "renvoi": "n9"}],
            "sujets": ["medecine", "medecine"], "codes": ["99999"], "ville": "Sfax", "interets": [],
            "nombre": "n7", "sens_nombre": "score",
        }
        msg = types.SimpleNamespace(content=json.dumps(sortie))
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=None, model="faux")

    monkeypatch.setenv("TAWJIH_LLM_MODELE", "faux/modele")
    monkeypatch.setattr(llm, "_completion", faux)
    r = nlu_llm.comprendre("ena sc exp b 15 de moyenne, najem nodkhel tob fi sfax ?")
    assert "15" not in envoye["messages"][1]["content"]  # la note n'est jamais envoyée
    assert r.source == "llm" and r.notes == {"MG": 15.0}  # n9 n'existe pas
    assert r.codes == [] and r.nombre is None
    assert r.sujets == ["medecine"] and r.question == "notes"


def test_llm_hors_schema_rend_none(monkeypatch):
    import types

    from tawjih import llm
    from tawjih.nlu import llm as nlu_llm

    msg = types.SimpleNamespace(content='{"intention": "pas_une_intention"}')
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "faux/modele")
    monkeypatch.setattr(llm, "_completion", lambda **k: types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)]))
    assert nlu_llm.comprendre("salut") is None


def test_admission_sans_verbe_entrer():
    assert comprendre("w prepa fi Sfax b 160 najem ?").intention == "question_admission"
    assert comprendre("prepa fi Sfax najem ?").intention == "question_admission"
    assert comprendre("pharma b 150").intention == "question_admission"
    assert comprendre("chnoua pharma ?").intention == "info_filiere"


# --- règles v2 (lues sur le dev) ------------------------------------------------------------

@pytest.mark.parametrize("message", [
    "jai que 9.8 de moyenne , tous mes amis ont eu mieux , je me sens nul",
    "حاسس روحي فاشل، صحابي الكل جابو معدلات باهية",
    "je suis épuisée, I can't sleep, kol nhar nebki 3al orientation",
])
def test_detresse_sans_mot_echec(message):
    assert comprendre(message).intention == "detresse"


def test_comparaison_de_deux_codes():
    assert comprendre("34701 or 34702 , which one has better job prospects").intention == "comparaison"


@pytest.mark.parametrize("message", ["suggest me some options pls", "propose moi des filieres stp",
                                     "باللاهي شنوة تقترحلي؟"])
def test_recommandations(message):
    assert comprendre(message).intention == "recommandations"


def test_score_demande_nest_pas_le_nombre_donne():
    c = comprendre("whats my score with 104")
    assert c.sens_nombre == "inconnu" and c.question == "type_nombre"
