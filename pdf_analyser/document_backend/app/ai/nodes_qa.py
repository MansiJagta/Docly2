# from state_qa import QAState
# from embeddings import query_vector_logic  # Uses E5 + sqlite-vec
# from llm import engine                     # Your local LLMEngine

# def node_retrieve(state: QAState):
#     """Retrieves relevant facts from the local vector DB."""
#     print("--- NODE: RETRIEVING FACTS ---")
#     # Prefix with 'query: ' for E5 accuracy
#     query = f"query: {state['question']}"
#     docs = query_vector_logic.invoke({"query": query, "file_id": state['file_id']})
#     return {"retrieved_context": docs}

# def node_answer(state: QAState):
#     """Generates an answer based ONLY on the retrieved context."""
#     print("--- NODE: GENERATING ANSWER ---")
#     prompt = (
#         f"Context from PDF:\n{state['retrieved_context']}\n\n"
#         f"Question: {state['question']}\n"
#         "Constraint: Answer using only the context. If unknown, say you can't find it."
#     )
#     answer = engine.generate(state['question'], prompt)
#     return {"answer": answer, "reflection_count": state.get("reflection_count", 0) + 1}

# def node_reflect_qa(state: QAState):
#     """Reflector Node: Audits the answer against the source context."""
#     print("--- NODE: REFLECTOR (QA AUDIT) ---")
#     audit_prompt = (
#         f"Context: {state['retrieved_context']}\n"
#         f"AI Answer: {state['answer']}\n"
#         "Does the answer contain info NOT in the context? Reply 'REWRITE' or 'NO_ERRORS'."
#     )
#     critique = engine.generate("Audit Answer", audit_prompt)
#     return {"critique": critique}







from app.ai.state_qa import QAState
from app.ai.embeddings import query_vector_logic_detailed
from app.ai.llm import engine
from app.core.config import settings

def node_retrieve(state: QAState):
    """Retrieves top-K document chunks. Rejects if the DB is empty or if the
    relevance score is below the configured MIN_RELEVANCE_THRESHOLD.
    Retrieval is scoped to the current document via file_id."""
    print("--- NODE: RETRIEVING DOCUMENT CHUNKS ---")
    query_text = f"query: {state['question']}"

    # Resolve the document ID for scoped retrieval.
    # file_id in QAState is stored as a string; convert safely.
    raw_file_id = state.get("file_id")
    doc_id = None
    if raw_file_id is not None:
        try:
            doc_id = int(raw_file_id)
        except (ValueError, TypeError):
            doc_id = None

    result = query_vector_logic_detailed(query_text, top_k=5, doc_id=doc_id)
    docs = result["context"]
    max_score = result["max_score"]
    chunks = result["chunks"]

    # Only treat as empty when the retriever itself signals no content was ever indexed.
    _RETRIEVAL_EMPTY = ("No content indexed.", "No relevant context found.")
    has_chunks = bool(docs) and not any(sentinel in docs for sentinel in _RETRIEVAL_EMPTY)

    is_relevant = True
    reject_reason = None

    if not has_chunks or result["total_chunks_scanned"] == 0:
        is_relevant = False
        reject_reason = "No chunks found or indexed for the document"
    elif max_score < settings.MIN_RELEVANCE_THRESHOLD:
        is_relevant = False
        reject_reason = f"Max cosine similarity score {max_score:.4f} is below threshold {settings.MIN_RELEVANCE_THRESHOLD:.4f}"

    # --- DEBUG LOGGING ---
    print("=" * 60)
    print("--- [RAG DEBUG LOG - LangGraph Q&A] ---")
    print(f"Question             : {state['question']}")
    print(f"Current Document ID  : {doc_id}")
    print(f"Scanned Chunk Count  : {result['total_chunks_scanned']}")
    print(f"Retrieved Chunk Count: {len(chunks)}")
    print(f"Retrieved Chunk IDs  : {[c['id'] for c in chunks]}")
    print(f"Similarity Scores    : {[round(c['score'], 4) for c in chunks]}")
    print(f"Max Cosine Score     : {max_score:.4f} (Threshold: {settings.MIN_RELEVANCE_THRESHOLD})")
    print(f"LLM Called           : {'YES' if is_relevant else 'NO'}")
    if reject_reason:
        print(f"Fallback Reason      : {reject_reason}")
    print("=" * 60 + "\n")

    if not is_relevant:
        return {
            "retrieved_context": "",
            "relevance_score": max_score,
            "is_relevant": False,
            "answer": settings.DOCUMENT_NOT_RELEVANT_RESPONSE
        }

    return {
        "retrieved_context": docs,
        "relevance_score": max_score,
        "is_relevant": True
    }

def node_answer(state: QAState):
    """Generates a grounded answer using the strictly document-grounded prompt."""
    print("--- NODE: GENERATING ANSWER ---")

    # Guard: skip LLM if retrieval returned nothing or was gated.
    if not state.get("is_relevant", True):
        print("-> Skipping LLM — query was gated or document has no relevant chunks.")
        return {
            "answer": settings.DOCUMENT_NOT_RELEVANT_RESPONSE,
            "reflection_count": state.get("reflection_count", 0) + 1
        }

    # Strict document-grounded system prompt.
    system_prompt = (
        "You are a strict document-grounded AI assistant.\n"
        "Your job is to answer the user's question ONLY using the retrieved document chunks provided below.\n\n"
        "STRICT CONSTRAINTS:\n"
        "1. Answer the question using ONLY the provided document chunks.\n"
        "2. Do NOT use your own pretrained general knowledge or world knowledge under any circumstances.\n"
        "3. Do NOT invent, assume, extrapolate, or guess any details. If it is not directly stated in the context, treat it as non-existent.\n"
        "4. If the retrieved chunks do not contain enough specific information to answer the question completely, or if the question is unrelated, you MUST reply exactly with this phrase: \"The uploaded document does not contain enough information to answer this question.\"\n"
        "5. Do not include any explanation or extra text if the information is missing. Just output the exact refusal phrase."
    )

    conv_context = state.get("conversation_context", "")
    if conv_context:
        system_prompt += (
            f"\n\n--- RECENT CONVERSATION HISTORY (use only to resolve references) ---\n"
            f"{conv_context}"
        )

    user_content = (
        f"--- RETRIEVED DOCUMENT CHUNKS (your ONLY source of truth) ---\n"
        f"{state['retrieved_context']}\n\n"
        f"Question: {state['question']}"
    )

    print(f"[DEBUG][node_answer] LLM is being called. Prompt length: {len(system_prompt) + len(user_content)} chars")

    answer = engine.generate(user_content, system_prompt, temperature=0.1)

    return {
        "answer": answer,
        "reflection_count": state.get("reflection_count", 0) + 1
    }

def node_reflect_qa(state: QAState):
    """Audits the answer for hallucinations or ungrounded claims."""
    print("--- NODE: REFLECTOR (QA AUDIT) ---")
    
    if not state.get("is_relevant", True):
        return {"critique": "NO_ERRORS"}
        
    audit_system_prompt = (
        "You are a strict technical auditor. Your task is to verify if an AI answer is strictly "
        "grounded in the provided context.\n"
        "RULES:\n"
        "- If the AI answer contains any facts NOT present in the context, output: 'REWRITE'.\n"
        "- If the AI answer is 100% supported by the context, output: 'NO_ERRORS'.\n"
        "- Provide ONLY the verdict string."
    )
    
    audit_user_content = (
        f"CONTEXT: {state['retrieved_context']}\n"
        f"AI ANSWER: {state['answer']}"
    )
    
    critique = engine.generate(audit_user_content, audit_system_prompt, temperature=0.1)
    clean_critique = "REWRITE" if "REWRITE" in critique.upper() else "NO_ERRORS"
    
    return {"critique": clean_critique}