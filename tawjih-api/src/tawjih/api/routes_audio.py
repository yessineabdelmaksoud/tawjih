"""Transcription d'un extrait WAV, sans conservation de l'audio ou envoi automatique au chat."""

import io
import wave

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from tawjih import stt

routeur = APIRouter(prefix="/api", tags=["audio"])
MAX_OCTETS = 10 * 1024 * 1024
MAX_SECONDES = 60


class Transcription(BaseModel):
    text: str


def _erreur(statut: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=statut, content={"erreur": code, "message": message, "details": None})


@routeur.post("/transcriptions", response_model=Transcription)
async def transcrire(file: UploadFile = File(...)):
    try:
        audio = await file.read(MAX_OCTETS + 1)
    finally:
        await file.close()
    if len(audio) > MAX_OCTETS:
        return _erreur(413, "audio_trop_volumineux", "L’audio dépasse la limite de 10 Mo.")
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            if wav.getnframes() == 0 or wav.getnchannels() not in (1, 2) or wav.getsampwidth() != 2:
                raise ValueError
            if wav.getnframes() / wav.getframerate() > MAX_SECONDES:
                return _erreur(422, "audio_trop_long", "Utilise un extrait de 60 secondes maximum.")
            if len(wav.readframes(wav.getnframes())) != wav.getnframes() * wav.getnchannels() * wav.getsampwidth():
                raise ValueError
    except (wave.Error, EOFError, ValueError, ZeroDivisionError):
        return _erreur(422, "audio_invalide", "Choisis un fichier WAV PCM 16 bits contenant de l’audio.")
    try:
        return Transcription(text=await stt.transcrire(audio))
    except stt.ErreurSTT as e:
        return _erreur(e.statut, e.code, str(e))
