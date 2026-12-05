"""Chaîne de modèles : bascule sur le secours (GLM) quand le principal échoue ou a épuisé son quota."""

import types

import pytest
from pydantic import BaseModel

from tawjih import llm


class S(BaseModel):
    ok: bool


class Quota(Exception):
    status_code = 429


def rep(contenu='{"ok": true}', modele="x"):
    msg = types.SimpleNamespace(content=contenu)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)], usage=None, model=modele)


@pytest.fixture
def chaine(monkeypatch):
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "gemini/principal")
    monkeypatch.setenv("TAWJIH_LLM_SECOURS", "gemini/second,zai/glm-4.5-flash")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("ZAI_API_KEY", "test")
    monkeypatch.setenv("TAWJIH_LLM_PAR_MINUTE", "0")
    monkeypatch.setenv("TAWJIH_LLM_SECOURS_EXPERIMENTAL", "1")
    monkeypatch.setattr(llm, "_pause", {})
    appels = []
    return appels


def test_bascule_sur_glm_quand_gemini_a_epuise_son_quota(monkeypatch, chaine):
    def faux(**kw):
        chaine.append(kw["model"])
        if kw["model"].startswith("gemini/"):
            raise Quota("Quota exceeded for metric GenerateRequestsPerDay")
        assert kw["extra_body"] == {"thinking": {"type": "disabled"}}  # GLM sans « réflexion » : ~1 s
        return rep()

    monkeypatch.setattr(llm, "_completion", faux)
    assert llm.structure("sys", "salut", S, tache="t_secours").ok
    assert chaine == ["gemini/principal", "gemini/second", "zai/glm-4.5-flash"]
    # Les deux Gemini sont en pause : l'appel suivant va directement à GLM.
    chaine.clear()
    assert llm.structure("sys", "salut", S, tache="t_secours").ok
    assert chaine == ["zai/glm-4.5-flash"]
    c = llm.MESURES.par_tache["t_secours"]
    assert c.par_modele["zai/glm-4.5-flash"] == 2 and c.sautes == 2


def test_quota_du_jour_met_en_pause_une_heure(monkeypatch, chaine):
    monkeypatch.setattr(llm, "_completion", lambda **kw: (_ for _ in ()).throw(Quota("GenerateRequestsPerDay")))
    assert llm.structure("sys", "salut", S, tache="t") is None
    restant = llm._pause["gemini/principal"] - llm.time.monotonic()
    assert 3500 < restant <= 3600


def test_pas_de_bascule_sur_reponse_hors_schema(monkeypatch, chaine):
    def faux(**kw):
        chaine.append(kw["model"])
        return rep('{"pas": "ok"}')

    monkeypatch.setattr(llm, "_completion", faux)
    assert llm.structure("sys", "salut", S, tache="t") is None
    assert chaine == ["gemini/principal"]


def test_secours_sans_cle_est_saute(monkeypatch, chaine):
    monkeypatch.delenv("ZAI_API_KEY")

    def faux(**kw):
        chaine.append(kw["model"])
        raise Quota("x")

    monkeypatch.setattr(llm, "_completion", faux)
    assert llm.structure("sys", "salut", S, tache="t") is None
    assert "zai/glm-4.5-flash" not in chaine


def test_disponible_si_un_modele_de_la_chaine_a_sa_cle(monkeypatch, chaine):
    monkeypatch.delenv("GEMINI_API_KEY")
    assert llm.disponible()  # GLM a sa clé
    monkeypatch.delenv("ZAI_API_KEY")
    assert not llm.disponible()


def test_glm_hors_de_la_bascule_par_defaut(monkeypatch, chaine):
    monkeypatch.delenv("TAWJIH_LLM_SECOURS_EXPERIMENTAL")
    assert llm.chaine() == ["gemini/principal", "gemini/second"]
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "zai/glm-4.5-flash")  # choisi exprès comme principal : permis
    assert llm.chaine()[0] == "zai/glm-4.5-flash"
