from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, field_validator, model_validator


class EntityType(str, Enum):
    INDIVIDUAL = "individual"
    COMPANY = "company"
    TRUST = "trust"
    UNKNOWN = "unknown"


class RelationshipType(str, Enum):
    BENEFICIAL_OWNER = "beneficial_owner"
    SHAREHOLDER = "shareholder"
    DIRECTOR = "director"
    NOMINEE = "nominee"
    SUBSIDIARY = "subsidiary"
    AFFILIATE = "affiliate"


class EvidenceGrade(str, Enum):
    EVIDENCE = "EVIDENCE"
    HYPOTHESIS = "HYPOTHESIS"
    UNVERIFIED = "UNVERIFIED"


class RiskFlag(str, Enum):
    CIRCULAR_OWNERSHIP = "circular_ownership"
    NOMINEE_FACTORY = "nominee_factory"
    MASS_REGISTERED_ADDRESS = "mass_registered_address"
    HIGH_RISK_JURISDICTION = "high_risk_jurisdiction"
    SANCTIONS_MATCH = "sanctions_match"
    PROMPT_INJECTION_DETECTED = "prompt_injection_detected"


class ComplianceRecommendation(str, Enum):
    """
    Structured KYB disposition for downstream processing.
    Free-form strings are disallowed to prevent ambiguous compliance decisions.
    """
    APPROVE = "APPROVE"
    STANDARD_REVIEW = "STANDARD_REVIEW"
    ENHANCED_DUE_DILIGENCE = "ENHANCED_DUE_DILIGENCE"
    REJECT = "REJECT"


class Citation(BaseModel):
    source: str = Field(..., description="Name of the corporate registry or data source")
    url: Optional[str] = Field(None, description="Direct URL or API endpoint for the source record")
    retrieved_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    field: str = Field(..., description="Registry field or record from which the relationship was extracted")
    document_reference: Optional[str] = Field(None, description="Official registry document filing ID")


class Entity(BaseModel):
    id: str = Field(..., description="Unique canonical entity identifier")
    name: str = Field(..., description="Canonical entity name")
    entity_type: EntityType = Field(default=EntityType.UNKNOWN)
    jurisdiction: Optional[str] = Field(None, description="ISO 3166-1 alpha-2 jurisdiction code")
    registration_number: Optional[str] = Field(None, description="Official registry registration number")
    address: Optional[str] = Field(None, description="Registered legal address")
    aliases: List[str] = Field(default_factory=list, description="Known transliterations or name variations")
    metadata: Dict[str, Any] = Field(default_factory=dict)
    effective_ownership_percentage: Optional[float] = Field(
        None, ge=0.0, le=100.0, description="Calculated compound effective ownership percentage into the seed entity"
    )

    @field_validator("aliases", mode="before")
    @classmethod
    def deduplicate_aliases(cls, v):
        if v is None:
            return []
        if isinstance(v, (list, tuple, set)):
            return list(dict.fromkeys(v))
        return v


class OwnershipEdge(BaseModel):
    from_entity_id: str = Field(..., description="Controller or owner entity ID")
    to_entity_id: str = Field(..., description="Controlled or owned entity ID")
    relationship: RelationshipType = Field(...)
    ownership_percentage: Optional[float] = Field(None, ge=0.0, le=100.0)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    citation: Optional[Citation] = Field(None, description="Primary source citation for this relationship")
    evidence_grade: EvidenceGrade = Field(default=EvidenceGrade.EVIDENCE)

    @model_validator(mode="after")
    def prevent_self_loop(self):
        if self.from_entity_id == self.to_entity_id:
            raise ValueError(f"Self-loop edges are not permitted: entity '{self.from_entity_id}' cannot control itself.")
        return self


class InvestigationGraph(BaseModel):
    investigation_id: str
    seed_entity_id: str
    nodes: List[Entity] = Field(default_factory=list)
    edges: List[OwnershipEdge] = Field(default_factory=list)


class AuditEntry(BaseModel):
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    agent: str
    action: str
    details: Dict[str, Any] = Field(default_factory=dict)
    entry_hash: Optional[str] = Field(None, description="SHA-256 cryptographic hash of this log entry")
    prev_hash: Optional[str] = Field(None, description="SHA-256 cryptographic hash of predecessor log entry")


class VerificationRequest(BaseModel):
    entity_name: str = Field(..., min_length=1, description="Company or person name to investigate")
    jurisdiction: Optional[str] = Field(
        None,
        min_length=2,
        max_length=3,
        pattern=r"^[A-Za-z]{2,3}$",
        description="Optional ISO 3166-1 alpha-2 or alpha-3 jurisdiction code"
    )
    registration_number: Optional[str] = Field(None, description="Official company registration number")
    max_depth: int = Field(default=3, ge=1, le=8, description="Maximum traversal depth (hops)")

    @field_validator("entity_name")
    @classmethod
    def validate_entity_name(cls, v: str) -> str:
        stripped = v.strip() if v else ""
        if not stripped:
            raise ValueError("entity_name must not be empty or whitespace-only.")
        return stripped


class VerificationResponse(BaseModel):
    investigation_id: str
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="UTC timestamp of when the investigation was completed"
    )
    seed_entity: Entity
    ownership_graph: InvestigationGraph
    risk_score: float = Field(..., ge=0.0, le=1.0)
    risk_flags: List[RiskFlag] = Field(default_factory=list)
    ultimate_beneficial_owners: List[Entity] = Field(default_factory=list)
    evidence_grade: EvidenceGrade
    audit_log_id: str

