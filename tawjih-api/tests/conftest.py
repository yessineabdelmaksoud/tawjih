"""Les tests ne touchent jamais au réseau : le LLM configuré dans .env est retiré ; un test qui veut un LLM met un faux."""

import pytest


@pytest.fixture(autouse=True)
def _sans_llm_reel(monkeypatch):
    from tawjih import llm

    def appel_interdit(**kwargs):
        raise AssertionError("Les tests doivent simuler les appels LLM, sans utiliser les clés du .env.")

    monkeypatch.setattr(llm, "_completion", appel_interdit)
    for cle in ("LLM_API_BASE", "LLM_API_KEY", "LLM_MODEL", "STT_API_KEY", "STT_API_URL", "STT_MODEL", "STT_LANGUAGE", "TAWJIH_MEMOIRE"):
        monkeypatch.delenv(cle, raising=False)
    monkeypatch.delenv("TAWJIH_LLM_MODELE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_SECOURS", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_PAR_MINUTE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_DANS_API", raising=False)
    monkeypatch.delenv("TAWJIH_DEMO_FICTIF", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_FOURNISSEUR_VALIDE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_SECOURS_EXPERIMENTAL", raising=False)
