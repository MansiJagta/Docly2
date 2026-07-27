from typing import Annotated, List, TypedDict, Optional
import operator

class QAState(TypedDict):
    question: str
    file_id: str                  # To find vectors in sqlite-vec
    retrieved_context: str        # Chunks from the PDF
    conversation_context: Optional[str] # In-RAM Session Conversation Memory context
    relevance_score: float        # Cosine similarity relevance score of top retrieved chunk
    is_relevant: bool             # Relevance threshold evaluation flag
    answer: str                   # The current generated answer
    critique: str                 # Feedback from Reflector
    reflection_count: int         # Loop counter
    # Annotated list to store the chat history in the checkpoint
    history: Annotated[List[dict], operator.add]