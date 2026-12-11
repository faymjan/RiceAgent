from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.schemas.speech import SpeechDialect, SpeechMode, SpeechTranscribeResponse


SUPPORTED_AUDIO_EXTS = {".webm", ".wav", ".mp3", ".m4a"}
MOCK_TRANSCRIPTION_TEXT = "这是语音识别测试文本"


def _normalized_ext(filename: str | None) -> str:
    return Path(filename or "").suffix.lower()


def _max_bytes() -> int:
    return int(settings.speech_upload_max_mb * 1024 * 1024)


def _xunfei_ready() -> bool:
    return bool(settings.xunfei_app_id and settings.xunfei_api_key and settings.xunfei_api_secret)


def _provider_name() -> str:
    provider = (settings.speech_provider or "mock").strip().lower()
    if provider == "xunfei" and _xunfei_ready():
        return "xunfei"
    return "mock"


async def transcribe_audio(
    audio: UploadFile,
    *,
    speech_mode: SpeechMode = "auto",
    dialect: SpeechDialect = "default",
    language: str = "zh-CN",
) -> SpeechTranscribeResponse:
    ext = _normalized_ext(audio.filename)
    if ext not in SUPPORTED_AUDIO_EXTS:
        raise HTTPException(
            status_code=400,
            detail="unsupported audio file type; supported extensions: webm, wav, mp3, m4a",
        )

    content = await audio.read()
    if len(content) > _max_bytes():
        raise HTTPException(
            status_code=413,
            detail=f"audio file exceeds {settings.speech_upload_max_mb}MB limit",
        )

    warnings: list[str] = []
    requested_provider = (settings.speech_provider or "mock").strip().lower()
    provider = _provider_name()
    if requested_provider == "xunfei" and provider == "mock":
        warnings.append("xunfei_credentials_missing_using_mock_provider")
    elif provider == "xunfei":
        warnings.append("xunfei_provider_adapter_reserved_mock_transcription_returned")

    return SpeechTranscribeResponse(
        text=MOCK_TRANSCRIPTION_TEXT,
        provider=provider,
        speech_mode=speech_mode,
        dialect=dialect,
        language=language or "zh-CN",
        confidence=None,
        warnings=warnings,
    )
