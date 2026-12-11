from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


client = TestClient(app)


def _upload_audio(
    filename: str = "voice.webm",
    content: bytes = b"fake-webm-audio",
    content_type: str = "audio/webm",
    data: dict[str, str] | None = None,
):
    return client.post(
        "/api/speech/transcribe",
        data=data or {},
        files={"audio": (filename, content, content_type)},
    )


def test_mock_provider_transcribes_audio(monkeypatch):
    monkeypatch.setattr(settings, "speech_provider", "mock")
    monkeypatch.setattr(settings, "speech_upload_max_mb", 20)

    response = _upload_audio()

    assert response.status_code == 200, response.text
    data = response.json()
    assert data == {
        "text": "这是语音识别测试文本",
        "provider": "mock",
        "speech_mode": "auto",
        "dialect": "default",
        "language": "zh-CN",
        "confidence": None,
        "warnings": [],
    }


def test_speech_mode_and_dialect_are_passed_through(monkeypatch):
    monkeypatch.setattr(settings, "speech_provider", "mock")
    monkeypatch.setattr(settings, "speech_upload_max_mb", 20)

    response = _upload_audio(
        filename="dialect.wav",
        content_type="audio/wav",
        data={"speech_mode": "dialect", "dialect": "jiangsu", "language": "zh-CN"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["speech_mode"] == "dialect"
    assert data["dialect"] == "jiangsu"
    assert data["language"] == "zh-CN"


def test_missing_audio_returns_validation_error():
    response = client.post(
        "/api/speech/transcribe",
        data={"speech_mode": "auto"},
    )

    assert response.status_code == 422


def test_unsupported_extension_returns_400(monkeypatch):
    monkeypatch.setattr(settings, "speech_upload_max_mb", 20)

    response = _upload_audio(
        filename="voice.txt",
        content=b"not audio",
        content_type="text/plain",
    )

    assert response.status_code == 400
    assert "unsupported audio file type" in response.json()["detail"]


def test_too_large_audio_returns_413(monkeypatch):
    monkeypatch.setattr(settings, "speech_upload_max_mb", 0)

    response = _upload_audio(content=b"x")

    assert response.status_code == 413
    assert "exceeds 0MB limit" in response.json()["detail"]
