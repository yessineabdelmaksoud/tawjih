"""Client OmniASR : audio WAV en mémoire, clé Bearer exclusivement côté serveur."""

from __future__ import annotations

import os

import httpx

from .config import charger_env

charger_env()
URL_DEFAUT = "https://lambda-way.deslabcloud.com/omniasr/transcriptions"


class ErreurSTT(Exception):
    def __init__(self, statut: int, code: str, message: str):
        super().__init__(message)
        self.statut, self.code = statut, code


def disponible() -> bool:
    return bool(os.environ.get("STT_API_KEY", "").strip())


async def transcrire(audio: bytes) -> str:
    if not disponible():
        raise ErreurSTT(503, "stt_non_configure", "La saisie vocale n’est pas encore configurée.")
    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=False) as client:
            reponse = await client.post(
                os.environ.get("STT_API_URL") or URL_DEFAUT,
                headers={"Authorization": f"Bearer {os.environ['STT_API_KEY'].strip()}"},
                files={"file": ("enregistrement.wav", audio, "audio/wav")},
                data={"model_name": os.environ.get("STT_MODEL") or "omniasr",
                      "language": os.environ.get("STT_LANGUAGE") or "ar"},
            )
    except httpx.TimeoutException:
        raise ErreurSTT(504, "stt_delai", "La transcription a pris trop de temps. Réessaie avec un extrait plus court.") from None
    except httpx.RequestError:
        raise ErreurSTT(502, "stt_indisponible", "Le service de transcription ne répond pas. Réessaie dans un instant.") from None
    if reponse.status_code in (401, 403):
        raise ErreurSTT(502, "stt_authentification", "Le service de transcription a refusé l’authentification.")
    if not reponse.is_success:
        raise ErreurSTT(502, "stt_indisponible", "Le service de transcription n’a pas pu traiter cet audio.")
    try:
        corps = reponse.json()
    except ValueError:
        raise ErreurSTT(502, "stt_reponse_invalide", "Le service de transcription a renvoyé une réponse illisible.") from None
    # OmniASR et les passerelles ASR utilisent ces deux noms pour le texte reconnu.
    texte = next((corps.get(k) for k in ("text", "transcription") if isinstance(corps.get(k), str)), None) if isinstance(corps, dict) else None
    if texte is None:
        raise ErreurSTT(502, "stt_reponse_invalide", "Le service de transcription n’a pas renvoyé de texte.")
    if not texte.strip():
        raise ErreurSTT(422, "stt_aucune_parole", "Aucune parole reconnue. Réessaie en parlant plus près du micro.")
    if len(texte.strip()) > 4000:
        raise ErreurSTT(422, "stt_texte_trop_long", "La transcription est trop longue. Utilise un extrait plus court.")
    return texte.strip()
