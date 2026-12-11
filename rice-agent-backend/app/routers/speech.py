from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.schemas.speech import SpeechDialect, SpeechMode, SpeechTranscribeResponse
from app.services import speech_transcription_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context


router = APIRouter()


@router.post("/speech/transcribe", response_model=SpeechTranscribeResponse)
async def transcribe_speech(
    audio: UploadFile = File(...),
    speech_mode: SpeechMode = Form("auto"),
    dialect: SpeechDialect = Form("default"),
    language: str = Form("zh-CN"),
    _current_user: CurrentUserContext = Depends(get_current_user_context),
) -> SpeechTranscribeResponse:
    return await speech_transcription_service.transcribe_audio(
        audio,
        speech_mode=speech_mode,
        dialect=dialect,
        language=language,
    )
