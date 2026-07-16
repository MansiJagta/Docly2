import asyncio
import os
import sys

# Add the project root to sys.path
sys.path.append(os.getcwd())

from app.db.session import SessionLocal, engine
from app.models.base import Base
import app.models.document_model
import app.models.profile_model
import app.models.qa_model
from app.models.document_model import Document
from app.utils.processor import process_sequential

# Ensure all tables are known to Base.metadata
Base.metadata.create_all(bind=engine)

async def trigger_recovery():
    db = SessionLocal()
    try:
        # Find documents we just set to 'processing' but that aren't actually running
        # (Since we just manually updated the DB status)
        docs = db.query(Document).filter(Document.status == 'processing', Document.content_summary == None).all()
        print(f"Found {len(docs)} documents to re-process.")
        
        for doc in docs:
            print(f"Triggering processing for: {doc.filename} (ID: {doc.id})")
            # We run them one by one to respect the AI_LOCK within process_sequential
            await process_sequential(doc.id)
            print(f"Finished triggering/processing for: {doc.filename}")
            
    except Exception as e:
        print(f"Recovery script failed: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    asyncio.run(trigger_recovery())
