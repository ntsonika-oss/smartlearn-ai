import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Tuple

import pymupdf
from google.genai import types
from pydantic import BaseModel

from app.schemas.syllabus_planner import (
    ExtractedSubject,
    ExtractedTopic,
    StudyPlanGenerateRequest,
    StudyPlanTask,
)
from app.services.gemini.client import AIServiceError, _generate_content_with_retry, _get_client

logger = logging.getLogger(__name__)

TIMING_SLOTS: Dict[str, List[str]] = {
    "morning": ["06:00–07:30", "07:45–09:15", "09:30–10:30", "10:45–12:00"],
    "afternoon": ["13:30–15:00", "15:15–16:45", "17:00–18:00"],
    "evening": ["17:30–19:00", "19:15–20:45", "21:00–22:00"],
    "night": ["20:00–21:30", "21:45–23:00", "23:05–23:55"],
    "flexible": ["Slot 1", "Slot 2", "Slot 3", "Slot 4"],
}

DIFFICULTY_MINUTES = {"easy": 35, "medium": 60, "hard": 90}


class _GeminiSyllabusSchema(BaseModel):
    subjects: List[ExtractedSubject]


def extract_pdf_text(pdf_bytes: bytes, max_chars: int = 24000) -> Tuple[str, int]:
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    try:
        page_count = doc.page_count
        chunks: List[str] = []
        total = 0
        for idx, page in enumerate(doc):
            txt = (page.get_text("text") or "").strip()
            if not txt:
                continue
            block = f"[Page {idx + 1}]\n{txt}"
            if total + len(block) > max_chars:
                remaining = max_chars - total
                if remaining > 100:
                    chunks.append(block[:remaining])
                break
            chunks.append(block)
            total += len(block)
        return "\n\n".join(chunks), page_count
    finally:
        doc.close()


def parse_syllabus_with_gemini(pdf_text: str) -> List[ExtractedSubject]:
    if not pdf_text.strip():
        raise ValueError("No readable text could be extracted from the uploaded PDF.")

    client = _get_client()
    prompt = (
        "You are parsing an official university engineering syllabus PDF.\n"
        "STRICT RULES:\n"
        "1. Extract ONLY actual subjects, official course codes, units/modules, and topics that explicitly appear in the text below.\n"
        "2. Do NOT invent, guess, or add any subjects, course codes, or topics that are not in the PDF text.\n"
        "3. Preserve official course codes (e.g., BEC502, BEC503) and official subject names verbatim.\n"
        "4. Assign realistic difficulty ('easy', 'medium', or 'hard') and complexity-weighted estimated_minutes "
        "(easy: 30-45, medium: 50-70, hard: 75-120) — do NOT give every topic equal time.\n"
        "5. Keep unit labels concise (e.g., 'Module 1', 'Unit 2').\n\n"
        f"SYLLABUS PDF TEXT:\n{pdf_text}"
    )

    response = _generate_content_with_retry(
        client,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json",
            response_schema=_GeminiSyllabusSchema,
        ),
        operation_name="syllabus PDF extraction",
    )
    try:
        parsed = _GeminiSyllabusSchema.model_validate(json.loads(response.text or "{}"))
    except Exception as exc:
        logger.exception("Failed to parse Gemini syllabus JSON: %s", exc)
        raise AIServiceError(f"AI syllabus extraction returned invalid JSON: {exc}") from exc

    cleaned: List[ExtractedSubject] = []
    for subj in parsed.subjects:
        topics = [
            ExtractedTopic(
                unit=(t.unit or "Module 1").strip(),
                title=t.title.strip(),
                difficulty=t.difficulty,
                estimated_minutes=t.estimated_minutes or DIFFICULTY_MINUTES.get(t.difficulty, 60),
            )
            for t in subj.topics
            if t.title and len(t.title.strip()) >= 2
        ]
        if subj.name and topics:
            cleaned.append(
                ExtractedSubject(
                    code=(subj.code or "").strip(),
                    name=subj.name.strip(),
                    credits=subj.credits,
                    topics=topics,
                )
            )
    if not cleaned:
        raise ValueError("Could not find structured subjects/topics in the uploaded PDF. Try a clearer syllabus PDF.")
    return cleaned


def _parse_iso_date(raw: str) -> date:
    try:
        return date.fromisoformat(raw.strip())
    except Exception as exc:
        raise ValueError("Exam date must be in YYYY-MM-DD format.") from exc


def build_weighted_timetable(payload: StudyPlanGenerateRequest, today: date | None = None) -> List[StudyPlanTask]:
    base_date = today or datetime.now(timezone.utc).date()
    exam_dt = _parse_iso_date(payload.exam_date)
    if exam_dt < base_date:
        raise ValueError("Exam date cannot be in the past.")

    daily_cap_min = max(30, int(round(payload.daily_hours * 60)))
    priority_set = {p.strip().upper() for p in payload.priority_codes if p and p.strip()}
    slots = TIMING_SLOTS.get(payload.preferred_timing, TIMING_SLOTS["evening"])

    # Collect weighted learning items (priority subjects + harder topics come earlier and receive deeper practice)
    queue: List[Dict] = []
    for subj in payload.subjects:
        code_up = (subj.code or "").strip().upper()
        is_prio = code_up in priority_set or subj.name.strip().upper() in priority_set
        for t in subj.topics:
            base_mins = t.estimated_minutes or DIFFICULTY_MINUTES.get(t.difficulty, 60)
            if is_prio:
                base_mins = min(150, int(round(base_mins * 1.15)))
            queue.append(
                {
                    "subject_code": subj.code or "",
                    "subject_name": subj.name,
                    "unit": t.unit,
                    "title": t.title,
                    "difficulty": t.difficulty,
                    "estimated_minutes": max(20, base_mins),
                    "priority": is_prio,
                    "sort_key": (
                        0 if is_prio else 1,
                        {"hard": 0, "medium": 1, "easy": 2}.get(t.difficulty, 1),
                    ),
                }
            )

    if not queue:
        raise ValueError("At least one topic is required to build a timetable.")

    # Interleave prioritized hard/medium/easy topics cleanly
    queue.sort(key=lambda x: x["sort_key"])

    total_days = max(1, (exam_dt - base_date).days + 1)
    # Build tasks: learn + periodic revision, MCQ, and practice tasks
    raw_tasks: List[Dict] = []
    for idx, item in enumerate(queue):
        raw_tasks.append({**item, "task_type": "learn"})
        # Add practice/MCQ checkpoint after hard or priority topics, or every 3rd topic
        if item["difficulty"] == "hard" or item["priority"] or (idx + 1) % 3 == 0:
            raw_tasks.append(
                {
                    "subject_code": item["subject_code"],
                    "subject_name": item["subject_name"],
                    "unit": item["unit"],
                    "title": f"MCQs & Practice: {item['title']}",
                    "difficulty": item["difficulty"],
                    "estimated_minutes": 25 if item["difficulty"] == "hard" else 20,
                    "priority": item["priority"],
                    "task_type": "mcq" if idx % 2 == 0 else "practice",
                }
            )

    # Add a revision block per subject near the end
    seen_subjects = []
    for subj in payload.subjects:
        key = (subj.code or subj.name).strip()
        if key not in seen_subjects:
            seen_subjects.append(key)
            raw_tasks.append(
                {
                    "subject_code": subj.code or "",
                    "subject_name": subj.name,
                    "unit": "Full Revision",
                    "title": f"Full Revision & Key Questions: {subj.name}",
                    "difficulty": "medium",
                    "estimated_minutes": 45,
                    "priority": (subj.code or "").upper() in priority_set,
                    "task_type": "revision",
                }
            )

    # Pack tasks into days up to exam_date respecting daily_cap_min
    scheduled: List[StudyPlanTask] = []
    day_minutes = [0] * total_days
    day_slot_idx = [0] * total_days
    cursor_day = 0

    for task in raw_tasks:
        dur = task["estimated_minutes"]
        placed_day = None
        for d in range(cursor_day, total_days):
            if day_minutes[d] + dur <= daily_cap_min or day_minutes[d] == 0:
                placed_day = d
                break
        if placed_day is None:
            # Overflow spreads onto the lightest day so nothing is dropped
            placed_day = min(range(total_days), key=lambda d: day_minutes[d])

        sched_date = (base_date + timedelta(days=placed_day)).isoformat()
        slot_label = slots[day_slot_idx[placed_day] % len(slots)]
        day_minutes[placed_day] += dur
        day_slot_idx[placed_day] += 1
        if day_minutes[placed_day] >= daily_cap_min and cursor_day < total_days - 1:
            cursor_day = placed_day + 1

        scheduled.append(
            StudyPlanTask(
                id=uuid.uuid4().hex[:12],
                day_index=placed_day + 1,
                date=sched_date,
                time_slot=slot_label,
                subject_code=task["subject_code"],
                subject_name=task["subject_name"],
                unit=task["unit"],
                title=task["title"],
                task_type=task["task_type"],
                difficulty=task["difficulty"],
                estimated_minutes=dur,
                completed=False,
                priority=task["priority"],
                rescheduled=False,
            )
        )

    scheduled.sort(key=lambda t: (t.date, t.time_slot, 0 if t.task_type == "learn" else 1))
    return scheduled


def compute_plan_metrics(plan_data: dict) -> dict:
    raw_tasks = plan_data.get("tasks", [])
    total_tasks = len(raw_tasks)
    completed_tasks = sum(1 for t in raw_tasks if t.get("completed"))
    learn_tasks = [t for t in raw_tasks if t.get("task_type") == "learn"]
    total_topics = len(learn_tasks)
    completed_topics = sum(1 for t in learn_tasks if t.get("completed"))
    completion_pct = round((completed_topics / total_topics) * 100.0, 1) if total_topics else 0.0

    # Readiness weights learning (60%) + revision/MCQ/practice (40%)
    other_tasks = [t for t in raw_tasks if t.get("task_type") != "learn"]
    other_pct = (
        (sum(1 for t in other_tasks if t.get("completed")) / len(other_tasks)) * 100.0
        if other_tasks
        else completion_pct
    )
    readiness = round((completion_pct * 0.6) + (other_pct * 0.4), 1)

    today = datetime.now(timezone.utc).date()
    try:
        exam_dt = date.fromisoformat(plan_data.get("exam_date", today.isoformat()))
        days_remaining = max(0, (exam_dt - today).days)
    except Exception:
        days_remaining = 0

    return {
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "pending_tasks": total_tasks - completed_tasks,
        "total_topics": total_topics,
        "completed_topics": completed_topics,
        "completion_percent": completion_pct,
        "exam_readiness_score": readiness,
        "days_remaining": days_remaining,
    }


def reschedule_missed_tasks(plan_data: dict, today: date | None = None) -> Tuple[List[dict], int]:
    base_date = today or datetime.now(timezone.utc).date()
    today_iso = base_date.isoformat()
    try:
        exam_dt = date.fromisoformat(plan_data.get("exam_date", today_iso))
    except Exception:
        exam_dt = base_date + timedelta(days=7)
    if exam_dt < base_date:
        exam_dt = base_date + timedelta(days=7)

    daily_cap_min = max(30, int(round(float(plan_data.get("daily_hours", 3.0)) * 60)))
    total_days = max(1, (exam_dt - base_date).days + 1)

    tasks = list(plan_data.get("tasks", []))
    missed = [t for t in tasks if (not t.get("completed")) and t.get("date", "") < today_iso]
    if not missed:
        return tasks, 0

    day_minutes: Dict[str, int] = {}
    for t in tasks:
        if t.get("date", "") >= today_iso and not t.get("completed"):
            day_minutes[t["date"]] = day_minutes.get(t["date"], 0) + int(t.get("estimated_minutes", 45))

    for t in missed:
        dur = int(t.get("estimated_minutes", 45))
        chosen = None
        for offset in range(total_days):
            d_iso = (base_date + timedelta(days=offset)).isoformat()
            if day_minutes.get(d_iso, 0) + dur <= daily_cap_min:
                chosen = d_iso
                break
        if chosen is None:
            candidates = [(base_date + timedelta(days=o)).isoformat() for o in range(total_days)]
            chosen = min(candidates, key=lambda d: day_minutes.get(d, 0))
        t["date"] = chosen
        t["day_index"] = (date.fromisoformat(chosen) - base_date).days + 1
        t["rescheduled"] = True
        day_minutes[chosen] = day_minutes.get(chosen, 0) + dur

    tasks.sort(key=lambda t: (t.get("date", ""), t.get("time_slot", ""), 0 if t.get("task_type") == "learn" else 1))
    return tasks, len(missed)
