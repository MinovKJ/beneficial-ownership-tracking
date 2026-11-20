"""
BigQuery Enterprise Compliance Lake Client
Manages streaming export of KYB investigations, graph topologies, and
cryptographically chained audit logs to Google Cloud BigQuery.
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("aegis.bigquery")

# Target dataset and tables in Google Cloud BigQuery
DATASET_NAME = "kyb_intelligence"
TABLE_INVESTIGATIONS = "investigations"
TABLE_AUDIT_TRAIL = "audit_trail"
TABLE_ENTITIES = "entities"


class BigQueryComplianceLake:
    """Enterprise Google Cloud BigQuery client for KYB compliance ingestion."""

    def __init__(self, project_id: Optional[str] = None):
        self.project_id = project_id or os.getenv("GCP_PROJECT_ID", "kyb-intelligence-buildathon")
        self.dataset_id = f"{self.project_id}.{DATASET_NAME}"
        self._client = None
        self._init_attempted = False

    def _get_client(self):
        """Lazy-initializes BigQuery client with ADC credentials."""
        if not self._init_attempted:
            self._init_attempted = True
            try:
                from google.cloud import bigquery
                self._client = bigquery.Client(project=self.project_id)
                logger.info(f"BigQuery client initialized for project {self.project_id}")
            except Exception as e:
                logger.warning(
                    f"BigQuery live client initialization deferred: {e}. "
                    "Running in local export readiness mode."
                )
                self._client = None
        return self._client

    def sync_investigation(
        self,
        investigation: Dict[str, Any],
        audit_trail: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Synchronizes an investigation result and its cryptographic audit chain
        to Google Cloud BigQuery tables.
        """
        inv_id = investigation.get("investigation_id", "UNKNOWN")
        created_at_dt = datetime.now(timezone.utc)
        created_at_iso = created_at_dt.isoformat()

        # 1. Format Investigation Row
        graph_data = investigation.get("graph", {})
        nodes = graph_data.get("nodes", []) if isinstance(graph_data, dict) else []
        edges = graph_data.get("edges", []) if isinstance(graph_data, dict) else []
        ubos = investigation.get("beneficial_owners", [])
        risk_data = investigation.get("risk_assessment", {})

        investigation_row = {
            "investigation_id": inv_id,
            "target_entity_name": investigation.get("entity_name", "Unknown Entity"),
            "jurisdiction": investigation.get("jurisdiction", "GLOBAL"),
            "risk_rating": risk_data.get("rating", "LOW"),
            "risk_score": float(risk_data.get("score", 0.0)),
            "recommendation": investigation.get("recommendation", "MANUAL_REVIEW"),
            "ubo_count": len(ubos),
            "entities_traversed": len(nodes),
            "relationships_traversed": len(edges),
            "evidence_grade": investigation.get("evidence_grade", "FULL"),
            "genesis_hash": audit_trail[0].get("prev_hash") if audit_trail else "GENESIS_ROOT_0000000000000000",
            "latest_audit_hash": audit_trail[-1].get("entry_hash") if audit_trail else None,
            "summary": investigation.get("summary", ""),
            "created_at": created_at_iso,
            "raw_payload": json.dumps(investigation, default=str),
        }

        # 2. Format Audit Trail Rows
        audit_rows = []
        if audit_trail:
            for idx, entry in enumerate(audit_trail):
                audit_rows.append({
                    "investigation_id": inv_id,
                    "block_index": idx,
                    "timestamp": entry.get("timestamp", created_at_iso),
                    "agent": entry.get("agent", "System"),
                    "action": entry.get("action", "UNKNOWN"),
                    "entry_hash": entry.get("entry_hash", ""),
                    "prev_hash": entry.get("prev_hash", ""),
                    "details_json": json.dumps(entry.get("details", {}), default=str),
                })

        # 3. Format Discovered Entities Rows
        entity_rows = []
        ubo_ids = {u.get("entity_id") for u in ubos if isinstance(u, dict)}
        for node in nodes:
            n_id = node.get("id") or node.get("entity_id", "")
            meta = node.get("metadata", {})
            entity_rows.append({
                "investigation_id": inv_id,
                "entity_id": n_id,
                "name": node.get("name", ""),
                "entity_type": node.get("type", "COMPANY"),
                "jurisdiction": node.get("jurisdiction") or meta.get("jurisdiction", ""),
                "is_sanctioned": bool(meta.get("sanctions_match", False)),
                "is_ubo": n_id in ubo_ids,
                "effective_ownership_pct": float(meta.get("effective_percentage", 0.0)),
                "provenance": meta.get("provenance", "Corporate Registry"),
                "created_at": created_at_iso,
            })

        # 4. Attempt BigQuery Streaming Insert
        client = self._get_client()
        if client:
            try:
                table_inv = f"{self.dataset_id}.{TABLE_INVESTIGATIONS}"
                table_aud = f"{self.dataset_id}.{TABLE_AUDIT_TRAIL}"
                table_ent = f"{self.dataset_id}.{TABLE_ENTITIES}"

                err1 = client.insert_rows_json(table_inv, [investigation_row])
                err2 = client.insert_rows_json(table_aud, audit_rows) if audit_rows else []
                err3 = client.insert_rows_json(table_ent, entity_rows) if entity_rows else []

                total_errors = (err1 or []) + (err2 or []) + (err3 or [])
                if not total_errors:
                    return {
                        "status": "synced",
                        "project_id": self.project_id,
                        "dataset": DATASET_NAME,
                        "investigation_id": inv_id,
                        "rows_inserted": {
                            TABLE_INVESTIGATIONS: 1,
                            TABLE_AUDIT_TRAIL: len(audit_rows),
                            TABLE_ENTITIES: len(entity_rows),
                        },
                        "console_url": f"https://console.cloud.google.com/bigquery?project={self.project_id}&p={self.project_id}&d={DATASET_NAME}",
                    }
                else:
                    logger.warning(f"BigQuery streaming errors: {total_errors}")
            except Exception as e:
                logger.error(f"Live BigQuery stream error: {e}")

        # Fallback / Local Demonstration Ready Response
        return {
            "status": "ready_to_stream",
            "project_id": self.project_id,
            "dataset": DATASET_NAME,
            "investigation_id": inv_id,
            "rows_prepared": {
                TABLE_INVESTIGATIONS: 1,
                TABLE_AUDIT_TRAIL: len(audit_rows),
                TABLE_ENTITIES: len(entity_rows),
            },
            "console_url": f"https://console.cloud.google.com/bigquery?project={self.project_id}&p={self.project_id}&d={DATASET_NAME}",
            "note": "BigQuery schema & rows prepared. Run `scripts/bigquery_schema.sql` in BigQuery Studio to activate live tables.",
        }


# Global singleton instance
bigquery_lake = BigQueryComplianceLake()
