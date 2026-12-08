"""Contrats des services personnalisés : appels simulés, aucun secret ou audio réel envoyé."""

import io
import types
import wave

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from tawjih import llm, stt
from tawjih.api.app import app
from tawjih.api import routes_audio

client = TestClient(app)


@pytest.fixture
def wav():
    sortie = io.BytesIO()
    with wave.open(sortie, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"\0\0" * 1600)
    return sortie.getvalue()


@pytest.fixture
def serveur_stt(monkeypatch):
    monkeypatch.setenv("STT_API_KEY", "secret-test-stt")
    monkeypatch.setenv("STT_API_URL", "https://asr.example/transcriptions")
    monkeypatch.setenv("STT_MODEL", "omniasr")
    monkeypatch.setenv("STT_LANGUAGE", "ar")
    original = httpx.AsyncClient

    def installer(handler):
        def construire(**options):
            assert options["timeout"] == 120 and options["follow_redirects"] is False
            return original(**options, transport=httpx.MockTransport(handler))
        monkeypatch.setattr(stt.httpx, "AsyncClient", construire)

    return installer


@pytest.mark.parametrize("champ", ["text", "transcription"])
def test_transcription_multipart_et_texte_a_relire(wav, serveur_stt, champ):
    def traiter(requete):
        assert str(requete.url) == "https://asr.example/transcriptions"
        assert requete.headers["authorization"] == "Bearer secret-test-stt"
        corps = requete.read()
        assert wav in corps and b'filename="enregistrement.wav"' in corps
        assert b'name="model_name"' in corps and b"omniasr" in corps
        assert b'name="language"' in corps and b"\r\nar\r\n" in corps
        return httpx.Response(200, json={champ: "  ena bac math  "})

    serveur_stt(traiter)
    r = client.post("/api/transcriptions", files={"file": ("test.wav", wav, "audio/wav")})
    assert r.status_code == 200 and r.json() == {"text": "ena bac math"}


def test_cle_absente_aucun_appel_externe(wav, monkeypatch):
    monkeypatch.setattr(stt.httpx, "AsyncClient", lambda **_: pytest.fail("Aucun appel sans clé"))
    r = client.post("/api/transcriptions", files={"file": ("test.wav", wav)})
    assert r.status_code == 503 and r.json()["erreur"] == "stt_non_configure"


@pytest.mark.parametrize("statut,corps,code", [
    (401, {"detail": "secret-test-stt"}, "stt_authentification"),
    (403, {"detail": "secret-test-stt"}, "stt_authentification"),
    (500, {"detail": "secret-test-stt"}, "stt_indisponible"),
    (302, {}, "stt_indisponible"),
    (200, {"text": "  "}, "stt_aucune_parole"),
    (200, {"inconnu": "secret-test-stt"}, "stt_reponse_invalide"),
    (200, {"text": "a" * 4001}, "stt_texte_trop_long"),
])
def test_erreurs_amont_sans_fuite(wav, serveur_stt, statut, corps, code):
    serveur_stt(lambda _: httpx.Response(statut, json=corps))
    r = client.post("/api/transcriptions", files={"file": ("test.wav", wav)})
    assert r.json()["erreur"] == code and "secret-test-stt" not in r.text
    assert r.status_code == (422 if code in ("stt_aucune_parole", "stt_texte_trop_long") else 502)


def test_delai_transcription(wav, serveur_stt):
    def lent(requete):
        raise httpx.ReadTimeout("secret-test-stt", request=requete)
    serveur_stt(lent)
    r = client.post("/api/transcriptions", files={"file": ("test.wav", wav)})
    assert r.status_code == 504 and "secret-test-stt" not in r.text


def test_audio_invalide_non_transmis(serveur_stt):
    serveur_stt(lambda _: pytest.fail("Fichier invalide transmis"))
    r = client.post("/api/transcriptions", files={"file": ("test.wav", b"pas un WAV")})
    assert r.status_code == 422 and r.json()["erreur"] == "audio_invalide"


def test_limites_audio(wav, monkeypatch, serveur_stt):
    serveur_stt(lambda _: pytest.fail("Audio hors limites transmis"))
    monkeypatch.setattr(routes_audio, "MAX_SECONDES", 0.01)
    r = client.post("/api/transcriptions", files={"file": ("test.wav", wav)})
    assert r.status_code == 422 and r.json()["erreur"] == "audio_trop_long"
    monkeypatch.setattr(routes_audio, "MAX_OCTETS", 10)
    assert client.post("/api/transcriptions", files={"file": ("test.wav", wav)}).status_code == 413


@pytest.fixture
def qwen(monkeypatch):
    monkeypatch.setenv("LLM_API_BASE", "https://lambda-way.deslabcloud.com/")
    monkeypatch.setenv("LLM_MODEL", "Qwen/Qwen3.5-122B-A10B-GPTQ-Int4")
    monkeypatch.setenv("LLM_API_KEY", "secret-test-qwen")


def test_qwen_utilise_la_passerelle_existante(qwen, monkeypatch):
    class Sortie(BaseModel):
        ok: bool

    def completion(**options):
        assert options["model"] == "openai/Qwen/Qwen3.5-122B-A10B-GPTQ-Int4"
        assert options["api_base"] == "https://lambda-way.deslabcloud.com"
        assert options["api_key"] == "secret-test-qwen"
        assert options["response_format"] is Sortie
        assert "Sami" not in options["messages"][1]["content"]
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content='{"ok":true}'))])

    monkeypatch.setattr(llm, "_completion", completion)
    assert llm.disponible()
    assert llm.structure("sys", "ena esmi Sami", Sortie, tache="test_qwen").ok


def test_qwen_sans_cle_ne_part_pas_vers_openai(qwen, monkeypatch):
    monkeypatch.delenv("LLM_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "cle-d-un-autre-service")
    monkeypatch.setattr(llm, "_completion", lambda **_: pytest.fail("Aucun appel sans la clé dédiée"))
    assert not llm.disponible()
    assert llm.structure("sys", "salut", BaseModel, tache="test_sans_cle") is None


def test_modele_historique_reste_prioritaire(qwen, monkeypatch):
    monkeypatch.setenv("TAWJIH_LLM_MODELE", "gemini/principal")
    assert llm.modele() == "gemini/principal" and llm._options(llm.modele()) == {}


def test_sante_ne_divulgue_pas_les_secrets(qwen, serveur_stt):
    j = client.get("/api/sante")
    assert j.json()["stt_disponible"] is True and j.json()["llm_disponible"] is True
    assert "secret-test" not in j.text and "LLM_API_KEY" not in j.text and "STT_API_KEY" not in j.text
