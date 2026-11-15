# Engineering Changes & Fix Documentation (`change.md`)

This document provides a comprehensive, chronological, and component-by-component record of all technical fixes, code modifications, security enhancements, and new feature implementations applied to the **Beneficial Ownership Intelligence & Automated KYB Infrastructure** repository.

---

## 1. Executive Summary Table

| Category | Component / File | Description of Modification | Status |
| :--- | :--- | :--- | :--- |
| **API Security** | `src/api/app.py` | Fixed illegal CORS config (`allow_origins=["*"]` + `allow_credentials=True`) | ✅ Fixed |
| **API Security** | `src/api/app.py` | Added `X-API-Key` authentication via `APIKeyHeader` | ✅ Fixed |
| **API Security** | `src/api/app.py` | Masked internal 500 error messages with unique `correlation_id`s | ✅ Fixed |
| **Graph Traversal** | `src/agents/orchestrator.py` | Replaced $O(N)$ `list.pop(0)` with $O(1)$ `collections.deque` | ✅ Fixed |
| **Graph Traversal** | `src/agents/orchestrator.py` | Added `visited_edges` tracking `(from, to, rel)` to prevent cycle duplication | ✅ Fixed |
| **Graph Traversal** | `src/agents/orchestrator.py` | Canonical entity resolution merges now correctly queue canonical IDs | ✅ Fixed |
| **Data Integrity** | `src/agents/orchestrator.py` | Checked `add_edge()` return value; logged `EDGE_DROP` audit events | ✅ Fixed |
| **AML Logic** | `src/agents/orchestrator.py` | Replaced naive UBO filter with graph-theoretic controller extraction | ✅ Fixed |
| **AML Logic** | `src/agents/risk_scorer.py` | Capped scoring per risk category to avoid node-count score inflation | ✅ Fixed |
| **AI / Embeddings** | `src/agents/resolution.py` | Integrated `text-embedding-004` semantic matching with offline fallback | ✅ Fixed |
| **Guardrails** | `src/agents/crawler.py` | Expanded text sanitization across all fields (names, addresses, URLs) | ✅ Fixed |
| **Guardrails** | `src/agents/orchestrator.py` | Activated `guardrail.enforce_read_only_boundary()` on external actions | ✅ Fixed |
| **Mock Data** | `src/agents/crawler.py` | Corrected ownership link directionality in canonical mock dataset | ✅ Fixed |
| **Persistence** | `src/core/storage.py` | **NEW:** Persistent SQLite storage for investigations and audit logs | ✅ Implemented |
| **AI Synthesis** | `src/agents/report_generator.py` | **NEW:** Gemini structured JSON KYB compliance report generator agent | ✅ Implemented |
| **API Endpoints** | `src/api/app.py` | **NEW:** `GET /v1/investigation/{id}/report` endpoint | ✅ Implemented |
| **Live Connectors** | `src/agents/crawler.py` | **NEW:** Live UK Companies House company search & PSC register query | ✅ Implemented |
| **Configuration** | `src/config.py` | Migrated from deprecated Pydantic v1 `class Config` to `SettingsConfigDict` | ✅ Fixed |
| **Containerization** | `Dockerfile`, `docker-compose.yml` | **NEW:** Cloud Run multi-stage Dockerfile and local docker-compose setup | ✅ Implemented |
| **Testing** | `tests/` | Expanded from 3 to 14 unit and integration tests (100% pass rate) | ✅ Verified |

---

## 2. Detailed Technical Breakdown

### A. Graph Traversal & Algorithmic Corrections
- **File:** `src/agents/orchestrator.py`
- **Issue:**
  1. The BFS queue used a standard Python list with `queue.pop(0)`, which incurs $O(N)$ memory copies per node pop.
  2. Traversal only recorded `visited_entities`, failing to record traversed edges. In circular ownership graphs (e.g. Panama Papers shell structures where $A \rightarrow B \rightarrow A$), duplicate parallel edges were recorded.
  3. When an entity was merged by fuzzy/semantic matching into an existing canonical node, the original un-merged entity ID was enqueued instead of the canonical ID.
  4. `graph_memory.add_edge()` returned `False` if endpoint nodes were missing, but the return value was completely ignored by the caller, causing edges to drop silently without trace.
- **Modifications:**
  - Initialized queue with `collections.deque` and $O(1)$ `popleft()`.
  - Added `visited_edges: Set[Tuple[str, str, str]]` to track visited `(from_entity_id, to_entity_id, relationship)` tuples.
  - Corrected canonical merge: updated edge endpoints to reference canonical IDs and enqueued the canonical ID.
  - Checked `added = graph_memory.add_edge(edge)`; on failure, an explicit `EDGE_DROP` audit entry is appended to the immutable session audit log.

---

### B. Ultimate Beneficial Owner (UBO) Identification
- **File:** `src/agents/orchestrator.py`
- **Issue:**
  - The previous code filtered UBOs simply by checking:
    ```python
    ubos = [node for node in inv_graph.nodes if node.entity_type == EntityType.INDIVIDUAL and node.id != seed_entity.id]
    ```
  - This mistakenly classified any individual (such as subordinate directors or nominee individuals) as an ultimate beneficial owner, regardless of whether they actually held ownership control.
- **Modifications:**
  - Formulated graph-theoretic UBO identification:
    $$\text{UBO} = \{ n \in \text{Entities} \mid \text{type}(n) = \text{INDIVIDUAL} \land n \in \text{ActiveControllers} \land n \notin \text{CorporateControlled} \}$$
  - Verifies that the individual is the controller of a `BENEFICIAL_OWNER` or `SHAREHOLDER` link.
  - Verifies that the individual is not themselves the target of an ownership edge from another corporate or trust entity.

---

### C. Security Hardening & Spec Compliance
- **Files:** `src/api/app.py`, `src/config.py`
- **Issue:**
  1. CORS middleware was configured with `allow_origins=["*"]` combined with `allow_credentials=True`. This violates W3C CORS specifications, causing modern browsers to reject all requests.
  2. All API endpoints lacked authentication.
  3. Errors in `/v1/verify-entity` returned raw Python exception text (`f"Investigation failed: {str(e)}"`), leaking internal module paths and library versions.
- **Modifications:**
  - Removed wildcard origins with credentials. Added configurable `settings.cors_allowed_origins` with safe development defaults and set `allow_credentials=False`.
  - Implemented `_require_api_key` dependency checking the `X-API-Key` HTTP header.
  - Implemented correlation ID masking: server logs full tracebacks with a UUID, while clients receive only a sanitized reference error ID.

---

### D. Semantic Multilingual Resolution
- **File:** `src/agents/resolution.py`
- **Issue:**
  - The documentation claimed multilingual identity matching across transliterations (Arabic, Cyrillic, Chinese), but the code solely executed character-level string matching using standard Python `difflib.SequenceMatcher`.
- **Modifications:**
  - Built a multi-stage hybrid matching pipeline:
    1. Unicode NFC normalisation and stripping of international legal entity designations (`GmbH`, `B.V.`, `SARL`, `LLC`, `PLC`, etc.).
    2. Token-set overlap matching for order-insensitive variations (e.g. "Smith, John" vs "John Smith").
    3. `difflib` character ratio calculation.
    4. **Google `text-embedding-004` Integration:** If `GOOGLE_API_KEY` is present, computes cosine similarity vectors to semantically align names across languages and alphabets.

---

### E. Risk Scoring Normalization
- **File:** `src/agents/risk_scorer.py`
- **Issue:**
  - Risk points accumulated iteratively for every node matching a risk heuristic. A shell structure with 5 nominee directors added $5 \times 0.25 = 1.25$ to the score, distorting the signal and overflowing 1.0.
- **Modifications:**
  - Defined explicit `FLAG_WEIGHTS` dictionary.
  - Bounded flag evaluation: each distinct risk category (circular ownership, nominee factory, secrecy jurisdiction, mass P.O. box) is evaluated once per investigation graph.
  - Guaranteed mathematical bounds $[0.0, 1.0]$ for `final_risk_score`.

---

### F. Persistent Storage Engine
- **File:** `src/core/storage.py` (New File)
- **Modifications:**
  - Developed `StorageManager` using Python's native `sqlite3`.
  - Creates tables `investigations` and `audit_logs` with secondary indexing.
  - Implemented `@contextmanager` pattern ensuring all database connections are committed and closed immediately to prevent file-locking issues.
  - Replaced volatile memory dictionaries in `src/api/app.py`.

---

### G. Compliance Report Generator Agent
- **File:** `src/agents/report_generator.py` (New File)
- **Modifications:**
  - Created `ReportGeneratorAgent` to convert raw graphs into structured compliance reports (`ComplianceSummary`).
  - Utilizes Gemini with Pydantic JSON schema enforcement when online.
  - Built deterministic rule-based generator for offline execution.
  - Exposed via endpoint: `GET /v1/investigation/{investigation_id}/report`.

---

### H. Live UK Companies House REST Connectors
- **File:** `src/agents/crawler.py`
- **Modifications:**
  - Implemented live endpoints:
    - Company search: `/search/companies?q={query}`
    - Company profile: `/company/{company_number}`
    - PSC search: `/company/{company_number}/persons-with-significant-control`
  - Integrated with `GuardrailMonitor` to sanitize incoming live data.

---

### I. Containerization & Deployment
- **Files:** `Dockerfile`, `.dockerignore`, `docker-compose.yml` (New Files)
- **Modifications:**
  - Multi-stage lightweight `python:3.11-slim` container.
  - Configured non-root execution path, healthchecks, and production `uvicorn` entrypoint.

---

## 3. Verification & Test Suite Execution

All 14 tests across the 5 test suites pass cleanly:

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

