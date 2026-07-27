"""
reindex_all_documents.py
========================
One-time migration script.

Runs OUTSIDE the FastAPI server (no server needed).

What it does:
  1. Reads all 'completed' documents from app.db.
  2. Clears ALL rows in document_chunks (including the 4 orphaned Acme Corp demo rows).
  3. For each document, extracts full text via PyPDFLoader.
  4. Splits into chunks via RecursiveCharacterTextSplitter (500 chars, 50 overlap).
  5. Indexes every chunk via index_document_chunk() with the correct document_id.

Run once from the document_backend directory:
    .\\venv\\Scripts\\python.exe reindex_all_documents.py

Safe to re-run — each run clears and rewrites all chunks.
"""

import sys, os

# Ensure the project root is on the path so app.* imports work
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sqlite3
import re
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.ai.embeddings import index_document_chunk, get_db_connection, migrate_add_document_id


def clean_pdf_text(text: str) -> str:
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^\x00-\x7F]+', ' ', text)
    return text.strip()


def main():
    print("=" * 60)
    print("ONE-TIME REINDEX MIGRATION")
    print("=" * 60)

    # 1. Ensure document_id column exists
    migrate_add_document_id()

    # 2. Clear ALL existing chunks (removes orphaned demo data too)
    vec_conn = get_db_connection()
    try:
        old_count = vec_conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
        vec_conn.execute("DELETE FROM document_chunks")
        vec_conn.commit()
        print(f"\n[CLEANUP] Deleted {old_count} stale rows from document_chunks.")
    finally:
        vec_conn.close()

    # 3. Load all completed documents from app.db
    app_conn = sqlite3.connect("app.db")
    try:
        # The table is named 'document' (not 'documents')
        rows = app_conn.execute(
            "SELECT id, filename, path FROM document WHERE status = 'completed' ORDER BY id"
        ).fetchall()
    finally:
        app_conn.close()

    print(f"\n[REINDEX] Found {len(rows)} completed documents to reindex.")

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", ". ", " ", ""]
    )

    total_chunks = 0
    failed_docs = []

    for doc_id, filename, path in rows:
        print(f"\n  Processing: [{doc_id}] {filename}")

        if not path or not os.path.exists(path):
            print(f"    SKIP — file not found on disk: {path}")
            failed_docs.append((doc_id, filename, "file not found"))
            continue

        try:
            # Extract text
            loader = PyPDFLoader(path)
            pages = loader.load()
            full_text = " ".join([p.page_content for p in pages])
            cleaned = clean_pdf_text(full_text)
            print(f"    Extracted: {len(cleaned)} characters")

            if not cleaned.strip():
                print(f"    SKIP — no text extracted (may be image-only PDF)")
                failed_docs.append((doc_id, filename, "no extractable text"))
                continue

            # Chunk
            chunks = text_splitter.split_text(cleaned)
            non_empty = [c.strip() for c in chunks if c.strip()]
            print(f"    Chunks: {len(non_empty)}")

            # Index each chunk with document_id
            for chunk_text in non_empty:
                index_document_chunk(chunk_text, doc_id=doc_id)

            total_chunks += len(non_empty)
            print(f"    Indexed {len(non_empty)} chunks for document_id={doc_id}  OK")

        except Exception as e:
            print(f"    ERROR: {e}")
            failed_docs.append((doc_id, filename, str(e)))

    print()
    print("=" * 60)
    print("REINDEX COMPLETE")
    print("=" * 60)
    print(f"  Total chunks indexed : {total_chunks}")
    print(f"  Documents succeeded  : {len(rows) - len(failed_docs)}")
    print(f"  Documents failed     : {len(failed_docs)}")
    if failed_docs:
        print("\nFailed documents:")
        for doc_id, fname, reason in failed_docs:
            print(f"  [{doc_id}] {fname} — {reason}")

    # Final verification
    print()
    print("VERIFICATION: document_chunks DB state after reindex")
    vc = get_db_connection()
    try:
        by_doc = vc.execute(
            "SELECT document_id, COUNT(*) FROM document_chunks GROUP BY document_id ORDER BY document_id"
        ).fetchall()
        null_count = vc.execute(
            "SELECT COUNT(*) FROM document_chunks WHERE document_id IS NULL"
        ).fetchone()[0]
        total = vc.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]
        print(f"  Total rows : {total}")
        print(f"  NULL doc_id: {null_count}  (must be 0)")
        print(f"  Per document:")
        for r in by_doc:
            print(f"    document_id={r[0]}  chunks={r[1]}")
    finally:
        vc.close()

    if null_count > 0:
        print("\nWARNING: Some chunks still have NULL document_id!")
    else:
        print("\nAll chunks have valid document_id. Retrieval scoping is ready.")


if __name__ == "__main__":
    main()
