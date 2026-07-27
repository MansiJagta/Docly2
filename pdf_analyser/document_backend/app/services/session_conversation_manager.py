# app/services/session_conversation_manager.py
#
# SessionConversationManager — single owner of in-RAM Session Conversation Memory.
#
# Design Principles:
# 1. TEMPORARY & IN-RAM ONLY. Never written to SQLite, FAISS, JSON, Pickle, Redis, or disk files.
# 2. Bounded Sliding Window using collections.deque(maxlen=N * 2) where N is window_exchanges.
# 3. Automatic O(1) FIFO eviction when capacity is reached.
# 4. Document remains the sole source of factual truth; conversation memory is only used
#    to resolve conversational anaphora and references (e.g. "it", "that section", "previous answer").
# 5. Business logic MUST NOT store or manipulate conversation memory directly.

import logging
from collections import deque
from dataclasses import dataclass
from typing import Dict, Optional
from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Message:
    role: str       # "user" or "assistant"
    content: str


class ConversationSession:
    """
    Represents an active in-RAM conversation for a specific document / session.
    Bounded sliding window of max_exchanges (User Question + Assistant Response = 1 Exchange).
    """
    def __init__(self, max_exchanges: int = 15):
        self.max_exchanges = max_exchanges
        # maxlen is max_exchanges * 2 messages (user + assistant per exchange)
        self.messages: deque[Message] = deque(maxlen=max_exchanges * 2)

    def append_user_message(self, content: str) -> None:
        self.messages.append(Message(role="user", content=content))

    def append_assistant_message(self, content: str) -> None:
        self.messages.append(Message(role="assistant", content=content))

    def get_formatted_context(self) -> str:
        """Format recent conversation history as contextual string for LLM prompt."""
        if not self.messages:
            return ""
        formatted = []
        for msg in self.messages:
            role_label = "User" if msg.role == "user" else "Assistant"
            formatted.append(f"{role_label}: {msg.content}")
        return "\n".join(formatted)

    def clear(self) -> None:
        self.messages.clear()

    @property
    def exchange_count(self) -> int:
        """Returns the current number of conversation exchanges (User + Assistant pairs)."""
        return (len(self.messages) + 1) // 2


class SessionConversationManager:
    """
    Singleton manager for in-RAM Session Conversation Memory across document sessions.
    Business logic must NEVER access or manipulate conversation memory directly.
    """

    def __init__(self, default_window_size: Optional[int] = None):
        self._window_size = default_window_size or settings.CONVERSATION_WINDOW_SIZE
        # In-RAM map: session_id -> ConversationSession
        self._sessions: Dict[str, ConversationSession] = {}

    def get_or_create_session(self, session_id: str) -> ConversationSession:
        if session_id not in self._sessions:
            self._sessions[session_id] = ConversationSession(max_exchanges=self._window_size)
        return self._sessions[session_id]

    def initialize_session(self, session_id: str) -> ConversationSession:
        """
        Creates or resets an in-RAM conversation session.
        Called when a document is opened or when chat session is restarted.
        """
        session = ConversationSession(max_exchanges=self._window_size)
        self._sessions[session_id] = session
        logger.info(f"Initialized in-RAM conversation session: {session_id}")
        return session

    def append_user_message(self, session_id: str, message: str) -> None:
        """Append user question to RAM sliding window."""
        session = self.get_or_create_session(session_id)
        session.append_user_message(message)

    def append_assistant_message(self, session_id: str, message: str) -> None:
        """Append assistant response to RAM sliding window."""
        session = self.get_or_create_session(session_id)
        session.append_assistant_message(message)

    def get_conversation_context(self, session_id: str) -> str:
        """Returns formatted sliding window conversation context for LLM prompt."""
        if session_id not in self._sessions:
            return ""
        return self._sessions[session_id].get_formatted_context()

    def clear_conversation(self, session_id: str) -> None:
        """Clears memory for a given session."""
        if session_id in self._sessions:
            self._sessions[session_id].clear()

    def reset_session(self, session_id: str) -> None:
        """Removes session entirely from RAM."""
        self._sessions.pop(session_id, None)

    def current_conversation_size(self, session_id: str) -> int:
        """Returns the current number of conversation exchanges in the sliding window."""
        if session_id not in self._sessions:
            return 0
        return self._sessions[session_id].exchange_count

    def conversation_window_capacity(self, session_id: Optional[str] = None) -> int:
        """Returns the max allowed exchanges in the sliding window."""
        return self._window_size


# Global singleton instance
session_conversation_manager = SessionConversationManager()
