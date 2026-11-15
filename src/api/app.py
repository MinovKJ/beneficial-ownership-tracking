import logging
import uuid
from typing import Dict, Any, List

from fastapi import FastAPI, HTTPException, Security, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security.api_key import APIKeyHeader

from src.agents.guardrails import GuardrailMonitor
from src.config import settings
from src.core.models import VerificationRequest, VerificationResponse, AuditEntry
from src.core.storage import StorageManager
from src.agents.orchestrator import OrchestratorAgent
from src.agents.report_generator import ReportGeneratorAgent, ComplianceSummary

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Beneficial Ownership Intelligence API",
    description="Automated KYB infrastructure with multi-agent beneficial ownership traversal and citation grounding.",
    version="0.1.0",
)

# ---------------------------------------------------------------------------
# CORS Configuration
# ---------------------------------------------------------------------------
_allowed_origins: List[str] = (
    [o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()]
    if settings.cors_allowed_origins
    else ["http://localhost:3000", "http://localhost:8080"]
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# ---------------------------------------------------------------------------
# API Key Authentication
# ---------------------------------------------------------------------------
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _require_api_key(api_key: str = Security(_api_key_header)) -> str:
    """Validates the X-API-Key header against the configured secret."""
    if not settings.api_secret_key:
        logger.warning("API_SECRET_KEY is not set — authentication is disabled in dev mode.")
        return "unauthenticated"
    if not GuardrailMonitor.compare_secrets(api_key or "", settings.api_secret_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
            headers={"WWW-Authenticate": "ApiKey"},
        )
    return api_key


# ---------------------------------------------------------------------------
# Persistent Storage & Agents
# ---------------------------------------------------------------------------
storage = StorageManager()
report_agent = ReportGeneratorAgent()


@app.get("/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    return {
        "status": "healthy",
        "service": "beneficial-ownership-intelligence",
        "version": "0.1.0",
    }


@app.post(
    "/v1/verify-entity",
    response_model=VerificationResponse,
    status_code=status.HTTP_200_OK,
    tags=["Investigation"],
)
def verify_entity(
    request: VerificationRequest,
    _api_key: str = Security(_require_api_key),
) -> VerificationResponse:
    """
    Initiates an automated multi-hop beneficial ownership investigation for a target entity.
    Returns the resolved ownership graph, topological risk score, and citation audit trail.
    """
    correlation_id = uuid.uuid4().hex[:12]
    try:
        orchestrator = OrchestratorAgent()
        response = orchestrator.run_investigation(request)

        # Persist to SQLite
        storage.save_investigation(response)
        storage.save_audit_trail(response.audit_log_id, orchestrator.audit_log)

        return response
    except Exception:
        logger.exception("Investigation failed [correlation_id=%s]", correlation_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Investigation failed. Reference error ID: {correlation_id}",
        )


@app.get(
    "/v1/investigation/{investigation_id}",
    response_model=VerificationResponse,
    tags=["Investigation"],
)
def get_investigation(
    investigation_id: str,
    _api_key: str = Security(_require_api_key),
) -> VerificationResponse:
    """Retrieves an existing investigation report by ID from persistent storage."""
    record = storage.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found.",
        )
    return record


@app.get(
    "/v1/investigation/{investigation_id}/report",
    response_model=ComplianceSummary,
    tags=["Investigation"],
)
def get_investigation_report(
    investigation_id: str,
    _api_key: str = Security(_require_api_key),
) -> ComplianceSummary:
    """Generates a structured KYB compliance summary report with inline recommendations."""
    record = storage.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found.",
        )
    return report_agent.generate_report(record)


@app.get(
    "/v1/audit/{audit_log_id}",
    response_model=List[AuditEntry],
    tags=["Audit & Compliance"],
)
def get_audit_trail(
    audit_log_id: str,
    _api_key: str = Security(_require_api_key),
) -> List[AuditEntry]:
    """Retrieves the immutable audit trail for an investigation from persistent storage."""
    entries = storage.get_audit_trail(audit_log_id)
    if not entries:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit trail '{audit_log_id}' not found.",
        )
    return entries
