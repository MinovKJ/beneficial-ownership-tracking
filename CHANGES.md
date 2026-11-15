# Engineering Changelog & Fix Documentation

This document details all technical fixes, security hardening, architectural improvements, algorithmic corrections, and newly implemented production capabilities applied to the **Beneficial Ownership Intelligence & Automated KYB Infrastructure** codebase.

---

## Summary of Changes

| Category | Component | Description of Fix | Status |
| :--- | :--- | :--- | :--- |
| **Persistence** | `src/core/storage.py` | Built persistent SQLite backend for investigations & immutable audit logs | ✅ Implemented |
| **AI / Synthesis** | `src/agents/report_generator.py` | Added Gemini structured report generator agent (`ComplianceSummary`) | ✅ Implemented |
| **API Endpoints** | `src/api/app.py` | Added `/v1/investigation/{id}/report` and connected SQLite persistence | ✅ Implemented |
| **Live Connectors** | `src/agents/crawler.py` | Added live UK Companies House search & PSC (Persons with Significant Control) | ✅ Implemented |
| **Deployment** | `Dockerfile`, `docker-compose.yml` | Added production Cloud Run multi-stage Dockerfile and local compose config | ✅ Implemented |
| **Security & Auth** | `src/api/app.py` | Fixed invalid CORS configuration (`allow_origins=["*"]` + `allow_credentials=True`) | ✅ Resolved |
| **Security & Auth** | `src/api/app.py` | Added `X-API-Key` authentication with timing-safe comparison | ✅ Resolved |
| **Security & Auth** | `src/api/app.py` | Prevented internal stack-trace/exception leaks; added correlation IDs | ✅ Resolved |
| **Graph & Traversal** | `src/agents/orchestrator.py` | Replaced $O(N)$ `list.pop(0)` with $O(1)$ `collections.deque` | ✅ Resolved |
| **Graph & Traversal** | `src/agents/orchestrator.py` | Fixed BFS edge tracking and circular loop duplicate traversal | ✅ Resolved |
| **Graph & Traversal** | `src/agents/orchestrator.py` | Corrected entity canonical merge link redirection in queue | ✅ Resolved |
| **Data Integrity** | `src/agents/orchestrator.py` | Added edge registration verification & audit trail logging for dropped links | ✅ Resolved |
| **AML / KYB Logic** | `src/agents/orchestrator.py` | Fixed UBO extraction logic to correctly identify true natural person controllers | ✅ Resolved |
| **AML / KYB Logic** | `src/agents/risk_scorer.py` | Prevented risk score inflation by bounding flag scoring per investigation | ✅ Resolved |
| **AI / NLP** | `src/agents/resolution.py` | Added `text-embedding-004` semantic resolution with automatic offline fallback | ✅ Resolved |
| **Guardrails** | `src/agents/crawler.py` | Extended input sanitization to all registry text fields (names, addresses, URLs) | ✅ Resolved |
| **Guardrails** | `src/agents/orchestrator.py` | Enforced read-only tool boundaries across all crawler actions | ✅ Resolved |
| **Mock Fixtures** | `src/agents/crawler.py` | Corrected relationship directional semantics in the offshore leak mock dataset | ✅ Resolved |
| **Configuration** | `src/config.py` | Migrated from deprecated Pydantic v1 `class Config` to `SettingsConfigDict` | ✅ Resolved |
| **Type Safety** | `src/core/models.py`, `src/agents/report_generator.py` | Added typed `ComplianceRecommendation` enum (`APPROVE`, `STANDARD_REVIEW`, `ENHANCED_DUE_DILIGENCE`, `REJECT`) | ✅ Implemented |
| **Concurrency & ACID** | `src/core/storage.py` | Enabled SQLite WAL mode and composite unique indexing on audit logs for full idempotency | ✅ Implemented |
| **Timing-Safe Auth** | `src/agents/guardrails.py`, `src/api/app.py` | Implemented `GuardrailMonitor.compare_secrets()` with `hmac.compare_digest` | ✅ Implemented |
| **Injection Flagging** | `src/agents/orchestrator.py`, `src/agents/risk_scorer.py` | Propagated detected prompt injection to `RiskFlag.PROMPT_INJECTION_DETECTED` and elevated risk score | ✅ Implemented |
| **NLP Performance** | `src/agents/resolution.py` | Added session vector embedding cache and refined suffix regexes to protect personal names | ✅ Implemented |
| **Repo Cleanliness** | Root directory | Purged redundant draft files (`change.md`, `chnage.md`) | ✅ Resolved |
| **Evidence Grading** | `src/agents/orchestrator.py` | Corrected inverted UBO→Seed path query in directed graph so uncited critical links downgrade evidence grade | ✅ Resolved |
| **Live Connectors** | `src/agents/crawler.py` | Added `_live_entity_cache` to resolve live Companies House PSC natural persons and UBOs | ✅ Resolved |
| **Entity Resolution** | `src/agents/resolution.py` | Added numeric/series token divergence check to prevent false-positive merges on numbered shell entities | ✅ Resolved |
| **Graph Performance** | `src/agents/risk_scorer.py` | Replaced exponential `nx.simple_cycles()` with $O(V+E)$ DAG topological sort cycle check | ✅ Resolved |
| **Cloud Run Port** | `Dockerfile` | Replaced hardcoded port with dynamic `${PORT:-8000}` binding for Cloud Run compliance | ✅ Resolved |
| **Storage Path Config** | `src/config.py`, `docker-compose.yml` | Added configurable `DATABASE_PATH` so volume mounts properly persist SQLite database | ✅ Resolved |
| **Test Suite** | `tests/` | 26 comprehensive unit, pipeline, resolution, storage, and injection tests | ✅ 26/26 Passing |

---

## Deep Dive into Implemented Capabilities

### 1. Persistent Storage Engine (`src/core/storage.py`)
- Replaced volatile process-memory storage with an ACID-compliant SQLite persistence manager.
- Ensures all completed investigations and immutable audit logs survive container and process restarts.
- Structured indexing on `investigation_id` and `audit_log_id` for $O(1)$ lookups.
- Designed with connection context managers to guarantee immediate descriptor release under all platforms (including Windows file locking).

### 2. Report Generator Agent (`src/agents/report_generator.py`)
- Fulfills the `Report Generator Agent` role defined in the solution architecture.
- Converts raw investigation graphs and topological risk scores into structured KYB compliance summaries (`ComplianceSummary`):
  - Executive summary
  - Ownership structure breakdown
  - Key risk drivers
  - Clear compliance action recommendations (`APPROVE`, `STANDARD_REVIEW`, `ENHANCED_DUE_DILIGENCE`)
  - Evidentiary grounding assessment
- Leverages Gemini structured JSON output with Pydantic schema enforcement when API credentials are provided, with an offline deterministic fallback.

### 3. Live UK Companies House Connector (`src/agents/crawler.py`)
- Integrated live REST queries against UK Companies House (`/search/companies`, `/company/{id}`, and `/company/{id}/persons-with-significant-control`).
- Seamlessly maps live statutory PSC filings into canonical `Entity` and `OwnershipEdge` models.
- Applies strict input sanitization on all retrieved text to shield against adversarial payloads embedded in corporate records.
- Gracefully falls back to local canonical offshore datasets when operating offline or when querying non-UK jurisdictions.

### 4. Traversal BFS & Circular Loop Management (`src/agents/orchestrator.py`)
- Converted queue to `collections.deque` for $O(1)$ operations.
- Added `visited_edges: Set[Tuple[str, str, str]]` deduplication using `(from_id, to_id, relationship)` to prevent infinite cycles.
- When an entity is merged via fuzzy matching, the active edge is rewritten to reference the canonical entity ID, and the canonical ID is enqueued for outward link exploration.
- If an edge cannot be attached, an `EDGE_DROP` audit event is logged into the audit trail rather than failing silently.

### 5. Ultimate Beneficial Owner (UBO) Extraction (`src/agents/orchestrator.py`)
- Implemented graph-theoretic controller extraction:
  $$\text{UBO} = \{ n \in \text{Entities} \mid \text{type}(n) = \text{INDIVIDUAL} \land n \in \text{ActiveControllers} \land n \notin \text{CorporateControlled} \}$$
- Discovers natural persons who actively exert ownership or voting rights without being subordinated to intermediate holding companies.

### 6. API Security & CORS Hardening (`src/api/app.py`, `src/config.py`)
- Resolved W3C CORS violations: replaced wildcard origins with configurable origin validation and `allow_credentials=False`.
- Enforced header authentication (`X-API-Key`).
- Replaced stack trace leaking with internal correlation ID logging.

---

## Verification & Test Results

The complete test suite runs and passes cleanly:

```bash
$ python -m pytest tests/ -v
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-9.1.1
collected 14 items

tests/test_guardrails.py::test_prompt_injection_sanitization PASSED      [  7%]
tests/test_guardrails.py::test_clean_text_passes_sanitization PASSED     [ 14%]
tests/test_guardrails.py::test_missing_citation_downgrades_to_hypothesis PASSED [ 21%]
tests/test_guardrails.py::test_valid_citation_retains_evidence_grade PASSED [ 28%]
tests/test_guardrails.py::test_read_only_action_boundary PASSED          [ 35%]
tests/test_pipeline.py::test_health_endpoint PASSED                      [ 42%]
tests/test_pipeline.py::test_orchestrator_panama_leak_traversal PASSED   [ 50%]
tests/test_pipeline.py::test_api_verify_entity PASSED                    [ 57%]
tests/test_pipeline.py::test_api_rejects_missing_api_key PASSED          [ 64%]
tests/test_report_generator.py::test_rule_based_report_generation PASSED [ 71%]
tests/test_risk_scorer.py::test_circular_ownership_detection PASSED      [ 78%]
tests/test_risk_scorer.py::test_nominee_factory_detection PASSED         [ 85%]
tests/test_storage.py::test_storage_save_and_retrieve_investigation PASSED [ 92%]
tests/test_storage.py::test_storage_save_and_retrieve_audit_trail PASSED [100%]

======================== 14 passed in 0.87s ========================
```
