import os
import tempfile
import pytest

from src.core.storage import StorageManager
from src.core.models import (
    Entity,
    EntityType,
    OwnershipEdge,
    RelationshipType,
    InvestigationGraph,
    VerificationResponse,
    EvidenceGrade,
    RiskFlag,
    AuditEntry
)


def test_storage_save_and_retrieve_investigation():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    try:
        storage = StorageManager(db_path=temp_db)

        entity = Entity(id="comp_test", name="Test Entity Ltd", entity_type=EntityType.COMPANY)
        graph = InvestigationGraph(
            investigation_id="inv_test_storage",
            seed_entity_id="comp_test",
            nodes=[entity],
            edges=[]
        )
        response = VerificationResponse(
            investigation_id="inv_test_storage",
            seed_entity=entity,
            ownership_graph=graph,
            risk_score=0.45,
            risk_flags=[RiskFlag.NOMINEE_FACTORY],
            ultimate_beneficial_owners=[],
            evidence_grade=EvidenceGrade.EVIDENCE,
            audit_log_id="audit_test_storage"
        )

        storage.save_investigation(response)
        loaded = storage.get_investigation("inv_test_storage")

        assert loaded is not None
        assert loaded.investigation_id == "inv_test_storage"
        assert loaded.seed_entity.name == "Test Entity Ltd"
        assert loaded.risk_score == 0.45
        assert RiskFlag.NOMINEE_FACTORY in loaded.risk_flags

        # Non-existent ID returns None
        assert storage.get_investigation("non_existent") is None
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_storage_save_and_retrieve_audit_trail():
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    try:
        storage = StorageManager(db_path=temp_db)

        entries = [
            AuditEntry(agent="Orchestrator", action="INIT", details={"step": 1}),
            AuditEntry(agent="RegistryCrawler", action="FETCH", details={"links": 2}),
        ]

        storage.save_audit_trail("audit_123", entries)
        retrieved = storage.get_audit_trail("audit_123")

        assert len(retrieved) == 2
        assert retrieved[0].agent == "Orchestrator"
        assert retrieved[0].details["step"] == 1
        assert retrieved[1].agent == "RegistryCrawler"
        assert retrieved[1].details["links"] == 2

        # Non-existent audit ID returns empty list
        assert storage.get_audit_trail("unknown_audit") == []

        # Pagination test
        paged = storage.get_audit_trail("audit_123", limit=1, offset=1)
        assert len(paged) == 1
        assert paged[0].agent == "RegistryCrawler"

        # Idempotency check: saving the same entries again must not create duplicates
        storage.save_audit_trail("audit_123", entries)
        retrieved_again = storage.get_audit_trail("audit_123")
        assert len(retrieved_again) == 2
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)

