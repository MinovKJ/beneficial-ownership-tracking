import json
import sqlite3
from typing import Optional, List, Dict, Any, Generator
from contextlib import contextmanager

from src.core.models import VerificationResponse, AuditEntry


class StorageManager:
    """
    Persistent SQLite storage for investigations and compliance audit logs.
    Ensures state survives process restarts and supports concurrent reads.
    """

    def __init__(self, db_path: str = "investigations.db"):
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    seed_entity_id TEXT NOT NULL,
                    risk_score REAL NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    audit_log_id TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details_json TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_log_id ON audit_logs(audit_log_id)
            """)
            conn.commit()

    def save_investigation(self, response: VerificationResponse) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigations (investigation_id, seed_entity_id, risk_score, data_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    response.investigation_id,
                    response.seed_entity.id,
                    response.risk_score,
                    response.model_dump_json()
                )
            )
            conn.commit()

    def get_investigation(self, investigation_id: str) -> Optional[VerificationResponse]:
        with self._connection() as conn:
            cur = conn.execute(
                "SELECT data_json FROM investigations WHERE investigation_id = ?",
                (investigation_id,)
            )
            row = cur.fetchone()
            if not row:
                return None
            return VerificationResponse.model_validate_json(row["data_json"])

    def save_audit_trail(self, audit_log_id: str, entries: List[AuditEntry]) -> None:
        with self._connection() as conn:
            conn.executemany(
                """
                INSERT INTO audit_logs (audit_log_id, timestamp, agent, action, details_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        audit_log_id,
                        entry.timestamp,
                        entry.agent,
                        entry.action,
                        json.dumps(entry.details)
                    )
                    for entry in entries
                ]
            )
            conn.commit()

    def get_audit_trail(self, audit_log_id: str) -> List[AuditEntry]:
        with self._connection() as conn:
            cur = conn.execute(
                "SELECT timestamp, agent, action, details_json FROM audit_logs WHERE audit_log_id = ? ORDER BY rowid ASC",
                (audit_log_id,)
            )
            rows = cur.fetchall()
            return [
                AuditEntry(
                    timestamp=row["timestamp"],
                    agent=row["agent"],
                    action=row["action"],
                    details=json.loads(row["details_json"])
                )
                for row in rows
            ]
