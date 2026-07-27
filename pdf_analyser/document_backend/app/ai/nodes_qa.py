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
from app.ai.embeddings import query_vector_logic, query_vector_logic_with_score 
from app.ai.llm import engine
from app.core.config import settings

def node_retrieve(state: QAState):
    """Retrieves top-K document chunks. Only rejects if the DB has no rows at all.
    The threshold gate has been removed — the LLM decides context sufficiency.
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

    docs, max_score = query_vector_logic_with_score(query_text, top_k=5, doc_id=doc_id)

    # Only treat as empty when the retriever itself signals no content was ever indexed.
    _RETRIEVAL_EMPTY = ("No content indexed.", "No relevant context found.")
    has_chunks = bool(docs) and not any(sentinel in docs for sentinel in _RETRIEVAL_EMPTY)

    print(f"[DEBUG][node_retrieve] Max cosine score : {max_score:.4f}")
    print(f"[DEBUG][node_retrieve] Has usable chunks: {has_chunks}")
    print(f"[DEBUG][node_retrieve] Context preview  : {docs[:200]}...")

    if not has_chunks:
        # DB is empty — nothing was ever indexed for this document.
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
    """Generates a grounded answer using the balanced document-grounded prompt.
    Always calls the LLM when chunks exist — the LLM decides context sufficiency."""
    print("--- NODE: GENERATING ANSWER ---")

    # Guard: skip LLM if retrieval returned nothing (DB was empty).
    if not state.get("is_relevant", True):
        print("-> Skipping LLM — no chunks were indexed for this document.")
        return {
            "answer": settings.DOCUMENT_NOT_RELEVANT_RESPONSE,
            "reflection_count": state.get("reflection_count", 0) + 1
        }

    # Balanced document-grounded system prompt.
    # The LLM decides whether the retrieved context is sufficient — no hard threshold.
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

    print(f"[DEBUG][node_answer] Prompt length: {len(system_prompt) + len(user_content)} chars")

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