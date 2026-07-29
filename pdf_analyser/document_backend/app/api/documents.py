# app/api/documents.py
#
# FastAPI route handlers for document management.
#
# Profile Integration:
#   Every route that creates or reads user-owned data calls
#   local_profile_service.get_current_profile_id(db) to obtain the
#   active profile's PK. This ID is stamped onto every Document and QA record.
#
#   Duplicate detection is scoped per (profile_id, hash) so that future
#   multi-profile builds do not share deduplication state across profiles.
#
# Nothing in this file interacts with authentication, login, or passwords.

import os
import hashlib
from datetime import datetime
from typing import List, Annotated, Optional

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, BackgroundTasks, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.db.session import get_db, SessionLocal
from app.models.document_model import Document
from app.models.qa_model import QA
from app.services.local_profile_service import local_profile_service
from app.utils.processor import process_sequential, AI_LOCK
from app.ai.llm import engine

router = APIRouter(prefix="/documents", tags=["Documents"])

# Storage directory for uploaded files
STORAGE_DIR = os.path.join("app", "storage", "documents")
os.makedirs(STORAGE_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}


from app.models.summary_model import Summary

class QuestionRequest(BaseModel):
    question: str
    persona: Optional[str] = "executive"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _persona_instructions(persona: str) -> str:
    from app.ai.persona import get_persona_instruction
    # get_persona_instruction handles all fallback levels (requested → default → safe built-in)
    # and logs a warning for every substitution, so no extra guard is needed here.
    return get_persona_instruction(persona or "")




def _is_summary_ready(status: str) -> bool:
    """Backward-compatible readiness check — accepts both 'completed' and 'processed'."""
    return status in ["completed", "processed"]


# ---------------------------------------------------------------------------
# Get Available Personas
# ---------------------------------------------------------------------------
@router.get("/personas")
def get_available_personas():
    from app.ai.persona import PERSONA_PROMPTS
    return {
        "personas": [
            {"id": key, "name": key.replace("_", " ").title()}
            for key in PERSONA_PROMPTS.keys()
        ]
    }


# ---------------------------------------------------------------------------
# Upload Multiple Documents
# ---------------------------------------------------------------------------
@router.post("/upload")
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: Annotated[List[UploadFile], File(...)],
    workspace_id: Optional[str] = Query(None),
    persona: Optional[str] = Query("executive"),
    db: Session = Depends(get_db)
):
    # Obtain the active Local Profile — never hardcoded, always from the service.
    profile = local_profile_service.get_current_profile(db)
    uploaded = []

    # Generate a workspace_id if none provided (groups this batch)
    current_workspace = workspace_id or f"ws_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    target_persona = (persona or "executive").lower()

    for file in files:
        ext = file.filename.split(".")[-1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            continue

        file_bytes = await file.read()
        file_hash = hashlib.sha256(file_bytes).hexdigest()

        # Duplicate detection is PROFILE-SCOPED: search by (profile_id, file_hash)
        existing = (
            db.query(Document)
            .filter(
                Document.profile_id == profile.id,
                Document.hash == file_hash,
            )
            .first()
        )
        if existing:
            # Always attach duplicates to the currently uploaded workspace batch.
            if existing.workspace_id != current_workspace:
                existing.workspace_id = current_workspace

            # Search cached persona summary for (profile_id, document_id, persona)
            cached_summary = (
                db.query(Summary)
                .filter(
                    Summary.profile_id == profile.id,
                    Summary.document_id == existing.id,
                    Summary.persona == target_persona,
                )
                .first()
            )

            # Re-process if it failed or was stuck
            if existing.status in ["uploaded", "failed"] and not existing.content_summary:
                existing.status = "processing"
                db.commit()
                background_tasks.add_task(process_sequential, existing.id)
            else:
                db.commit()

            uploaded.append({
                "id": existing.id,
                "filename": existing.filename,
                "status": existing.status,
                "workspace_id": existing.workspace_id,
                "summary": cached_summary.content if cached_summary else existing.content_summary,
                "duplicate": True,
            })
            continue

        safe_name = f"{file_hash[:10]}_{file.filename}"
        file_path = os.path.join(STORAGE_DIR, safe_name)

        with open(file_path, "wb") as buffer:
            buffer.write(file_bytes)

        doc = Document(
            filename=file.filename,
            path=file_path,
            file_type=ext,
            size_kb=len(file_bytes) // 1024,
            hash=file_hash,
            status="processing",
            workspace_id=current_workspace,
            profile_id=profile.id,   # ← document belongs to this Local Profile
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)

        # Queue AI processing sequentially (8 GB RAM safeguard)
        background_tasks.add_task(process_sequential, doc.id)

        uploaded.append({
            "id": doc.id,
            "filename": doc.filename,
            "status": "processing",
            "workspace_id": current_workspace,
        })

    return {
        "message": "Upload successful",
        "workspace_id": current_workspace,
        "count": len(uploaded),
        "documents": uploaded,
    }


# ---------------------------------------------------------------------------
# List Documents
# ---------------------------------------------------------------------------
@router.get("/")
def list_documents(db: Session = Depends(get_db)):
    """
    Returns all documents belonging to the current Local Profile,
    ordered by most recently uploaded.
    """
    profile_id = local_profile_service.get_current_profile_id(db)

    docs = (
        db.query(Document)
        .filter(Document.profile_id == profile_id)
        .order_by(desc(Document.upload_time))
        .all()
    )
    return {
        "count":     len(docs),
        "documents": [
            {
                "id":          d.id,
                "filename":    d.filename,
                "status":      d.status,
                "upload_time": str(d.upload_time),
            }
            for d in docs
        ],
    }


# ---------------------------------------------------------------------------
# Get Document Summary (with optional persona reframe & per-profile caching)
# ---------------------------------------------------------------------------
@router.get("/{doc_id}/summary")
async def get_document_summary(
    doc_id: int,
    persona: str = Query("executive"),
    db: Session = Depends(get_db),
):
    profile_id = local_profile_service.get_current_profile_id(db)
    target_persona = (persona or "executive").lower()

    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.profile_id == profile_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    if not _is_summary_ready(doc.status):
        return {
            "document_id": doc.id,
            "filename":    doc.filename,
            "summary":     doc.content_summary or "Processing...",
            "status":      doc.status,
            "persona":     target_persona,
        }

    # Search persona summary table by (profile_id, document_id, persona)
    cached_summary = (
        db.query(Summary)
        .filter(
            Summary.profile_id == profile_id,
            Summary.document_id == doc.id,
            Summary.persona == target_persona,
        )
        .first()
    )
    if cached_summary:
        return {
            "document_id": doc.id,
            "filename":    doc.filename,
            "summary":     cached_summary.content,
            "status":      doc.status,
            "persona":     target_persona,
        }

    base_summary = doc.content_summary or "No summary available."

    # If executive persona and no cache entry existed yet, create it directly
    if target_persona == "executive":
        new_cached = Summary(
            profile_id=profile_id,
            document_id=doc.id,
            persona="executive",
            content=base_summary,
        )
        db.add(new_cached)
        db.commit()
        return {
            "document_id": doc.id,
            "filename":    doc.filename,
            "summary":     base_summary,
            "status":      doc.status,
            "persona":     target_persona,
        }

    # Reframe stored summary for requested persona & cache result
    final_summary = base_summary
    try:
        async with AI_LOCK:
            model = os.getenv("AI_MODEL_NAME", "qwen2.5:1.5b")
            engine.initialize(model_name=model)
            prompt = _persona_instructions(target_persona)
            reframed = engine.generate(
                user_query=(
                    "Rewrite the summary below for the requested persona. "
                    "Keep all critical facts and avoid adding new claims.\n\n"
                    f"SUMMARY:\n{base_summary}"
                ),
                system_prompt=prompt,
                temperature=0.1,
            )
            if reframed:
                final_summary = reframed

                # Store in Summary table for future fast retrieval
                new_cached = Summary(
                    profile_id=profile_id,
                    document_id=doc.id,
                    persona=target_persona,
                    content=final_summary,
                )
                db.add(new_cached)
                db.commit()
    except Exception:
        pass

    return {
        "document_id": doc.id,
        "filename":    doc.filename,
        "summary":     final_summary,
        "status":      doc.status,
        "persona":     target_persona,
    }


from app.services.session_conversation_manager import session_conversation_manager
from app.ai.embeddings import query_vector_logic_with_score
from app.repositories.qa_repository import qa_repository
from app.core.config import settings

# ---------------------------------------------------------------------------
# Ask Question (Streamed with RAG + In-RAM Sliding Window Session Memory)
# ---------------------------------------------------------------------------
@router.post("/{doc_id}/ask")
async def ask_question(
    doc_id: int,
    payload: QuestionRequest,
    persona: Optional[str] = Query("executive"),
    db: Session = Depends(get_db)
):
    profile_id = local_profile_service.get_current_profile_id(db)

    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.profile_id == profile_id)
        .first()
    )
    if not doc or not _is_summary_ready(doc.status):
        raise HTTPException(status_code=400, detail="Document not ready or not found")

    target_persona = (payload.persona or persona or "executive").lower()
    session_id = f"profile_{profile_id}_doc_{doc_id}"

    # 1. Retrieve recent in-RAM sliding window conversation context
    conv_context = session_conversation_manager.get_conversation_context(session_id)

    # 2. Retrieve Top-K document chunks via cosine similarity (no hard threshold gate).
    #    Scoped to doc_id so only chunks from THIS document are ever returned.
    #    The LLM — not a fixed number — decides whether the context is sufficient.
    vector_context = ""
    max_score = 0.0
    try:
        query_text = f"query: {payload.question}"
        vector_context, max_score = query_vector_logic_with_score(
            query_text, top_k=5, doc_id=doc_id
        )
    except Exception as exc:
        print(f"[DEBUG][QA] Retrieval error: {exc}")

    # A valid context is one where retrieval returned actual chunk text.
    # Error sentinel strings from the retriever are treated as empty.
    _RETRIEVAL_EMPTY = ("No content indexed.", "No relevant context found.")
    has_chunks = bool(vector_context) and not any(
        sentinel in vector_context for sentinel in _RETRIEVAL_EMPTY
    )

    # --- DEBUG LOGGING (temporary — disable by setting QA_DEBUG=0 in environment) ---
    import os as _os
    if _os.getenv("QA_DEBUG", "1") != "0":
        _preview = (vector_context[:300] + "...") if len(vector_context) > 300 else vector_context
        print("\n" + "=" * 60)
        print(f"[DEBUG][QA] User Question   : {payload.question}")
        print(f"[DEBUG][QA] Chunks Retrieved: {'YES — has content' if has_chunks else 'NO — empty / error string'}")
        print(f"[DEBUG][QA] Max Cosine Score: {max_score:.4f}")
        print(f"[DEBUG][QA] Context Preview :\n{_preview}")
        print("=" * 60 + "\n")
    # --- END DEBUG ---

    # Append user question to RAM sliding window BEFORE generating answer
    session_conversation_manager.append_user_message(session_id, payload.question)

    async def event_generator():
        full_answer = ""
        try:
            if not has_chunks:
                # Zero chunks retrieved — retrieval itself failed or DB is empty.
                # Return deterministic fallback WITHOUT calling the LLM.
                full_answer = settings.DOCUMENT_NOT_RELEVANT_RESPONSE
                print("[DEBUG][QA] No chunks — returning fallback without LLM call.")
                yield full_answer
            else:
                # 3. Build the balanced, document-grounded system prompt.
                #    The LLM decides whether the retrieved context is sufficient.
                system_prompt = (
                    "You are a document-grounded AI assistant.\n"
                    "Your job is to answer questions ONLY using the retrieved document context provided below.\n\n"
                    "Rules:\n"
                    "1. Use ONLY the supplied document context.\n"
                    "2. You may combine information from multiple retrieved chunks.\n"
                    "3. You may paraphrase and summarize.\n"
                    "4. Do NOT invent facts.\n"
                    "5. Do NOT answer from general knowledge.\n"
                    "6. If the retrieved context clearly contains enough information, answer naturally.\n"
                    "7. If the retrieved context does NOT contain enough information to answer the question, "
                    "reply exactly: \"I couldn't find information related to this question in the uploaded document.\"\n\n"
                    "Do NOT reject valid questions simply because the wording is different from the document. "
                    "Semantic matching is allowed."
                )

                if conv_context:
                    system_prompt += (
                        f"\n\n--- RECENT CONVERSATION HISTORY (use only to resolve references) ---\n"
                        f"{conv_context}"
                    )

                system_prompt += (
                    f"\n\n--- RETRIEVED DOCUMENT CHUNKS (your ONLY source of truth) ---\n"
                    f"{vector_context}"
                )

                print(f"[DEBUG][QA] Sending to LLM — prompt length: {len(system_prompt)} chars")

                model = os.getenv("AI_MODEL_NAME", "qwen2.5:1.5b")
                for token in engine.stream(
                    user_query=payload.question,
                    system_prompt=system_prompt,
                    model_name=model,
                ):
                    full_answer += token
                    yield token

            # Append assistant response to RAM sliding window AFTER completion
            session_conversation_manager.append_assistant_message(session_id, full_answer)

            # Persist Q&A audit record to SQLite for record-keeping
            with SessionLocal() as history_db:
                qa_repository.save_qa(
                    db=history_db,
                    profile_id=profile_id,
                    document_id=doc.id,
                    question=payload.question,
                    answer=full_answer,
                    persona=target_persona,
                )
        except Exception as e:
            yield f"[Error: {str(e)}]"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ---------------------------------------------------------------------------
# Reset Session Conversation Memory (RAM ONLY)
# ---------------------------------------------------------------------------
@router.post("/{doc_id}/chat/reset")
def reset_chat_session(doc_id: int, db: Session = Depends(get_db)):
    """
    Resets the in-RAM sliding window conversation memory for the document chat session.
    """
    profile_id = local_profile_service.get_current_profile_id(db)
    session_id = f"profile_{profile_id}_doc_{doc_id}"
    session_conversation_manager.reset_session(session_id)
    return {
        "message": "Chat session reset successfully",
        "doc_id": doc_id,
        "session_id": session_id,
    }


# ---------------------------------------------------------------------------
# Delete Document
# ---------------------------------------------------------------------------
@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    profile_id = local_profile_service.get_current_profile_id(db)

    doc = (
        db.query(Document)
        .filter(Document.id == doc_id, Document.profile_id == profile_id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Delete the stored file if it still exists
    if os.path.exists(doc.path):
        try:
            os.remove(doc.path)
        except OSError:
            pass  # File may already be gone

    db.delete(doc)
    db.commit()
    return {"message": "Document deleted", "id": doc_id}