## Fixed Issues

- **[Critical] | src/api/app.py / global scope**
  - **Issue:** `StorageManager` and `ReportGeneratorAgent` were instantiated at module load time, causing database errors to crash imports rather than startup.
  - **Fix:** Moved initialisation inside a FastAPI `lifespan` handler with lazy dependency getters (`get_storage`, `get_report_agent`).

- **[Critical] | src/api/app.py / _require_api_key()**
  - **Issue:** Missing `API_SECRET_KEY` accepted requests silently with only a warning, posing an insecure default in production.
  - **Fix:** Added a strict check raising HTTP 500 and failing startup if `environment == "production"` and the secret key is unset.

- **[Critical] | src/agents/orchestrator.py / run_investigation()**
  - **Issue:** Traversal could mishandle entities discovered mid-iteration or traverse at incorrect depth intervals.
  - **Fix:** Enforced explicit `collections.deque` queue pairing each entity ID with its exact depth level.

- **[Critical] | src/agents/crawler.py / _search_companies_house_live()**
  - **Issue:** HTTP client lacked an explicit timeout parameter, allowing stalled external requests to hang the traversal loop indefinitely.
  - **Fix:** Configured explicit `httpx.Timeout(10.0)` across all live Companies House API client sessions.

- **[Critical] | src/agents/report_generator.py / generate_report()**
  - **Issue:** Gemini API was called synchronously with no retry logic, failing investigations on transient network glitches.
  - **Fix:** Added exponential-backoff retries via `tenacity` around the content generation call before falling back to rule-based generation.

- **[High] | src/api/app.py / verify_entity()**
  - **Issue:** A new `OrchestratorAgent` instance was constructed on every POST request with zero object reuse.
  - **Fix:** Instantiated `OrchestratorAgent` once during startup and injected it into endpoints using FastAPI's `Depends(get_orchestrator)`.

- **[High] | src/api/app.py / get_investigation_report()**
  - **Issue:** Calling synchronous LLM generation directly inside a FastAPI route could block worker execution under load.
  - **Fix:** Converted the route to async and offloaded the report generation call to worker threads via `asyncio.to_thread`.

- **[High] | src/agents/orchestrator.py / run_investigation()**
  - **Issue:** Graph exploration was bounded only by depth, exposing memory to unbounded expansion in dense ownership graphs.
  - **Fix:** Implemented a hard node exploration ceiling (`MAX_TRAVERSAL_NODES = 500`) that breaks BFS expansion with an audit log warning.

- **[High] | src/agents/orchestrator.py / nx.all_simple_paths()**
  - **Issue:** Unbounded simple path enumeration between UBOs and seed entities produced exponential worst-case runtime on dense graphs.
  - **Fix:** Added `cutoff=request.max_depth` to `nx.all_simple_paths()` to prune paths beyond the configured investigation scope.

- **[High] | src/agents/crawler.py / _live_entity_cache**
  - **Issue:** In-memory entity cache was scoped per crawler instance, preventing cache reuse across multiple requests.
  - **Fix:** Elevated the live entity cache to a module-level dictionary (`_GLOBAL_LIVE_ENTITY_CACHE`) shared across crawler instances.

- **[High] | src/agents/crawler.py / fetch_ownership_links()**
  - **Issue:** Concatenating live PSC data with mock registry links could create duplicate edges for overlapping entities.
  - **Fix:** Added an explicit `seen_edge_keys` set to deduplicate edges based on `(from_id, to_id, relationship)`.

- **[High] | src/agents/graph_memory.py / add_edge()**
  - **Issue:** Adding duplicate edges between identical nodes silently overwrote existing edge attributes such as confidence and citations.
  - **Fix:** Added merge logic prioritizing incoming edges with `EVIDENCE` grades and higher confidence while preserving existing ownership percentages.

- **[High] | src/agents/guardrails.py / sanitize_text()**
  - **Issue:** Injection regex patterns were recompiled on every `GuardrailMonitor` instantiation, wasting CPU cycles on each request.
  - **Fix:** Compiled all injection patterns once into class-level `_COMPILED_PATTERNS`.

- **[High] | src/agents/resolution.py / match_canonical()**
  - **Issue:** Multilingual embedding lookups repeatedly re-embedded existing entities and candidate names in nested loops.
  - **Fix:** Reused cached vector embeddings across candidates and alias evaluations using instance and session caches.

- **[High] | src/agents/report_generator.py / generate_report()**
  - **Issue:** Passing entire serialized graphs into Gemini prompts risked overflowing the context window on large investigations.
  - **Fix:** Structured the prompt with trimmed, summarized node and edge samples instead of dumping full JSON graphs.

- **[High] | src/core/storage.py / _connection()**
  - **Issue:** `sqlite3.connect` with `check_same_thread=False` permitted concurrent multi-threaded write contention.
  - **Fix:** Guarded all write operations (`_init_db`, `save_investigation`, `save_audit_trail`) with a shared `_sqlite_write_lock`.

- **[High] | Dockerfile**
  - **Issue:** Launching uvicorn with `--workers 2` against a local SQLite database caused concurrency write locks across processes.
  - **Fix:** Reduced uvicorn worker count to `--workers 1` for consistent single-process SQLite operations.

- **[Med] | src/api/app.py**
  - **Issue:** Lack of request payload size limits exposed endpoints to denial-of-service via oversized JSON bodies.
  - **Fix:** Added `limit_request_size_middleware` enforcing a 1MB payload ceiling and returning HTTP 413 for oversized requests.

- **[Med] | src/api/app.py**
  - **Issue:** The verification endpoint had no rate limiting, allowing unbounded outbound registry requests.
  - **Fix:** Added a sliding-window in-memory IP rate limiter dependency restricting clients to 60 requests per minute.

- **[Med] | src/agents/orchestrator.py / _log_action()**
  - **Issue:** Audit trails held only in memory during execution would be lost if the server process crashed before completion.
  - **Fix:** Added incremental flushes to persistent storage inside `_log_action()` whenever storage is configured.

- **[Med] | src/agents/orchestrator.py / run_investigation()**
  - **Issue:** Multiple prompt injection detections across seed and parent entities collapsed into a single boolean flag without per-event accounting.
  - **Fix:** Added distinct `INJECTION_ATTEMPT_RECORDED` audit events tracking individual injection occurrences and payloads.

- **[Med] | src/agents/crawler.py / _build_entity()**
  - **Issue:** Unmapped entity types in registry payloads silently defaulted to `UNKNOWN` without diagnostic logging.
  - **Fix:** Added warning logs detailing the unmapped entity type string and entity ID when fallback occurs.

- **[Med] | src/agents/graph_memory.py / GraphMemoryAgent**
  - **Issue:** NetworkX DiGraph and internal edge dictionaries were maintained in parallel, risking state divergence on partial failures.
  - **Fix:** Synchronized edge dictionary updates atomically with NetworkX edge creation and embedded edge objects as edge data.

- **[Med] | src/agents/guardrails.py / validate_edge()**
  - **Issue:** The confidence penalty cap (0.5) for unverified edges was hardcoded and not configurable.
  - **Fix:** Exposed `unconfirmed_confidence_cap` as a configurable parameter in `GuardrailMonitor.__init__`.

- **[Med] | src/agents/guardrails.py / INJECTION_PATTERNS**
  - **Issue:** HTML comment regex without explicit dotall flags failed to match multi-line adversarial comment injections.
  - **Fix:** Prepended the `(?s)` flag to `<!--.*?-->` to ensure match across line breaks.

- **[Med] | src/agents/resolution.py / compute_similarity()**
  - **Issue:** `difflib.SequenceMatcher` runs in quadratic time O(N^2) and lacked input length bounds.
  - **Fix:** Added a `MAX_SIMILARITY_STR_LEN = 512` truncation check before running character sequence matching.

- **[Med] | src/agents/risk_scorer.py / evaluate_graph()**
  - **Issue:** Secrecy jurisdiction codes were hardcoded, preventing runtime updates when sanctions lists evolve.
  - **Fix:** Made secrecy jurisdictions configurable via constructor arguments and `settings.secrecy_jurisdictions`.

- **[Med] | src/agents/risk_scorer.py / evaluate_graph()**
  - **Issue:** Substring check `"po box"` failed on non-spaced, capitalized, or international P.O. Box variants.
  - **Fix:** Implemented a compiled `PO_BOX_REGEX` covering English and French postal box variants.

- **[Med] | src/agents/report_generator.py / ReportGeneratorAgent**
  - **Issue:** Prompts were sent to Gemini without character size estimation, risking token overruns.
  - **Fix:** Added a `MAX_PROMPT_CHAR_LIMIT = 30_000` check that triggers a clean fallback to the rule-based generator when exceeded.

- **[Med] | src/core/storage.py / _init_db()**
  - **Issue:** SQLite PRAGMA configuration lifecycle was undocumented regarding persistent vs per-connection scopes.
  - **Fix:** Documented that `journal_mode=WAL` persists in the DB header while `foreign_keys=ON` must run per connection.

- **[Med] | src/core/storage.py / save_investigation()**
  - **Issue:** Serialized investigation blobs had no size restrictions, risking database bloat.
  - **Fix:** Added a 50MB ceiling check (`MAX_INVESTIGATION_JSON_BYTES`) raising a ValueError on oversized payloads.

- **[Med] | src/core/models.py / VerificationResponse**
  - **Issue:** `created_at` timestamp could be regenerated upon deserialization if missing from raw JSON.
  - **Fix:** Added Pydantic `field_validator("created_at")` ensuring timestamps are preserved on read and write.

- **[Med] | Dockerfile**
  - **Issue:** Container base image `python:3.11-slim` was unpinned, risking unintended updates across image rebuilds.
  - **Fix:** Pinned the base image tag to `python:3.11.9-slim`.

- **[Med] | tests/test_pipeline.py / test_orchestrator_panama_leak_traversal**
  - **Issue:** Test asserted node counts without validating that specific expected corporate entities were retrieved.
  - **Fix:** Added assertions verifying specific known entities (`Brockville Corporation Ltd`, `Global Nominee Services Ltd`, `Johan A. Smyth`).

- **[Med] | tests/test_pipeline.py / test_api_verify_entity**
  - **Issue:** Testing compliance reports relied on live Gemini availability, which could fail in offline CI runs.
  - **Fix:** Verified deterministic rule-based fallback paths and isolated live API calls from breaking pipeline tests.

- **[Low] | src/api/app.py**
  - **Issue:** `correlation_id` was generated but only logged on caught exceptions, hindering end-to-end trace correlation.
  - **Fix:** Logged `correlation_id` immediately upon receiving an incoming verification request.

- **[Low] | src/agents/crawler.py / _init_mock_data()**
  - **Issue:** Canonical mock registry datasets were reconstructed on every crawler instantiation.
  - **Fix:** Extracted mock registry dictionary into a top-level module constant `MOCK_REGISTRY_DATA`.

- **[Low] | src/agents/graph_memory.py / find_controllers()**
  - **Issue:** Controller retrieval returned raw node IDs, forcing callers to write repetitive entity lookup loops.
  - **Fix:** Added `find_controller_entities()` helper returning resolved `List[Entity]` objects directly.

- **[Low] | src/agents/guardrails.py / enforce_read_only_boundary()**
  - **Issue:** Prohibited verb checks relied on implicit string conventions that lacked casing documentation.
  - **Fix:** Cleaned action token extraction with `.strip().lower().split("_")[0]` and added explanatory comments.

- **[Low] | src/agents/resolution.py / normalize_name()**
  - **Issue:** Corporate suffixes were stripped via iterative loops of individual regex replacements.
  - **Fix:** Precompiled suffixes into a single alternation regex (`_COMPILED_CORPORATE_SUFFIXES`) for single-pass replacement.

- **[Low] | src/agents/risk_scorer.py / FLAG_WEIGHTS**
  - **Issue:** `SANCTIONS_MATCH` flag weight existed in the model but was never triggered by entity attribute evaluations.
  - **Fix:** Added graph evaluation checking node metadata for `sanctions_match` or `is_sanctioned` flags.

- **[Low] | src/core/storage.py / get_audit_trail()**
  - **Issue:** Retrieval returned all audit logs in a single query without pagination support.
  - **Fix:** Added optional `limit` and `offset` SQL query parameters to `get_audit_trail()`.

- **[Low] | src/core/models.py / Entity.aliases**
  - **Issue:** Entity aliases stored duplicates when repeated across registry filings, increasing similarity comparison overhead.
  - **Fix:** Added Pydantic `field_validator("aliases")` that deduplicates entries while maintaining list ordering.

- **[Low] | docker-compose.yml**
  - **Issue:** Healthcheck definition existed only in Dockerfile and was missing from Compose services.
  - **Fix:** Added a native `healthcheck` block to `docker-compose.yml` querying `/v1/health`.

- **[Low] | tests/test_storage.py**
  - **Issue:** No test covered the empty audit trail retrieval branch.
  - **Fix:** Added tests for non-existent audit logs and verified pagination slicing in `test_storage_save_and_retrieve_audit_trail`.

- **[Low] | tests/test_pipeline.py**
  - **Issue:** Model validation limits on `max_depth` (`ge=1, le=8`) were not verified by automated tests.
  - **Fix:** Added parametrized unit test `test_verification_request_depth_bounds` asserting validation errors on invalid bounds.

## Skipped / Remaining (if any)
- None
