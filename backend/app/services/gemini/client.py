import json
import logging
import random
import time
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class AIServiceUnavailableError(RuntimeError):
    """Raised when Gemini API is not configured."""


class AIServiceError(RuntimeError):
    """Raised when Gemini API fails or returns invalid output."""


class AIServiceTransientError(AIServiceError):
    """Raised when Gemini API remains temporarily unavailable (e.g. 503/429) after bounded retries."""


class GeneratedMCQSchema(BaseModel):
    question_text: str = Field(min_length=8)
    options: List[str] = Field(min_length=4, max_length=4)
    correct_option_index: int = Field(ge=0, le=3)
    explanation: str = Field(min_length=8)
    concept_tag: str = Field(min_length=2)


class GeneratedQuizPayload(BaseModel):
    title: str
    questions: List[GeneratedMCQSchema]


def _get_client() -> genai.Client:
    settings = get_settings()
    if not settings.is_gemini_configured:
        raise AIServiceUnavailableError(
            "Google Gemini API key is not configured on the backend. "
            "Set GEMINI_API_KEY in backend/.env to enable AI features."
        )
    return genai.Client(api_key=settings.GEMINI_API_KEY)


def _is_transient_gemini_error(exc: Exception) -> bool:
    """Return True only for temporary capacity/rate/network errors safe to retry."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if status_code in (429, 500, 502, 503, 504):
        return True
    msg = str(exc).upper()
    return any(
        marker in msg
        for marker in (
            "503",
            "429",
            "UNAVAILABLE",
            "RESOURCE_EXHAUSTED",
            "HIGH DEMAND",
            "OVERLOADED",
            "TEMPORARILY",
        )
    )


def _generate_content_with_retry(
    client: genai.Client,
    *,
    contents: Any,
    config: types.GenerateContentConfig,
    operation_name: str,
) -> Any:
    """
    Call Gemini generate_content using ONLY settings.GEMINI_MODEL with bounded
    exponential-backoff retries on transient 503/429 errors. Never switches models.
    """
    settings = get_settings()
    model_id = settings.GEMINI_MODEL
    max_attempts = max(1, min(5, int(settings.GEMINI_MAX_RETRIES)))
    base_delay = max(0.0, float(settings.GEMINI_RETRY_BASE_DELAY))

    last_exc: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            return client.models.generate_content(
                model=model_id,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            last_exc = exc
            if not _is_transient_gemini_error(exc) or attempt >= max_attempts:
                break
            delay = base_delay * (2 ** (attempt - 1))
            if base_delay > 0:
                delay += random.uniform(0.0, 0.35)
            logger.warning(
                "Transient Gemini error during %s (model=%s, attempt %d/%d): %s. Retrying in %.2fs...",
                operation_name,
                model_id,
                attempt,
                max_attempts,
                exc,
                delay,
            )
            if delay > 0:
                time.sleep(delay)

    assert last_exc is not None
    if _is_transient_gemini_error(last_exc):
        logger.error(
            "Gemini %s failed after %d attempts on model=%s: %s",
            operation_name,
            max_attempts,
            model_id,
            last_exc,
        )
        raise AIServiceTransientError(
            f"Google Gemini model '{model_id}' is temporarily experiencing high demand "
            f"(retried {max_attempts} times without switching models). Please try again in a few seconds."
        ) from last_exc

    logger.exception("Gemini %s failed on model=%s: %s", operation_name, model_id, last_exc)
    raise AIServiceError(f"AI {operation_name} failed on model '{model_id}': {last_exc}") from last_exc


def generate_mcq_quiz(
    topic_title: str,
    subject_name: str,
    difficulty: str,
    num_questions: int,
    topic_description: Optional[str] = None,
    context_excerpts: Optional[List[str]] = None,
    focus_concepts: Optional[List[str]] = None,
) -> GeneratedQuizPayload:
    """Generate structured multiple-choice questions using Google Gen AI SDK."""
    client = _get_client()

    context_block = ""
    if context_excerpts:
        joined = "\n\n---\n\n".join(context_excerpts[:6])
        context_block = f"\n\nGrounding study material excerpts:\n{joined[:7000]}"

    focus_block = ""
    if focus_concepts:
        focus_block = (
            f"\nFocus especially on these weak/requested concepts: {', '.join(focus_concepts)}."
        )

    prompt = (
        f"You are an expert university engineering professor creating a {difficulty}-level "
        f"assessment for the subject '{subject_name}', topic '{topic_title}'.\n"
        f"Topic context: {topic_description or 'Standard undergraduate/graduate engineering syllabus.'}"
        f"{focus_block}{context_block}\n\n"
        f"Generate exactly {num_questions} distinct, rigorous multiple-choice questions.\n"
        "Requirements:\n"
        "- Each question must have exactly 4 plausible, clear answer options.\n"
        "- Provide correct_option_index (0-3) and a concise, educational explanation.\n"
        "- Provide a short concept_tag (2-4 words) naming the sub-concept tested.\n"
        "- Do not repeat questions or include 'All of the above' / 'None of the above' unless mathematically necessary."
    )

    response = _generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.4,
            response_mime_type="application/json",
            response_schema=GeneratedQuizPayload,
        ),
        operation_name="quiz generation",
    )

    try:
        raw_text = response.text or ""
        parsed = GeneratedQuizPayload.model_validate(json.loads(raw_text))
        if len(parsed.questions) > num_questions:
            parsed.questions = parsed.questions[:num_questions]
        if not parsed.questions:
            raise AIServiceError("Gemini returned an empty quiz.")
        return parsed
    except AIServiceError:
        raise
    except Exception as exc:
        logger.exception("Failed to parse Gemini quiz JSON: %s", exc)
        raise AIServiceError(f"AI quiz generation returned invalid structured output: {exc}") from exc


def generate_tutor_response(
    user_prompt: str,
    mode: str,
    history: List[Dict[str, str]],
    student_context: str = "",
    document_context: str = "",
) -> str:
    """Generate a personalized AI tutor reply using Gemini with student & PDF context."""
    client = _get_client()

    mode_instructions = {
        "explain": "Give a clear, structured conceptual explanation with intuition, mathematical/technical precision, and a concrete example.",
        "ask": "Answer the student's academic question directly, step-by-step, checking for common engineering misconceptions.",
        "summary": "Produce a clean, scannable study summary with key definitions, formulas/principles, and takeaways.",
        "practice": "Provide 2-3 targeted practice problems with hints and step-by-step solutions.",
        "mistake_review": "Diagnose why the student's mistake happened, clarify the underlying concept, and show the correct reasoning.",
        "study_plan": "Provide an actionable, prioritized study and spaced-repetition strategy grounded in their weak and high-risk topics.",
    }

    system_instruction = (
        "You are SmartLearn AI Tutor, a knowledgeable and supportive engineering educator. "
        "Be accurate, structured, concise, and practical. Use markdown headings and bullet points where helpful. "
        f"Current mode ({mode}): {mode_instructions.get(mode, mode_instructions['ask'])}\n"
    )
    if student_context:
        system_instruction += f"\nStudent Learning Context:\n{student_context}\n"
    if document_context:
        system_instruction += (
            "\nRetrieved Study Material Context (cite page numbers when referencing):\n"
            f"{document_context}\n"
        )

    formatted_contents: List[types.Content] = []
    for msg in history[-10:]:
        role = "model" if msg.get("role") == "assistant" else "user"
        formatted_contents.append(
            types.Content(role=role, parts=[types.Part.from_text(text=msg.get("content", ""))])
        )
    formatted_contents.append(
        types.Content(role="user", parts=[types.Part.from_text(text=user_prompt)])
    )

    response = _generate_content_with_retry(
        client,
        contents=formatted_contents,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=0.5,
        ),
        operation_name="tutor request",
    )
    text = (response.text or "").strip()
    if not text:
        raise AIServiceError("Gemini returned an empty response.")
    return text


def generate_document_summaries(
    title: str,
    page_excerpts: List[Dict[str, object]],
) -> tuple[str, str]:
    """Generate an overall document summary and chapter/section-wise summary from PDF pages."""
    client = _get_client()

    combined_parts: List[str] = []
    total_chars = 0
    max_chars = 12000
    step = max(1, len(page_excerpts) // 12)
    for item in page_excerpts[::step]:
        snippet = f"[Page {item['page_number']}]\n{str(item['text'])[:1500]}"
        if total_chars + len(snippet) > max_chars:
            break
        combined_parts.append(snippet)
        total_chars += len(snippet)

    content_text = "\n\n".join(combined_parts)
    prompt = (
        f"Analyze the following academic PDF titled '{title}'.\n\n"
        f"{content_text}\n\n"
        "Return a JSON object with exactly two string fields:\n"
        "1. 'overall_summary': A concise executive summary (key themes, core concepts, takeaways).\n"
        "2. 'chapter_summaries': A structured section-by-section / page-range summary in markdown."
    )

    class DocSummarySchema(BaseModel):
        overall_summary: str
        chapter_summaries: str

    response = _generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.3,
            response_mime_type="application/json",
            response_schema=DocSummarySchema,
        ),
        operation_name="document summary",
    )
    try:
        parsed = DocSummarySchema.model_validate(json.loads(response.text or "{}"))
        return parsed.overall_summary.strip(), parsed.chapter_summaries.strip()
    except Exception as exc:
        logger.exception("Failed to parse Gemini summary JSON: %s", exc)
        raise AIServiceError(f"AI document summary returned invalid output: {exc}") from exc


def answer_from_document(
    title: str,
    question: str,
    retrieved_chunks: List[Dict[str, object]],
) -> str:
    """Answer a student's question grounded strictly in retrieved PDF chunks with page citations."""
    client = _get_client()

    context_blocks = []
    for ch in retrieved_chunks:
        context_blocks.append(
            f"[Page {ch['page_number']} | Chunk {ch['chunk_index']}]\n{ch['text']}"
        )
    context_str = "\n\n---\n\n".join(context_blocks)

    prompt = (
        f"You are answering a question about the study material '{title}'.\n"
        "Use ONLY the provided document excerpts below. Cite page numbers like (Page X). "
        "If the excerpts do not contain enough information, clearly state what is missing.\n\n"
        f"Excerpts:\n{context_str}\n\n"
        f"Student Question: {question}"
    )

    response = _generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.25),
        operation_name="document Q&A",
    )
    text = (response.text or "").strip()
    if not text:
        raise AIServiceError("Gemini returned an empty answer.")
    return text


def generate_revision_tip(high_risk_topics: List[str], overdue_count: int) -> Optional[str]:
    """Generate a brief personalized daily study strategy tip when Gemini is configured."""
    settings = get_settings()
    if not settings.is_gemini_configured or (not high_risk_topics and overdue_count == 0):
        return None
    try:
        client = _get_client()
        topics_str = ", ".join(high_risk_topics[:4]) if high_risk_topics else "scheduled topics"
        prompt = (
            f"Give one concise (2 sentences max) active-recall revision tip for an engineering student "
            f"who has {overdue_count} overdue task(s) and high-risk retention topics: {topics_str}."
        )
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.4),
        )
        return (response.text or "").strip() or None
    except Exception as exc:
        logger.error("Gemini revision tip call failed (model=%s): %s", settings.GEMINI_MODEL, exc)
        return None


def embed_texts(texts: List[str]) -> List[Optional[List[float]]]:
    """
    Generate dense vector embeddings via Gemini embedding model when configured.
    Returns None entries if embeddings are unavailable so caller can fall back gracefully.
    """
    settings = get_settings()
    if not settings.is_gemini_configured or not texts:
        return [None for _ in texts]

    try:
        client = _get_client()
        vectors: List[Optional[List[float]]] = []
        batch_size = 20
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            res = client.models.embed_content(
                model=settings.GEMINI_EMBEDDING_MODEL,
                contents=batch,
            )
            embeddings = getattr(res, "embeddings", None) or []
            for emb in embeddings:
                values = getattr(emb, "values", None)
                vectors.append(list(values) if values else None)
        while len(vectors) < len(texts):
            vectors.append(None)
        return vectors
    except Exception as exc:
        logger.warning("Gemini embedding call skipped/failed; falling back to lexical retrieval: %s", exc)
        return [None for _ in texts]


def extract_text_from_image_with_gemini(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """Optional multimodal OCR fallback using Gemini Vision when local OCR extracts little text."""
    settings = get_settings()
    if not settings.is_gemini_configured or not image_bytes:
        return ""
    try:
        client = _get_client()
        response = client.models.generate_content(
            model=settings.GEMINI_MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                "Transcribe all readable academic text, formulas, and headings from this scanned page verbatim. Return plain text only.",
            ],
            config=types.GenerateContentConfig(temperature=0.1),
        )
        return (response.text or "").strip()
    except Exception as exc:
        logger.warning("Gemini Vision OCR fallback skipped/failed: %s", exc)
        return ""
