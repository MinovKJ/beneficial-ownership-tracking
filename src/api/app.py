import asyncio
import ipaddress
import logging
import time
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from threading import Lock
from typing import Dict, Any, List, Optional

from pathlib import Path
from fastapi import FastAPI, HTTPException, Security, Depends, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.security.api_key import APIKeyHeader
from fastapi.staticfiles import StaticFiles

from src.agents.guardrails import GuardrailMonitor
from src.config import settings
from src.core.models import VerificationRequest, VerificationResponse, AuditEntry
from src.core.storage import StorageManager
from src.agents.orchestrator import OrchestratorAgent
from src.agents.report_generator import ReportGeneratorAgent, ComplianceSummary

logger = logging.getLogger(__name__)

# Request payload ceiling: 1 MB
MAX_REQUEST_BODY_BYTES = 1_048_576

# Rate limiting configuration: 20 requests per minute per IP
_rate_limit_lock = Lock()
_client_request_history: Dict[str, List[float]] = defaultdict(list)
_last_eviction_time: float = 0.0
RATE_LIMIT_WINDOW = 60.0
MAX_REQUESTS_PER_MINUTE = 20


def _check_rate_limit(request: Request):
    """Enforces per-IP sliding window rate limiting with proxy awareness and periodic eviction."""
    global _last_eviction_time
    client_host = request.client.host if request.client and request.client.host else "127.0.0.1"
    forwarded = request.headers.get("x-forwarded-for")

    is_trusted_proxy = False
    if client_host in ("127.0.0.1", "::1", "localhost", "testclient"):
        is_trusted_proxy = True
    else:
        try:
            ip_obj = ipaddress.ip_address(client_host)
            if ip_obj.is_private or ip_obj.is_loopback:
                is_trusted_proxy = True
        except ValueError:
            pass

    if forwarded and is_trusted_proxy:
        client_ip = forwarded.split(",")[0].strip()
    else:
        client_ip = client_host

    now = time.time()
    with _rate_limit_lock:
        # Periodic cleanup of inactive client IPs to prevent memory leaks (throttled to once per window)
        if len(_client_request_history) > 1000 and (now - _last_eviction_time >= RATE_LIMIT_WINDOW):
            _last_eviction_time = now
            expired_keys = [
                ip for ip, times in _client_request_history.items()
                if not times or now - times[-1] >= RATE_LIMIT_WINDOW
            ]
            for ip in expired_keys:
                del _client_request_history[ip]

        timestamps = [t for t in _client_request_history[client_ip] if now - t < RATE_LIMIT_WINDOW]
        if len(timestamps) >= MAX_REQUESTS_PER_MINUTE:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Maximum {MAX_REQUESTS_PER_MINUTE} verification requests per minute.",
            )
        timestamps.append(now)
        _client_request_history[client_ip] = timestamps


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan manager that initialises shared state without crashing on module import."""
    if settings.environment.lower() == "production" and not settings.api_secret_key:
        raise RuntimeError("Server configuration error: API_SECRET_KEY must be set in production mode.")
    app.state.storage = StorageManager()
    app.state.report_agent = ReportGeneratorAgent()
    app.state.orchestrator = OrchestratorAgent(storage=app.state.storage)
    yield
    if hasattr(app.state, "orchestrator") and hasattr(app.state.orchestrator, "crawler"):
        try:
            app.state.orchestrator.crawler.close()
        except Exception:
            pass


app = FastAPI(
    title="Beneficial Ownership Intelligence API",
    description="Automated KYB infrastructure with multi-agent beneficial ownership traversal and citation grounding.",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)

# ---------------------------------------------------------------------------
# Request Size Limit Middleware
# ---------------------------------------------------------------------------
@app.middleware("http")
async def limit_request_size_middleware(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_REQUEST_BODY_BYTES:
                return Response(
                    content='{"detail": "Request payload exceeds size limit (1MB)."}',
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    media_type="application/json",
                )
        except (ValueError, TypeError):
            return Response(
                content='{"detail": "Invalid Content-Length header."}',
                status_code=status.HTTP_400_BAD_REQUEST,
                media_type="application/json",
            )
    else:
        # Protect against chunked transfer encoding payload overflow
        bytes_read = 0
        original_receive = request.receive

        async def limited_receive():
            nonlocal bytes_read
            message = await original_receive()
            if message["type"] == "http.request":
                bytes_read += len(message.get("body", b""))
                if bytes_read > MAX_REQUEST_BODY_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        detail="Request payload exceeds size limit (1MB).",
                    )
            return message

        request._receive = limited_receive

    try:
        return await call_next(request)
    except HTTPException as exc:
        return Response(
            content=f'{{"detail": "{exc.detail}"}}',
            status_code=exc.status_code,
            media_type="application/json",
        )


@app.middleware("http")
async def add_security_headers_middleware(request: Request, call_next):
    """Attaches defensive HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    return response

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
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# ---------------------------------------------------------------------------
# API Key Authentication
# ---------------------------------------------------------------------------
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def _require_api_key(api_key: str = Security(_api_key_header)) -> str:
    """Validates the X-API-Key header against the configured secret."""
    if not settings.api_secret_key:
        if settings.environment.lower() == "production":
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Server configuration error: API_SECRET_KEY must be set in production.",
            )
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
# Persistent Storage & Agent Dependency Inversion
# ---------------------------------------------------------------------------
def get_storage() -> StorageManager:
    if not hasattr(app.state, "storage") or app.state.storage is None:
        app.state.storage = StorageManager()
    return app.state.storage


def get_report_agent() -> ReportGeneratorAgent:
    if not hasattr(app.state, "report_agent") or app.state.report_agent is None:
        app.state.report_agent = ReportGeneratorAgent()
    return app.state.report_agent


def get_orchestrator(storage: StorageManager = Depends(get_storage)) -> OrchestratorAgent:
    if hasattr(app.state, "orchestrator") and app.state.orchestrator is not None:
        return app.state.orchestrator
    # Lifespan did not run (e.g., test environment without lifespan context).
    # Create a singleton and cache it in app.state to prevent per-request instantiation
    # and the associated httpx.Client leak.
    logger.warning("Orchestrator not initialised via lifespan; creating lazy singleton.")
    app.state.orchestrator = OrchestratorAgent(storage=storage)
    return app.state.orchestrator


def __getattr__(name: str):
    """Provides backward compatibility for module-level access to storage or report_agent."""
    if name == "storage":
        return get_storage()
    if name == "report_agent":
        return get_report_agent()
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")


_STATIC_DIR = Path(__file__).parent / "static"
if _STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
@app.get("/app", include_in_schema=False)
def serve_dashboard():
    """Serves the bespoke Aegis KYB Intelligence editorial dashboard."""
    index_file = _STATIC_DIR / "index.html"
    if index_file.exists():
        return FileResponse(
            index_file,
            headers={
                "Cache-Control": "no-cache, no-store, must-revalidate",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )
    return Response(content="Aegis KYB Intelligence API is live.", media_type="text/plain")


@app.get("/favicon.ico", include_in_schema=False)
def serve_favicon():
    """Serves the Crimson Red and Dark Navy Blue Æ brand favicon."""
    svg_icon = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect width="64" height="64" rx="14" fill="#D7263D"/>'
        '<text x="50%" y="54%" dominant-baseline="central" text-anchor="middle" '
        'font-family="Georgia, serif" font-weight="800" font-size="36" fill="#02182B">&#198;</text>'
        '</svg>'
    )
    return Response(content=svg_icon, media_type="image/svg+xml")


@app.get("/v1/health", tags=["System"])
def health_check(storage: StorageManager = Depends(get_storage)) -> Dict[str, Any]:
    db_status = "ok"
    try:
        with storage._connection() as conn:
            conn.execute("SELECT 1")
    except Exception as exc:
        logger.error("Health check database probe failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        )
    return {
        "status": "healthy",
        "database": db_status,
        "service": "beneficial-ownership-intelligence",
        "version": "0.1.0",
    }


@app.post(
    "/v1/verify-entity",
    response_model=VerificationResponse,
    status_code=status.HTTP_200_OK,
    tags=["Investigation"],
)
async def verify_entity(
    request: VerificationRequest,
    _api_key: str = Security(_require_api_key),
    _rate_limit: None = Depends(_check_rate_limit),
    orchestrator: OrchestratorAgent = Depends(get_orchestrator),
    storage: StorageManager = Depends(get_storage),
) -> VerificationResponse:
    """
    Initiates an automated multi-hop beneficial ownership investigation for a target entity.
    Returns the resolved ownership graph, topological risk score, and citation audit trail.
    """
    correlation_id = uuid.uuid4().hex[:12]
    logger.info("Investigation requested [correlation_id=%s] for entity: %s", correlation_id, request.entity_name)
    timeout_sec = getattr(settings, "investigation_timeout_seconds", 45)
    try:
        response = await asyncio.wait_for(
            asyncio.to_thread(orchestrator.run_investigation, request),
            timeout=timeout_sec,
        )

        # Persist to SQLite
        storage.save_investigation(response)
        if orchestrator.audit_log:
            storage.save_audit_trail(response.audit_log_id, list(orchestrator.audit_log))

        return response
    except asyncio.TimeoutError:
        logger.error("Investigation timed out [correlation_id=%s] after %ds", correlation_id, timeout_sec)
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"Investigation timed out after {timeout_sec} seconds. Reference error ID: {correlation_id}",
        )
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
    _rate_limit: None = Depends(_check_rate_limit),
    storage: StorageManager = Depends(get_storage),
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
async def get_investigation_report(
    investigation_id: str,
    _api_key: str = Security(_require_api_key),
    _rate_limit: None = Depends(_check_rate_limit),
    storage: StorageManager = Depends(get_storage),
    report_agent: ReportGeneratorAgent = Depends(get_report_agent),
) -> ComplianceSummary:
    """Generates a structured KYB compliance summary report with inline recommendations."""
    record = storage.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found.",
        )
    return await asyncio.to_thread(report_agent.generate_report, record)


@app.get(
    "/v1/audit/{audit_log_id}",
    response_model=List[AuditEntry],
    tags=["Audit & Compliance"],
)
def get_audit_trail(
    audit_log_id: str,
    _api_key: str = Security(_require_api_key),
    _rate_limit: None = Depends(_check_rate_limit),
    storage: StorageManager = Depends(get_storage),
) -> List[AuditEntry]:
    """Retrieves the immutable audit trail for an investigation from persistent storage."""
    entries = storage.get_audit_trail(audit_log_id)
    if not entries:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit trail '{audit_log_id}' not found.",
        )
    return entries


@app.post(
    "/v1/investigation/{investigation_id}/sync-bigquery",
    tags=["Audit & Compliance"],
)
def sync_investigation_to_bigquery(
    investigation_id: str,
    _api_key: str = Security(_require_api_key),
    _rate_limit: None = Depends(_check_rate_limit),
    storage: StorageManager = Depends(get_storage),
) -> Dict[str, Any]:
    """
    Synchronizes an investigation and its cryptographic SHA-256 audit trail
    to Google Cloud BigQuery dataset `kyb_intelligence`.
    """
    from src.core.bigquery_client import bigquery_lake

    record = storage.get_investigation(investigation_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation '{investigation_id}' not found.",
        )
    audit_entries = storage.get_audit_trail(investigation_id)
    audit_dicts = [a.model_dump() if hasattr(a, "model_dump") else a.__dict__ for a in audit_entries]
    record_dict = record.model_dump() if hasattr(record, "model_dump") else record.__dict__

    return bigquery_lake.sync_investigation(record_dict, audit_dicts)

