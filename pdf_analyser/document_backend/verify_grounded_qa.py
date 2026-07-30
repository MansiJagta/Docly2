# verify_grounded_qa.py
#
# Empirical Verification Script for Grounded RAG Question Answering Pipeline.
#
# Verifies:
# 1. Configurable MIN_RELEVANCE_THRESHOLD and DOCUMENT_NOT_RELEVANT_RESPONSE settings.
# 2. Vector relevance score evaluation (query_vector_logic_with_score).
# 3. In-document questions: Relevance score >= threshold -> Grounded prompt & answer.
# 4. Out-of-document questions: Relevance score < threshold -> Skip LLM & return deterministic refusal.
# 5. LangGraph app_qa workflow end-to-end execution.

import os
import sys
import sqlite3
import numpy as np

# Add backend root to path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.core.config import settings
from app.ai.embeddings import index_vector_logic, query_vector_logic_with_score
from app.ai.state_qa import QAState
from app.ai.nodes_qa import node_retrieve, node_answer, node_reflect_qa
from app.ai.manager_qa import app_qa


def run_grounded_qa_verification():
    print("==================================================")
    print("[TEST] GROUNDED QA & RELEVANCE EVALUATION SUITE")
    print("==================================================")

    # 1. Verify Configuration
    print("\n1. Verifying Backend Configuration Settings...")
    print(f"   [OK] MIN_RELEVANCE_THRESHOLD: {settings.MIN_RELEVANCE_THRESHOLD}")
    print(f"   [OK] DOCUMENT_NOT_RELEVANT_RESPONSE:\n        '{settings.DOCUMENT_NOT_RELEVANT_RESPONSE}'")
    assert isinstance(settings.MIN_RELEVANCE_THRESHOLD, float)
    assert settings.MIN_RELEVANCE_THRESHOLD > 0.0
    assert "does not contain enough information" in settings.DOCUMENT_NOT_RELEVANT_RESPONSE

    # 2. Prepare Fresh Indexing DB  — use a SEPARATE test DB, never touch the real one.
    db_file = "document_vectors_test.db"
    if os.path.exists(db_file):
        try:
            os.remove(db_file)
        except OSError:
            pass

    print("\n2. Indexing Sample Document Chunks...")
    sample_chunks = [
        "Acme Corporation reported a net revenue of $45.2 million for Fiscal Year 2023, reflecting a 14% year-over-year increase.",
        "The company's primary software platform, DoclyAI, uses offline language models for zero-cloud data privacy compliance.",
        "Engineering headquarters are located in Zurich, Switzerland, with regional R&D operational facilities in Tokyo and Boston."
    ]

    from app.ai.embeddings import index_document_chunk as _idc
    for chunk in sample_chunks:
        _idc(chunk, doc_id=None, db_path=db_file)
    print(f"   [OK] Indexed {len(sample_chunks)} document chunks in local vector database.")

    # 3. Test Vector Relevance Scoring (In-Document vs Out-of-Document)
    print("\n3. Testing Vector Similarity Score Calculation...")

    in_doc_query = "What was Acme Corporation's net revenue for FY 2023?"
    context, in_score = query_vector_logic_with_score(in_doc_query, db_path=db_file)
    print(f"   [In-Doc Query] Score: {in_score:.4f} | Context Snippet: '{context[:80]}...'")
    assert in_score >= settings.MIN_RELEVANCE_THRESHOLD, f"In-doc score {in_score} must be >= {settings.MIN_RELEVANCE_THRESHOLD}"

    out_doc_query = "What is the average distance from Earth to planet Mars in astronomical units?"
    _, out_score = query_vector_logic_with_score(out_doc_query, db_path=db_file)
    print(f"   [Out-of-Doc Query] Score: {out_score:.4f}")
    assert out_score < settings.MIN_RELEVANCE_THRESHOLD, f"Out-of-doc score {out_score} must be < {settings.MIN_RELEVANCE_THRESHOLD}"

    # 4. Test LangGraph Node Behaviors
    print("\n4. Verifying LangGraph Node Behaviors...")

    # A) Out-of-Document QAState Execution
    state_out: QAState = {
        "question": out_doc_query,
        "file_id": "test_file",
        "retrieved_context": "",
        "conversation_context": None,
        "relevance_score": 0.0,
        "is_relevant": False,
        "answer": "",
        "critique": "",
        "reflection_count": 0,
        "history": []
    }

    ret_res = node_retrieve(state_out)
    print(f"   [node_retrieve] Output is_relevant: {ret_res['is_relevant']} | score: {ret_res['relevance_score']:.4f}")
    assert ret_res["is_relevant"] is False
    assert ret_res["answer"] == settings.DOCUMENT_NOT_RELEVANT_RESPONSE

    ans_res = node_answer(ret_res)
    print(f"   [node_answer] Output answer:\n        '{ans_res['answer']}'")
    assert ans_res["answer"] == settings.DOCUMENT_NOT_RELEVANT_RESPONSE

    aud_res = node_reflect_qa(ret_res)
    print(f"   [node_reflect_qa] Output critique: {aud_res['critique']}")
    assert aud_res["critique"] == "NO_ERRORS"

    # B) In-Document QAState Execution
    state_in: QAState = {
        "question": "Where are Acme's engineering headquarters?",
        "file_id": "test_file",
        "retrieved_context": "",
        "conversation_context": None,
        "relevance_score": 0.0,
        "is_relevant": False,
        "answer": "",
        "critique": "",
        "reflection_count": 0,
        "history": []
    }

    ret_in_res = node_retrieve(state_in)
    print(f"   [node_retrieve (In-Doc)] Output is_relevant: {ret_in_res['is_relevant']}")
    assert ret_in_res["is_relevant"] is True
    assert "Zurich" in ret_in_res["retrieved_context"]

    # 5. End-to-End LangGraph app_qa Execution Test
    print("\n5. Testing End-to-End LangGraph app_qa Graph Execution...")
    import uuid
    config = {"configurable": {"thread_id": f"test_thread_{uuid.uuid4().hex[:6]}"}}

    # Run Out-of-Document query through app_qa graph
    out_graph_input = {
        "question": "Who won the FIFA World Cup in 1998?",
        "file_id": "test_file",
        "reflection_count": 0,
        "history": []
    }

    out_final_state = {}
    for st in app_qa.stream(out_graph_input, config=config, stream_mode="values"):
        out_final_state = st

    print(f"   [Graph Out-of-Doc] Final Answer:\n        '{out_final_state.get('answer')}'")
    assert out_final_state.get("answer") == settings.DOCUMENT_NOT_RELEVANT_RESPONSE, "Out-of-doc query must return deterministic refusal"

    print("\n==================================================")
    print("[SUCCESS] ALL GROUNDED QA VERIFICATION TESTS PASSED!")
    print("==================================================")


if __name__ == "__main__":
    run_grounded_qa_verification()
