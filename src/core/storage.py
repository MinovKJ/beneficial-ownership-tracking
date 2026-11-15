import json
import logging
import sqlite3
from contextlib import contextmanager
from typing import Generator, List, Optional

from src.core.models import AuditEntry, VerificationResponse

logger = logging.getLogger(__name__)


class StorageManager:
    """
    Persistent SQLite storage for investigations and compliance audit logs.

    Design decisions:
    - WAL journal mode: allows concurrent readers with a single writer; prevents
      deadlocks when the FastAPI event loop issues concurrent read requests.
    - Audit log uniqueness: enforced by (audit_log_id, agent, action, timestamp)
      composite unique index, preventing duplicate entries if save_audit_trail is
      accidentally called more than once for the same log.
    - Investigations use INSERT OR REPLACE for idempotency.
    """

    def __init__(self, db_path: str = "investigations.db") -> None:
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # WAL mode: safe for concurrent readers under a single writer.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS investigations (
                    investigation_id TEXT PRIMARY KEY,
                    seed_entity_id   TEXT NOT NULL,
                    risk_score       REAL NOT NULL,
                    data_json        TEXT NOT NULL,
                    created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_log_id  TEXT    NOT NULL,
                    timestamp     TEXT    NOT NULL,
                    agent         TEXT    NOT NULL,
                    action        TEXT    NOT NULL,
                    details_json  TEXT    NOT NULL
                )
            """)
            # Prevents duplicate audit rows if save_audit_trail is called twice.
            conn.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_audit_unique
                ON audit_logs(audit_log_id, agent, action, timestamp)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_audit_log_id
                ON audit_logs(audit_log_id)
            """)
            conn.commit()

    def save_investigation(self, response: VerificationResponse) -> None:
        with self._connection() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO investigations
                    (investigation_id, seed_entity_id, risk_score, data_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    response.investigation_id,
                    response.seed_entity.id,
                    response.risk_score,
                    response.model_dump_json(),
                ),
            )
            conn.commit()

    def get_investigation(self, investigation_id: str) -> Optional[VerificationResponse]:
        with self._connection() as conn:
            cur = conn.execute(
                "SELECT data_json FROM investigations WHERE investigation_id = ?",
                (investigation_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return VerificationResponse.model_validate_json(row["data_json"])

    def save_audit_trail(self, audit_log_id: str, entries: List[AuditEntry]) -> None:
        """
        Persists audit entries. Duplicate rows (same log_id + agent + action + timestamp)
        are silently ignored via INSERT OR IGNORE to maintain idempotency.
        """
        with self._connection() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO audit_logs
                    (audit_log_id, timestamp, agent, action, details_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        audit_log_id,
                        entry.timestamp,
                        entry.agent,
                        entry.action,
                        json.dumps(entry.details),
                    )
                    for entry in entries
                ],
            )
            conn.commit()

    def get_audit_trail(self, audit_log_id: str) -> List[AuditEntry]:
        with self._connection() as conn:
            cur = conn.execute(
                """
                SELECT timestamp, agent, action, details_json
                FROM audit_logs
                WHERE audit_log_id = ?
                ORDER BY rowid ASC
                """,
                (audit_log_id,),
            )
            return [
                AuditEntry(
                    timestamp=row["timestamp"],
                    agent=row["agent"],
                    action=row["action"],
                    details=json.loads(row["details_json"]),
                )
                for row in cur.fetchall()
            ]

