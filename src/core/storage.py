import json
import logging
import sqlite3
from contextlib import contextmanager
from threading import Lock
from typing import Generator, List, Optional

from src.config import settings
from src.core.models import AuditEntry, VerificationResponse

logger = logging.getLogger(__name__)

# Global lock to synchronize writes across threads and prevent SQLite write concurrency issues
_sqlite_write_lock = Lock()

# Maximum serialized investigation size (50MB) to prevent database bloat
MAX_INVESTIGATION_JSON_BYTES = 50_000_000


class StorageManager:
    """
    Persistent SQLite storage for investigations and compliance audit logs.

    Design decisions:
    - WAL journal mode: PRAGMA journal_mode=WAL is set during initialization and
      persists in the database header. It allows concurrent readers alongside a single writer.
    - Foreign keys: PRAGMA foreign_keys=ON is connection-scoped and must be issued for
      every connection in the _connection() context manager.
    - Write synchronization: _sqlite_write_lock ensures thread-safe write transactions.
    - Audit log uniqueness: enforced by (audit_log_id, agent, action, timestamp)
      composite unique index, preventing duplicate entries if save_audit_trail is
      accidentally called more than once for the same log.
    - Investigations use INSERT OR REPLACE for idempotency.
    """

    def __init__(self, db_path: Optional[str] = None) -> None:
        self.db_path = db_path or settings.database_path
        self._init_db()

    @contextmanager
    def _connection(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with _sqlite_write_lock:
            with self._connection() as conn:
                conn.execute("PRAGMA journal_mode=WAL")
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
                # Prevents duplicate audit rows while allowing distinct events in the same millisecond.
                conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_audit_unique
                    ON audit_logs(audit_log_id, agent, action, timestamp, details_json)
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_audit_log_id
                    ON audit_logs(audit_log_id)
                """)
                conn.commit()

    def save_investigation(self, response: VerificationResponse) -> None:
        data_json = response.model_dump_json()
        if len(data_json) * 4 > MAX_INVESTIGATION_JSON_BYTES and len(data_json.encode("utf-8")) > MAX_INVESTIGATION_JSON_BYTES:
            raise ValueError(f"Investigation payload exceeds maximum size limit of {MAX_INVESTIGATION_JSON_BYTES} bytes.")

        with _sqlite_write_lock:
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
                        data_json,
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
            try:
                return VerificationResponse.model_validate_json(row["data_json"])
            except Exception as exc:
                logger.error("Failed to deserialize investigation '%s': %s", investigation_id, exc)
                return None

    def save_audit_trail(self, audit_log_id: str, entries: List[AuditEntry]) -> None:
        """
        Persists audit entries. Duplicate rows (same log_id + agent + action + timestamp)
        are silently ignored via INSERT OR IGNORE to maintain idempotency.
        """
        with _sqlite_write_lock:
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
                            json.dumps(entry.details, default=str),
                        )
                        for entry in entries
                    ],
                )
                conn.commit()

    def get_audit_trail(
        self, audit_log_id: str, limit: Optional[int] = None, offset: int = 0
    ) -> List[AuditEntry]:
        """Retrieves audit entries for an investigation with optional pagination."""
        query = """
            SELECT timestamp, agent, action, details_json
            FROM audit_logs
            WHERE audit_log_id = ?
            ORDER BY rowid ASC
        """
        params: list = [audit_log_id]
        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])

        with self._connection() as conn:
            cur = conn.execute(query, params)
            entries = []
            for row in cur.fetchall():
                try:
                    details = json.loads(row["details_json"])
                except (json.JSONDecodeError, TypeError):
                    details = {}
                entries.append(
                    AuditEntry(
                        timestamp=row["timestamp"],
                        agent=row["agent"],
                        action=row["action"],
                        details=details,
                    )
                )
            return entries

