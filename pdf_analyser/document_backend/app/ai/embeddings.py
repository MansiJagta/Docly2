# # from sentence_transformers import SentenceTransformer

# # class VectorEngine:
# #     def __init__(self):
# #         # This will download ~45MB on first run, then work offline
# #         self.model = SentenceTransformer('all-MiniLM-L6-v2')

# #     def create_embeddings(self, text_chunks):
# #         return self.model.encode(text_chunks)






# import sqlite3
# from sentence_transformers import SentenceTransformer
# from langchain.tools import tool

# class VectorEngine:
#     def __init__(self):
#         # Using a tiny 80MB model for CPU efficiency
#         self.model = SentenceTransformer('all-MiniLM-L6-v2')

#     @tool("vector_indexer")
#     def index_text(self, text: str):
#         """Converts text to embeddings and stores them in local SQLite database."""
#         embeddings = self.model.encode([text])[0]
        
#         # Connect to local SQLite file
#         conn = sqlite3.connect("document_vectors.db")
#         # Logic to save blob to sqlite-vec goes here
#         conn.close()
#         return "Successfully indexed in local vector store."








# import sqlite3
# from sentence_transformers import SentenceTransformer
# from langchain.tools import tool

# # Initialize model globally to avoid reloading in every tool call
# model = SentenceTransformer('all-MiniLM-L6-v2')

# @tool("vector_indexer")
# def index_vector_logic(text: str):
#     """Converts text to embeddings and stores them in local SQLite database."""
#     embeddings = model.encode([text])[0]
    
#     # Connect to your local SQLite-vec database
#     conn = sqlite3.connect("document_vectors.db")
#     # (Your existing SQL logic to insert vectors goes here)
#     conn.close()
#     return "Successfully indexed in local vector store."







import sqlite3
import struct
import numpy as np
import pickle
from sentence_transformers import SentenceTransformer
from langchain.tools import tool

# Initialize model globally
model = SentenceTransformer('all-MiniLM-L6-v2')

def get_db_connection(db_path="document_vectors.db"):
    """Creates a standard SQLite connection."""
    conn = sqlite3.connect(db_path)
    return conn

def migrate_add_document_id(db_path="document_vectors.db"):
    """
    One-time migration: adds 'document_id' column to document_chunks if missing.
    Safe to call on every startup — uses IF NOT EXISTS semantics via PRAGMA.
    """
    conn = get_db_connection(db_path)
    try:
        # Check existing columns
        cur = conn.execute("PRAGMA table_info(document_chunks)")
        columns = [row[1] for row in cur.fetchall()]
        if "document_id" not in columns:
            conn.execute("ALTER TABLE document_chunks ADD COLUMN document_id INTEGER")
            conn.commit()
            print("[MIGRATION] Added 'document_id' column to document_chunks.")
        else:
            print("[MIGRATION] 'document_id' column already exists. No action needed.")
    finally:
        conn.close()

def index_document_chunk(text: str, doc_id: int, db_path="document_vectors.db") -> str:
    """
    Converts text to embeddings and stores them with document_id in SQLite.
    This is the primary indexer — always call with a valid doc_id.
    """
    embedding = model.encode([text])[0]
    embedding_blob = embedding.tobytes()

    conn = get_db_connection(db_path)
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT,
                embedding BLOB,
                document_id INTEGER
            )
        ''')
        conn.execute(
            "INSERT INTO document_chunks (content, embedding, document_id) VALUES (?, ?, ?)",
            [text, embedding_blob, doc_id]
        )
        conn.commit()
        return f"Successfully indexed chunk for document_id={doc_id}."
    finally:
        conn.close()

@tool("vector_indexer")
def index_vector_logic(text: str):
    """
    Backward-compatible @tool wrapper.
    Converts text to embeddings and stores them in local SQLite database.
    NOTE: Does not set document_id — use index_document_chunk() for doc-scoped indexing.
    """
    embedding = model.encode([text])[0]
    embedding_blob = embedding.tobytes()

    conn = get_db_connection()
    try:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS document_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT,
                embedding BLOB,
                document_id INTEGER
            )
        ''')
        cur = conn.cursor()
        cur.execute("INSERT INTO document_chunks (content, embedding) VALUES (?, ?)", [text, embedding_blob])
        conn.commit()
        return f"Successfully indexed chunk in local store."
    finally:
        conn.close()

def query_vector_logic_with_score(query_input, db_path="document_vectors.db", top_k=5, doc_id=None):
    """
    Finds top-K relevant chunks using numpy cosine similarity.

    Parameters:
        query_input : str or dict — the user question (or {"query": "..."} dict)
        db_path     : path to the SQLite vector DB
        top_k       : number of top chunks to return
        doc_id      : int | None — when provided, restricts retrieval to that document only.
                      When None, retrieves from ALL documents (legacy behaviour).

    Returns:
        (context_text: str, max_score: float)
    """
    if isinstance(query_input, dict):
        query = query_input.get("query", "")
    else:
        query = str(query_input)

    # 1. Generate query embedding
    query_vec = model.encode([query])[0]

    conn = get_db_connection(db_path)
    try:
        # 2. Fetch chunks — filtered by document_id when provided
        if doc_id is not None:
            cur = conn.execute(
                "SELECT content, embedding FROM document_chunks WHERE document_id = ?",
                (doc_id,)
            )
        else:
            cur = conn.execute("SELECT content, embedding FROM document_chunks")

        rows = cur.fetchall()

        if not rows:
            return ("No content indexed.", 0.0)

        # 3. Compute cosine similarities in memory
        scores = []
        for content, emb_blob in rows:
            doc_vec = np.frombuffer(emb_blob, dtype=np.float32)

            norm_q = np.linalg.norm(query_vec)
            norm_d = np.linalg.norm(doc_vec)
            if norm_q == 0 or norm_d == 0:
                score = 0.0
            else:
                score = float(np.dot(query_vec, doc_vec) / (norm_q * norm_d))

            scores.append((score, content))

        # 4. Sort and return top-K
        scores.sort(key=lambda x: x[0], reverse=True)
        top_chunks = scores[:top_k]

        max_score = top_chunks[0][0] if top_chunks else 0.0
        context = "\n---\n".join([item[1] for item in top_chunks])

        return (context if context else "No relevant context found.", max_score)
    finally:
        conn.close()

@tool("vector_retriever")
def query_vector_logic(query: str):
    """
    Finds top-5 relevant chunks using numpy cosine similarity (no document filter).
    """
    context, _ = query_vector_logic_with_score(query, top_k=5)
    return context

def query_vector_logic_detailed(query_input, db_path="document_vectors.db", top_k=5, doc_id=None):
    """
    Finds top-K relevant chunks using numpy cosine similarity, returning full details.
    """
    if isinstance(query_input, dict):
        query = query_input.get("query", "")
    else:
        query = str(query_input)

    # 1. Generate query embedding
    query_vec = model.encode([query])[0]

    conn = get_db_connection(db_path)
    try:
        # 2. Fetch chunks — filtered by document_id when provided
        if doc_id is not None:
            cur = conn.execute(
                "SELECT id, content, embedding FROM document_chunks WHERE document_id = ?",
                (doc_id,)
            )
        else:
            cur = conn.execute("SELECT id, content, embedding FROM document_chunks")

        rows = cur.fetchall()

        if not rows:
            return {
                "context": "No content indexed.",
                "max_score": 0.0,
                "chunks": [],
                "total_chunks_scanned": 0
            }

        # 3. Compute cosine similarities in memory
        scores = []
        for chunk_id, content, emb_blob in rows:
            doc_vec = np.frombuffer(emb_blob, dtype=np.float32)

            norm_q = np.linalg.norm(query_vec)
            norm_d = np.linalg.norm(doc_vec)
            if norm_q == 0 or norm_d == 0:
                score = 0.0
            else:
                score = float(np.dot(query_vec, doc_vec) / (norm_q * norm_d))

            scores.append((score, chunk_id, content))

        # 4. Sort and return top-K
        scores.sort(key=lambda x: x[0], reverse=True)
        top_chunks = scores[:top_k]

        max_score = top_chunks[0][0] if top_chunks else 0.0
        context = "\n---\n".join([item[2] for item in top_chunks])

        chunks_details = [{"id": item[1], "score": item[0], "content": item[2]} for item in top_chunks]

        return {
            "context": context if context else "No relevant context found.",
            "max_score": max_score,
            "chunks": chunks_details,
            "total_chunks_scanned": len(rows)
        }
    finally:
        conn.close()