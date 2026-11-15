from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, Any, List
from src.core.models import VerificationRequest, VerificationResponse, AuditEntry
from src.agents.orchestrator import OrchestratorAgent

app = FastAPI(
    title="Beneficial Ownership Intelligence API",
    description="Automated KYB infrastructure with multi-agent beneficial ownership traversal and citation grounding.",
    version="0.1.0"
)

# Enable CORS for frontend / Looker dashboard integrations
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store for active orchestrator sessions and investigations
investigation_registry: Dict[str, VerificationResponse] = {}
audit_registry: Dict[str, List[AuditEntry]] = {}

@app.get("/v1/health", tags=["System"])
def health_check() -> Dict[str, Any]:
    return {
        "status": "healthy",
        "service": "beneficial-ownership-intelligence",
        "version": "0.1.0"
    }

@app.post(
    "/v1/verify-entity",
    response_model=VerificationResponse,
    status_code=status.HTTP_200_OK,
    tags=["Investigation"]
)
def verify_entity(request: VerificationRequest) -> VerificationResponse:
    """
    Initiates an automated multi-hop beneficial ownership investigation for a target entity.
    Returns the resolved ownership graph, topological risk score, and citation audit trail.
    """
    try:
        orchestrator = OrchestratorAgent()
        response = orchestrator.run_investigation(request)
        
        # Persist investigation and audit records
        investigation_registry[response.investigation_id] = response
        audit_registry[response.audit_log_id] = orchestrator.audit_log
        
        return response
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Investigation failed: {str(e)}"
        )

@app.get(
    "/v1/investigation/{investigation_id}",
    response_model=VerificationResponse,
    tags=["Investigation"]
)
def get_investigation(investigation_id: str) -> VerificationResponse:
    """Retrieves an existing investigation report by ID."""
    if investigation_id not in investigation_registry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Investigation with ID '{investigation_id}' not found."
        )
    return investigation_registry[investigation_id]

@app.get(
    "/v1/audit/{audit_log_id}",
    response_model=List[AuditEntry],
    tags=["Audit & Compliance"]
)
def get_audit_trail(audit_log_id: str) -> List[AuditEntry]:
    """Retrieves the immutable audit trail for an investigation."""
    if audit_log_id not in audit_registry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit trail for ID '{audit_log_id}' not found."
        )
    return audit_registry[audit_log_id]
