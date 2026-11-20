"""
Unit tests for BigQuery Compliance Lake integration and API sync endpoint.
"""

import pytest
from fastapi.testclient import TestClient
from src.api.app import app, get_storage
from src.core.bigquery_client import BigQueryComplianceLake, DATASET_NAME
from src.agents.orchestrator import OrchestratorAgent
from src.core.models import VerificationRequest

client = TestClient(app, headers={"X-API-Key": "test-key"})


def test_bigquery_lake_sync_payload_generation():
    lake = BigQueryComplianceLake(project_id="kyb-intelligence-buildathon")

    mock_inv = {
        "investigation_id": "test_inv_bq_001",
        "entity_name": "Acme Holdings Ltd",
        "jurisdiction": "GB",
        "risk_assessment": {"rating": "LOW", "score": 0.15},
        "recommendation": "APPROVE",
        "evidence_grade": "FULL",
        "summary": "Clean entity structure.",
        "graph": {
            "nodes": [
                {"id": "node_1", "name": "Acme Holdings Ltd", "type": "COMPANY", "jurisdiction": "GB", "metadata": {}},
                {"id": "node_2", "name": "Jane Doe", "type": "INDIVIDUAL", "metadata": {"effective_percentage": 100.0}},
            ],
            "edges": [
                {"from_id": "node_2", "to_id": "node_1", "relationship_type": "BENEFICIAL_OWNER", "ownership_pct": 100.0}
            ]
        },
        "beneficial_owners": [{"entity_id": "node_2", "name": "Jane Doe"}]
    }

    mock_audit = [
        {
            "block_index": 0,
            "timestamp": "2026-11-20T12:00:00Z",
            "agent": "Orchestrator",
            "action": "START",
            "entry_hash": "sha256_mock_001",
            "prev_hash": "GENESIS_ROOT_0000000000000000",
            "details": {"query": "Acme"}
        }
    ]

    res = lake.sync_investigation(mock_inv, mock_audit)
    assert res["project_id"] == "kyb-intelligence-buildathon"
    assert res["dataset"] == DATASET_NAME
    assert res["investigation_id"] == "test_inv_bq_001"
    assert "rows_prepared" in res or "rows_inserted" in res


def test_bigquery_sync_api_endpoint(temp_storage):
    orchestrator = OrchestratorAgent(storage=temp_storage)
    req = VerificationRequest(entity_name="DEEP MIND TECHNOLOGIES LIMITED", jurisdiction="GB", max_depth=1)
    result = orchestrator.run_investigation(req)
    temp_storage.save_investigation(result)

    # Override app storage dependency to use temp_storage
    app.dependency_overrides[get_storage] = lambda: temp_storage
    try:
        inv_id = result.investigation_id
        response = client.post(f"/v1/investigation/{inv_id}/sync-bigquery")
        assert response.status_code == 200
        data = response.json()
        assert data["project_id"] == "kyb-intelligence-buildathon"
        assert data["dataset"] == "kyb_intelligence"
        assert data["investigation_id"] == inv_id
    finally:
        app.dependency_overrides.pop(get_storage, None)


def test_bigquery_sync_api_endpoint_not_found():
    response = client.post("/v1/investigation/non_existent_inv_999/sync-bigquery")
    assert response.status_code == 404
