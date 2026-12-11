from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


SpeechMode = Literal["auto", "mandarin", "dialect"]
SpeechDialect = Literal["default", "jiangsu", "shanghai", "sichuan", "cantonese", "other"]


class SpeechTranscribeResponse(BaseModel):
    text: str
    provider: str = "mock"
    speech_mode: SpeechMode = "auto"
    dialect: SpeechDialect = "default"
    language: str = "zh-CN"
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
