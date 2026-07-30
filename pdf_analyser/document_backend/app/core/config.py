# app/core/config.py
#
# Backend Configuration System
#
# Centralized settings for the application backend.
# The conversation_window_size setting defines the maximum number of
# conversation exchanges (1 exchange = 1 user question + 1 assistant response)
# retained in RAM memory by SessionConversationManager.
#
# It is intentionally configured on the backend and NOT exposed to the frontend UI.
#
# QA Decision Logic:
#   Retrieved document chunks are ALWAYS passed to the LLM.
#   The LLM — not a fixed numeric threshold — decides whether the retrieved
#   context is sufficient to answer the user's question.
#   A fallback response is returned ONLY when zero chunks are indexed.

import os


class Settings:
    # Maximum number of conversation exchanges in the sliding window.
    # 15 exchanges = 15 Questions + 15 Answers = 30 total messages.
    CONVERSATION_WINDOW_SIZE: int = int(os.getenv("CONVERSATION_WINDOW_SIZE", "15"))

    # Deterministic response returned when retrieval finds zero indexed chunks or below threshold relevance.
    DOCUMENT_NOT_RELEVANT_RESPONSE: str = (
        "The uploaded document does not contain enough information to answer this question."
    )

    # Minimum cosine relevance score required to consider a query relevant to the document
    MIN_RELEVANCE_THRESHOLD: float = float(os.getenv("MIN_RELEVANCE_THRESHOLD", "0.254"))

    # Application Info
    APP_TITLE: str = "Offline AI PDF Analyser"
    APP_VERSION: str = os.getenv("APP_VERSION", "1.0.0")


settings = Settings()
