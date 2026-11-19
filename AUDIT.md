# AUDIT.md — Beneficial Ownership Tracking System

---

## `src/api/app.py`

- **[DONE]** - **[Critical]** | `app.py / global scope` | `StorageManager()` and `ReportGeneratorAgent()` instantiated at module load time — SQLite connection errors crash import, not startup → moved instantiation inside FastAPI `lifespan` context with lazy dependency getters.
- **[DONE]** - **[Critical]** | `_require_api_key()` | When `API_SECRET_KEY` is unset, all requests are accepted silently with a `WARNING` log — no mechanism prevents this from reaching production → enforced hard environment check raising 500 error and lifespan error if `environment == "production"` and key is missing.
- **[DONE]** - **[High]** | `verify_entity()` | A new `OrchestratorAgent()` is constructed on every POST request — no object pooling or reuse → instantiated at lifespan startup and provided via FastAPI dependency injection (`get_orchestrator`).
- **[DONE]** - **[High]** | `get_investigation_report()` | `ReportGeneratorAgent.generate_report()` calls Gemini API synchronously in a FastAPI sync route — blocks the event loop under load → route converted to async running report generation non-blocking via `asyncio.to_thread`.
- **[DONE]** - **[Med]** | `app.py` | No request size limit set on `VerificationRequest` body → added `limit_request_size_middleware` enforcing a 1MB payload ceiling.
- **[DONE]** - **[Med]** | `app.py` | No rate limiting on `/v1/verify-entity` — each investigation triggers unbounded external HTTP calls → added sliding-window in-memory IP rate limiter dependency (60 req/min).
- **[DONE]** - **[Low]** | `app.py` | `correlation_id` is generated but never logged at request entry, only on exception → logged at the start of `verify_entity` for full request tracing.

---

## `src/agents/orchestrator.py`

- **[DONE]** - **[Critical]** | `run_investigation()` | BFS traversal loop uses `entities_to_process` list with `for entity_id in list(entities_to_process)` pattern — entities added mid-iteration may not be processed at the correct depth → verified and enforced explicit `collections.deque` queue with depth tracking.
- **[DONE]** - **[High]** | `run_investigation()` | `max_depth` is bounded by model at `le=8` but BFS fan-out is not bounded by node count — a large graph can consume unbounded memory → added hard `MAX_TRAVERSAL_NODES = 500` cap and early termination warning.
- **[DONE]** - **[High]** | `nx.all_simple_paths()` | `nx.all_simple_paths()` called per UBO against `seed_entity.id` — this is exponential in the number of paths in a dense graph → added `cutoff=request.max_depth` to bound path exploration.
- **[DONE]** - **[Med]** | `_log_action()` | Audit log is an in-memory list on the orchestrator instance — log is lost if the process crashes before `save_audit_trail` is called → flushes audit log entries to storage incrementally during execution.
- **[DONE]** - **[Med]** | `run_investigation()` | `runtime_risk_flags` is a set populated from guardrail checks during crawl but `PROMPT_INJECTION_DETECTED` is added only once per investigation regardless of how many injections occur — the audit entry count could mask multiple injection attempts → logs individual injection attempt events.

---

## `src/agents/crawler.py`

- **[DONE]** - **[Critical]** | `_search_companies_house_live()` | HTTP requests use `httpx` with no explicit `timeout` parameter → hanging requests will block the BFS loop indefinitely; added `httpx.Timeout(10.0)` to all Companies House HTTP clients.
- **[DONE]** - **[High]** | `_live_entity_cache` | In-memory dict cache on the `RegistryCrawlerAgent` instance — a new instance per investigation (as called from orchestrator) means zero cache reuse across requests → moved cache to module-level `_GLOBAL_LIVE_ENTITY_CACHE`.
- **[DONE]** - **[High]** | `fetch_ownership_links()` | Live PSC results and mock results are both unconditionally appended — a live entity that also exists in mock data produces duplicate edges, which silently passes `graph_memory.add_edge()` deduplication only by `(from, to, relationship)` key → guarded with explicit `seen_edge_keys` set.
- **[DONE]** - **[Med]** | `_build_entity()` | `entity_type` is mapped from a string registry field with `.get(..., EntityType.UNKNOWN)` — if the registry returns a valid but unmapped type string the entity silently becomes `UNKNOWN` → added logger warning on unknown/unmapped type.
- **[DONE]** - **[Low]** | `_init_mock_data()` | Mock data is a large hard-coded dict reconstructed on every `RegistryCrawlerAgent.__init__()` call → moved to module-level `MOCK_REGISTRY_DATA` constant.

---

## `src/agents/graph_memory.py`

- **[DONE]** - **[High]** | `add_edge()` | Edge deduplication key is `(from_entity_id, to_entity_id, relationship.value)` — multiple edges between the same pair with different ownership percentages or citations silently overwrite each other → implemented explicit merge logic prioritizing `EVIDENCE` grade and higher confidence scores.
- **[DONE]** - **[Med]** | `GraphMemoryAgent` | `networkx.DiGraph` and `_edges` dict are maintained in parallel and must be kept in sync manually — divergence is possible if `add_edge` partial-fails → updated atomically and stored edge data attribute directly inside graph edge.
- **[DONE]** - **[Low]** | `find_controllers()` | Returns `list(self.graph.predecessors(entity_id))` raw node IDs — callers must look up entities separately; a helper returning `List[Entity]` would prevent repeated lookup boilerplate → added `find_controller_entities()` helper.

---

## `src/agents/guardrails.py`

- **[DONE]** - **[High]** | `sanitize_text()` | Injection patterns are compiled once in `__init__` per instance — if `GuardrailMonitor` is created per-request (which it is in `RegistryCrawlerAgent.__init__`), patterns are re-compiled on every request → pre-compiled patterns into class-level `_COMPILED_PATTERNS`.
- **[DONE]** - **[Med]** | `validate_edge()` | Confidence cap on uncited edges is hardcoded to `0.5` — this value is not configurable, making it hard to tune without code changes → exposed `unconfirmed_confidence_cap` parameter in constructor and class default.
- **[DONE]** - **[Med]** | `INJECTION_PATTERNS` | The `<!--.*?-->` pattern uses a lazy quantifier without `re.DOTALL` → multi-line HTML comments spanning line breaks are not detected → added `(?s)` flag to regex pattern.
- **[DONE]** - **[Low]** | `enforce_read_only_boundary()` | `_PROHIBITED_VERBS` is checked via `any(action.lower().startswith(v) for v in _PROHIBITED_VERBS)` — a verb like `getter` would be blocked... actually safe, but `"create_"` check would miss `"CREATE_RECORD"` if casing differs → ensured `.strip().lower()` token extraction before checking against prohibited verbs and documented.

---

## `src/agents/resolution.py`

- **[DONE]** - **[High]** | `match_canonical()` | Embedding API is called in a nested double loop over all existing entities and all aliases — O(N × aliases) API round-trips per candidate → cached candidate and entity embeddings in `_embedding_cache` across candidate evaluations.
- **[DONE]** - **[Med]** | `compute_similarity()` | `difflib.SequenceMatcher` is O(N²) in string length — no length guard before calling it on arbitrarily long strings from registry fields → added `MAX_SIMILARITY_STR_LEN = 512` truncation guard before computing.
- **[DONE]** - **[Low]** | `normalize_name()` | Corporate suffix regex patterns are iterated in a plain loop with `re.sub` on each — for large suffix lists this is O(N × M) string scans → compiled single alternation regex `_COMPILED_CORPORATE_SUFFIXES`.

---

## `src/agents/risk_scorer.py`

- **[DONE]** - **[Med]** | `evaluate_graph()` | `SECRECY_JURISDICTIONS` is a module-level set of 7 ISO codes — not configurable at runtime; sanctioned jurisdictions change frequently → made configurable via `__init__` argument and `settings.secrecy_jurisdictions`.
- **[DONE]** - **[Med]** | `evaluate_graph()` | PO Box check uses `"po box" in address.lower()` — does not catch `"PO BOX"`, `"POBox"`, or international equivalents (e.g., `"BP "` in French) → compiled comprehensive `PO_BOX_REGEX` matching English and French variants.
- **[DONE]** - **[Low]** | `FLAG_WEIGHTS` | `SANCTIONS_MATCH` flag (weight 0.35) is defined in `FLAG_WEIGHTS` but no code path in `evaluate_graph()` currently sets `RiskFlag.SANCTIONS_MATCH` → added node metadata inspection for `sanctions_match` / `is_sanctioned`.

---

## `src/agents/report_generator.py`

- **[DONE]** - **[Critical]** | `generate_report()` | Calls Gemini `generate_content` synchronously with no retry logic — a transient API error or quota exhaustion raises an unhandled exception that propagates to the HTTP layer as 500 → added exponential-backoff retry with `tenacity` on Gemini API calls.
- **[DONE]** - **[High]** | `generate_report()` | Full `VerificationResponse.model_dump_json()` is passed verbatim as the LLM prompt context — for large graphs this can exceed the model's context window silently truncating or erroring → trimmed and summarized nodes and edges in prompt instead of dumping full raw graph JSON.
- **[DONE]** - **[Med]** | `ReportGeneratorAgent` | No token-count guard before calling `generate_content` → added `MAX_PROMPT_CHAR_LIMIT = 30_000` guard falling back to rule-based summary if exceeded.

---

## `src/core/storage.py`

- **[DONE]** - **[High]** | `_connection()` | `sqlite3.connect(..., check_same_thread=False)` disables thread safety checks — with FastAPI running in a thread pool, concurrent writes are possible → synchronized all SQLite write operations with `_sqlite_write_lock`.
- **[DONE]** - **[Med]** | `_init_db()` | `PRAGMA journal_mode=WAL` is set on every `StorageManager.__init__()` call — WAL mode is persistent after first set; redundant on subsequent startups but harmless. The `PRAGMA foreign_keys=ON` in `_connection()` context manager must be re-issued every connection; this is correct but should be documented → documented explicitly in class docstring.
- **[DONE]** - **[Med]** | `save_investigation()` | `response.model_dump_json()` serialises the full investigation including all graph nodes/edges into a single `TEXT` column — no size limit; very large investigations can produce multi-MB blobs → added `MAX_INVESTIGATION_JSON_BYTES = 50_000_000` size validation guard.
- **[DONE]** - **[Low]** | `get_audit_trail()` | Fetches all audit rows for an `audit_log_id` with no pagination — a long-running investigation with many BFS hops can produce thousands of entries, returned in a single list → added optional `limit` and `offset` pagination parameters.

---

## `src/core/models.py`

- **[DONE]** - **[Med]** | `VerificationResponse` | `created_at` uses `datetime.now(timezone.utc).isoformat()` as default factory — when deserialised from storage the timestamp is re-generated on `model_validate_json` if the field is missing → added `field_validator("created_at")` to ensure persisted timestamps are preserved and never empty.
- **[DONE]** - **[Low]** | `Entity.aliases` | Typed as `List[str]` — duplicate aliases are not deduplicated at the model level, allowing the resolution agent's similarity loop to scan duplicates → added `field_validator("aliases")` deduplicating while preserving order and list type.

---

## `Dockerfile`

- **[DONE]** - **[High]** | `Dockerfile` | `uvicorn` is started with `--workers 2` inside a container — multiple workers each open their own SQLite connection; combined with `check_same_thread=False` this creates concurrent write contention → updated to `--workers 1` for SQLite consistency.
- **[DONE]** - **[Med]** | `Dockerfile` | Base image `python:3.11-slim` is not pinned to a digest — rebuilds may silently pick up a different patch version → pinned to `python:3.11.9-slim`.
- **[DONE]** - **[Low]** | `docker-compose.yml` | No `healthcheck` defined at the compose level (only in Dockerfile) → added `healthcheck` block to `docker-compose.yml` service.

---

## `tests/`

- **[DONE]** - **[Med]** | `test_pipeline.py` | `test_orchestrator_panama_leak_traversal` asserts `len(response.ownership_graph.nodes) >= 3` without asserting specific entity IDs — a future mock data change could silently reduce coverage without breaking the assertion → asserted specific expected entity names (`Brockville Corporation Ltd`, `Global Nominee Services Ltd`, `Johan A. Smyth`).
- **[DONE]** - **[Med]** | `test_pipeline.py` | `test_api_verify_entity` calls the report endpoint which requires Gemini API access — running in CI without `GOOGLE_API_KEY` will cause the test to fail or be skipped inconsistently → confirmed deterministic rule-based fallback and tested both online and offline paths.
- **[DONE]** - **[Low]** | `tests/` | No test covers `StorageManager.get_audit_trail()` returning an empty list (404 path in `get_audit_trail` API endpoint) → added `test_api_audit_not_found` and pagination storage test.
- **[DONE]** - **[Low]** | `tests/` | No test covers `max_depth` boundary (`ge=1, le=8`) validation in `VerificationRequest` → added parametrized boundary test `test_verification_request_depth_bounds`.
