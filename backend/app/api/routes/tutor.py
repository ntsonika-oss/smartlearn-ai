from datetime import datetime, timezone
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import AuthenticatedUser, get_current_user, get_db
from app.middleware.rate_limit import enforce_ai_rate_limit
from app.schemas.material import (
    RetrievedSourceRef,
    TutorChatRequest,
    TutorConversationResponse,
    TutorMessageResponse,
)
from app.services.firestore_repo import get_owned_doc, list_docs, parse_dt, user_subcollection
from app.services.gemini.client import generate_tutor_response
from app.services.pdf.processor import retrieve_relevant_chunks
from app.services.retention.service import compute_all_retention

router = APIRouter(prefix="/tutor", tags=["Personal AI Learning Assistant"])


def _build_student_context(db, uid: str, topic_id: str | None) -> str:
    parts: List[str] = []
    if topic_id:
        topic = get_owned_doc(db, uid, "topics", topic_id)
        if topic:
            subj = get_owned_doc(db, uid, "subjects", topic.get("subject_id", ""))
            subj_name = subj.get("name", "General") if subj else "General"
            parts.append(
                f"Focused Topic: {topic.get('title')} (Subject: {subj_name}, "
                f"Difficulty: {topic.get('difficulty')}, Status: {topic.get('status')}, "
                f"Latest Quiz: {topic.get('latest_quiz_score')})"
            )
    overview = compute_all_retention(db, uid, persist=False)
    high_risk = [p.topic_title for p in overview.predictions if p.risk_level == "high"]
    if high_risk:
        parts.append(f"High retention-risk topics: {', '.join(high_risk[:5])}")
    return "\n".join(parts)


@router.get("/conversations", response_model=List[TutorConversationResponse])
def list_conversations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    convs = list_docs(db, current_user.uid, "conversations")
    convs_sorted = sorted(
        convs,
        key=lambda c: parse_dt(c.get("updated_at")) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return [
        TutorConversationResponse(
            id=c["id"],
            title=c.get("title", "Study Session"),
            topic_id=c.get("topic_id"),
            material_id=c.get("material_id"),
            updated_at=parse_dt(c.get("updated_at")),
            messages=[],
        )
        for c in convs_sorted[:30]
    ]


@router.get("/conversations/{conversation_id}", response_model=TutorConversationResponse)
def get_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    conv = get_owned_doc(db, current_user.uid, "conversations", conversation_id)
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    msgs_col = (
        user_subcollection(db, current_user.uid, "conversations")
        .document(conversation_id)
        .collection("messages")
    )
    raw_msgs = []
    for snap in msgs_col.stream():
        d = snap.to_dict() or {}
        d["id"] = snap.id
        raw_msgs.append(d)

    raw_msgs.sort(key=lambda m: parse_dt(m.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc))
    messages = [
        TutorMessageResponse(
            id=m["id"],
            role=m.get("role", "user"),
            mode=m.get("mode", "ask"),
            content=m.get("content", ""),
            sources=[RetrievedSourceRef(**s) for s in m.get("sources", [])],
            created_at=parse_dt(m.get("created_at")) or datetime.now(timezone.utc),
        )
        for m in raw_msgs
    ]
    return TutorConversationResponse(
        id=conv["id"],
        title=conv.get("title", "Study Session"),
        topic_id=conv.get("topic_id"),
        material_id=conv.get("material_id"),
        updated_at=parse_dt(conv.get("updated_at")),
        messages=messages,
    )


@router.post("/chat", response_model=TutorConversationResponse)
def chat_with_tutor(
    payload: TutorChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    enforce_ai_rate_limit(current_user.uid)
    now = datetime.now(timezone.utc)

    conv_id = payload.conversation_id
    history: List[Dict[str, str]] = []
    convs_col = user_subcollection(db, current_user.uid, "conversations")

    if conv_id:
        conv = get_owned_doc(db, current_user.uid, "conversations", conv_id)
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
        msgs_snap = convs_col.document(conv_id).collection("messages").stream()
        prev_msgs = []
        for s in msgs_snap:
            d = s.to_dict() or {}
            d["id"] = s.id
            prev_msgs.append(d)
        prev_msgs.sort(key=lambda m: parse_dt(m.get("created_at")) or now)
        history = [{"role": m.get("role", "user"), "content": m.get("content", "")} for m in prev_msgs]
    else:
        title = payload.prompt.strip()[:60] + ("..." if len(payload.prompt.strip()) > 60 else "")
        conv_ref = convs_col.document()
        conv_id = conv_ref.id
        conv_ref.set(
            {
                "title": title,
                "topic_id": payload.topic_id,
                "material_id": payload.material_id,
                "created_at": now,
                "updated_at": now,
            }
        )

    document_context = ""
    sources: List[RetrievedSourceRef] = []
    if payload.material_id:
        material = get_owned_doc(db, current_user.uid, "study_materials", payload.material_id)
        if not material:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Study material not found.")
        chunks = retrieve_relevant_chunks(
            db=db,
            uid=current_user.uid,
            material_id=payload.material_id,
            query=payload.prompt,
            top_k=4,
        )
        if chunks:
            document_context = "\n\n".join(
                f"[Page {c['page_number']}] {c['text']}" for c in chunks
            )
            sources = [
                RetrievedSourceRef(
                    chunk_index=c["chunk_index"],
                    page_number=c["page_number"],
                    excerpt=c["text"][:220] + ("..." if len(c["text"]) > 220 else ""),
                    score=c["score"],
                )
                for c in chunks
            ]

    student_context = _build_student_context(db, current_user.uid, payload.topic_id)
    ai_reply = generate_tutor_response(
        user_prompt=payload.prompt.strip(),
        mode=payload.mode,
        history=history,
        student_context=student_context,
        document_context=document_context,
    )

    msgs_col = convs_col.document(conv_id).collection("messages")
    user_msg_ref = msgs_col.document()
    user_msg_ref.set(
        {
            "role": "user",
            "mode": payload.mode,
            "content": payload.prompt.strip(),
            "sources": [],
            "created_at": now,
        }
    )

    reply_time = datetime.now(timezone.utc)
    ai_msg_ref = msgs_col.document()
    ai_msg_ref.set(
        {
            "role": "assistant",
            "mode": payload.mode,
            "content": ai_reply,
            "sources": [s.model_dump() for s in sources],
            "created_at": reply_time,
        }
    )

    convs_col.document(conv_id).set(
        {
            "topic_id": payload.topic_id,
            "material_id": payload.material_id,
            "updated_at": reply_time,
        },
        merge=True,
    )

    return get_conversation(conv_id, current_user, db)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db=Depends(get_db),
):
    conv = get_owned_doc(db, current_user.uid, "conversations", conversation_id)
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    conv_ref = user_subcollection(db, current_user.uid, "conversations").document(conversation_id)
    batch = db.batch()
    for msg in conv_ref.collection("messages").stream():
        batch.delete(msg.reference)
    batch.delete(conv_ref)
    batch.commit()
    return None
