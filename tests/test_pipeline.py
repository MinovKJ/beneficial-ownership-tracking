import pytest
from fastapi.testclient import TestClient
from src.api.app import app
from src.agents.orchestrator import OrchestratorAgent
from src.core.models import VerificationRequest, EvidenceGrade, RiskFlag

client = TestClient(app)

def test_health_endpoint():
    response = client.get("/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "beneficial-ownership-intelligence"

def test_orchestrator_panama_leak_traversal():
    orchestrator = OrchestratorAgent()
    request = VerificationRequest(
        entity_name="Brockville Corporation Ltd",
        jurisdiction="VG",
        max_depth=3
    )

    response = orchestrator.run_investigation(request)

    assert response.investigation_id.startswith("inv_")
    assert response.seed_entity.name == "Brockville Corporation Ltd"
    
    # Verify graph traversal populated nodes and edges
    assert len(response.ownership_graph.nodes) >= 3
    assert len(response.ownership_graph.edges) >= 2
    
    # Verify risk flags triggered by circular loop and nominee factory
    assert RiskFlag.NOMINEE_FACTORY in response.risk_flags
    assert RiskFlag.CIRCULAR_OWNERSHIP in response.risk_flags
    assert response.risk_score > 0.50

    # Verify UBO identified
    ubo_names = [u.name for u in response.ultimate_beneficial_owners]
    assert "Johan A. Smyth" in ubo_names

    # Verify audit trail entries were created
    assert len(orchestrator.audit_log) > 0

def test_api_verify_entity():
    payload = {
        "entity_name": "Brockville Corporation Ltd",
        "jurisdiction": "VG",
        "max_depth": 3
    }
    response = client.post("/v1/verify-entity", json=payload)
    assert response.status_code == 200
    data = response.json()
    
    assert "investigation_id" in data
    assert data["seed_entity"]["name"] == "Brockville Corporation Ltd"
    assert len(data["ownership_graph"]["edges"]) > 0
    assert "audit_log_id" in data

    # Test retrieving audit trail
    audit_id = data["audit_log_id"]
    audit_response = client.get(f"/v1/audit/{audit_id}")
    assert audit_response.status_code == 200
    audit_data = audit_response.json()
    assert len(audit_data) > 0
