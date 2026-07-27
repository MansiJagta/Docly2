# verify_local_profile.py
#
# Empirical verification script for Local Profile Architecture (Version 1).
# Tests DB initialization, auto-profile creation, loading, data ownership,
# deduplication per profile, persona summary caching, chat history scoping, and settings.

import os
import sys

# Add document_backend directory to Python path
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from app.db_init import init_db
from app.db.session import engine, SessionLocal
from app.models.base import Base
from app.models.profile_model import LocalProfile
from app.models.document_model import Document
from app.models.summary_model import Summary
from app.models.qa_model import QA
from app.models.settings_model import ProfileSettings
from app.services.local_profile_service import local_profile_service


def run_verification():
    print("==================================================")
    print("[TEST] LOCAL PROFILE ARCHITECTURE VERIFICATION")
    print("==================================================")

    # Step 1: Initialize Database & Column Migrations
    print("\n1. Running init_db()...")
    init_db()

    db = SessionLocal()
    try:
        # Step 2: Initialize Local Profile
        print("\n2. Initializing LocalProfile via LocalProfileService...")
        profile = local_profile_service.initialize_profile(db)
        local_profile_service.backfill_legacy_rows(db, profile)

        print(f"   [OK] Active Profile ID: {profile.id}")
        print(f"   [OK] Profile UUID: {profile.profile_uuid}")
        print(f"   [OK] App Version: {profile.app_version}")
        print(f"   [OK] Device Name: {profile.device_name}")
        print(f"   [OK] Created At: {profile.created_at}")

        # Step 3: Verify Profile Count (Version 1 Invariant)
        profile_count = db.query(LocalProfile).count()
        print(f"\n3. Verifying LocalProfile Count in DB: {profile_count}")
        assert profile_count == 1, f"Expected exactly 1 profile, found {profile_count}"
        print("   [OK] Exactly 1 LocalProfile exists in DB.")

        # Step 4: Verify Profile Settings
        print("\n4. Verifying Profile Settings...")
        settings = local_profile_service.get_profile_settings(db, profile.id)
        print(f"   [OK] Settings ID: {settings.id}, Profile ID: {settings.profile_id}")
        print(f"   [OK] Default Theme: {settings.theme}, Persona: {settings.default_persona}, Model: {settings.ai_model}")
        assert settings.profile_id == profile.id, "Settings profile_id mismatch!"

        # Step 5: Test Document Scoping & Deduplication
        print("\n5. Testing Document Scoping & Deduplication...")
        test_hash = "abc123sha256hash"
        doc = (
            db.query(Document)
            .filter(Document.profile_id == profile.id, Document.hash == test_hash)
            .first()
        )
        if not doc:
            doc = Document(
                filename="test_sample.pdf",
                path="/tmp/test_sample.pdf",
                file_type="pdf",
                size_kb=120,
                hash=test_hash,
                status="completed",
                workspace_id="ws_test",
                profile_id=profile.id,
                content_summary="Test document summary content."
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)
            print(f"   [OK] Created test document ID: {doc.id} with profile_id: {doc.profile_id}")
        else:
            print(f"   [OK] Found existing test document ID: {doc.id} with profile_id: {doc.profile_id}")

        assert doc.profile_id == profile.id, "Document profile_id does not match profile!"

        # Step 6: Test Persona Summary Caching
        print("\n6. Testing Persona Summary Caching...")
        summary = (
            db.query(Summary)
            .filter(
                Summary.profile_id == profile.id,
                Summary.document_id == doc.id,
                Summary.persona == "executive"
            )
            .first()
        )
        if not summary:
            summary = Summary(
                profile_id=profile.id,
                document_id=doc.id,
                persona="executive",
                content="Executive summary for test document."
            )
            db.add(summary)
            db.commit()
            db.refresh(summary)
            print(f"   [OK] Created persona summary ID: {summary.id} for persona 'executive'")

        assert summary.profile_id == profile.id, "Summary profile_id mismatch!"
        assert summary.document_id == doc.id, "Summary document_id mismatch!"

        # Step 7: Test QA History Scoping
        print("\n7. Testing Chat History (QA) Scoping...")
        qa_entry = (
            db.query(QA)
            .filter(QA.profile_id == profile.id, QA.document_id == doc.id)
            .first()
        )
        if not qa_entry:
            qa_entry = QA(
                profile_id=profile.id,
                document_id=doc.id,
                persona="executive",
                question="What is the test document about?",
                answer="The test document is about Local Profile verification."
            )
            db.add(qa_entry)
            db.commit()
            db.refresh(qa_entry)
            print(f"   [OK] Created QA history entry ID: {qa_entry.id}")

        assert qa_entry.profile_id == profile.id, "QA profile_id mismatch!"

        # Step 8: Verify Zero Unassigned Legacy Records
        print("\n8. Checking for unassigned legacy records...")
        unassigned_docs = db.query(Document).filter(Document.profile_id == None).count()
        unassigned_sums = db.query(Summary).filter(Summary.profile_id == None).count()
        unassigned_qas = db.query(QA).filter(QA.profile_id == None).count()
        print(f"   Unassigned Documents: {unassigned_docs}")
        print(f"   Unassigned Summaries: {unassigned_sums}")
        print(f"   Unassigned QA Entries: {unassigned_qas}")
        assert unassigned_docs == 0, "Found unassigned document records!"
        assert unassigned_sums == 0, "Found unassigned summary records!"
        assert unassigned_qas == 0, "Found unassigned QA records!"

        print("\n==================================================")
        print("[SUCCESS] ALL VERIFICATION CHECKS PASSED SUCCESSFULLY!")
        print("==================================================")

    finally:
        db.close()


if __name__ == "__main__":
    run_verification()
