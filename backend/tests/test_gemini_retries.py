from types import SimpleNamespace

import pytest

from app.core.config import get_settings
from app.services.gemini.client import (
    AIServiceError,
    AIServiceTransientError,
    generate_mcq_quiz,
)


def _valid_quiz_json() -> str:
    return (
        '{"title":"AVL Quiz","questions":['
        '{"question_text":"What is the maximum height balance factor of an AVL node?",'
        '"options":["1","2","3","4"],"correct_option_index":0,'
        '"explanation":"AVL balance factor must be in {-1, 0, +1}.","concept_tag":"Balance Factor"}'
        "]}"
    )


def test_gemini_retries_transient_503_without_switching_models(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-for-mocked-client")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 3)
    monkeypatch.setattr(settings, "GEMINI_RETRY_BASE_DELAY", 0.0)

    seen_models = []
    calls = {"count": 0}

    class _MockModels:
        def generate_content(self, *, model, contents, config):
            seen_models.append(model)
            calls["count"] += 1
            if calls["count"] < 2:
                raise RuntimeError(
                    "503 UNAVAILABLE. This model is currently experiencing high demand."
                )
            return SimpleNamespace(text=_valid_quiz_json())

    monkeypatch.setattr(
        "app.services.gemini.client._get_client",
        lambda: SimpleNamespace(models=_MockModels()),
    )

    quiz = generate_mcq_quiz(
        topic_title="AVL Trees",
        subject_name="DSA",
        difficulty="easy",
        num_questions=1,
    )
    assert calls["count"] == 2
    assert seen_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]
    assert len(quiz.questions) == 1


def test_gemini_stops_after_max_retries_and_reports_transient_503(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-for-mocked-client")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 3)
    monkeypatch.setattr(settings, "GEMINI_RETRY_BASE_DELAY", 0.0)

    seen_models = []

    class _Always503Models:
        def generate_content(self, *, model, contents, config):
            seen_models.append(model)
            raise RuntimeError("503 UNAVAILABLE. High demand.")

    monkeypatch.setattr(
        "app.services.gemini.client._get_client",
        lambda: SimpleNamespace(models=_Always503Models()),
    )

    with pytest.raises(AIServiceTransientError) as exc_info:
        generate_mcq_quiz(
            topic_title="AVL Trees",
            subject_name="DSA",
            difficulty="easy",
            num_questions=1,
        )
    assert len(seen_models) == 3
    assert all(m == "gemini-3.5-flash-lite" for m in seen_models)
    assert "gemini-3.5-flash-lite" in str(exc_info.value)
    assert "without switching models" in str(exc_info.value)


def test_gemini_does_not_retry_non_transient_400_errors(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-for-mocked-client")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 3)
    monkeypatch.setattr(settings, "GEMINI_RETRY_BASE_DELAY", 0.0)

    calls = {"count": 0}

    class _BadRequestModels:
        def generate_content(self, *, model, contents, config):
            calls["count"] += 1
            raise ValueError("400 INVALID_ARGUMENT: malformed request")

    monkeypatch.setattr(
        "app.services.gemini.client._get_client",
        lambda: SimpleNamespace(models=_BadRequestModels()),
    )

    with pytest.raises(AIServiceError) as exc_info:
        generate_mcq_quiz(
            topic_title="AVL Trees",
            subject_name="DSA",
            difficulty="easy",
            num_questions=1,
        )
    assert not isinstance(exc_info.value, AIServiceTransientError)
    assert calls["count"] == 1
