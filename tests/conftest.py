"""Les tests ne touchent jamais au réseau : le LLM configuré dans .env est retiré ; un test qui veut un LLM met un faux."""

import pytest


@pytest.fixture(autouse=True)
def _sans_llm_reel(monkeypatch):
    monkeypatch.delenv("TAWJIH_LLM_MODELE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_SECOURS", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_PAR_MINUTE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_DANS_API", raising=False)
    monkeypatch.delenv("TAWJIH_DEMO_FICTIF", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_FOURNISSEUR_VALIDE", raising=False)
    monkeypatch.delenv("TAWJIH_LLM_SECOURS_EXPERIMENTAL", raising=False)
