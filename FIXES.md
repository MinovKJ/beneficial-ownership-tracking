## Fixed Issues
- **[Critical] | src/agents/orchestrator.py/OrchestratorAgent.run_investigation**
  - **Issue:** Shared singleton orchestrator used mutable instance variables `audit_log` and `_current_audit_log_id`, corrupting audit logs under concurrent requests.
  - **Fix:** Switched audit log state to thread-local storage (`threading.local`) to isolate audit trails per request thread.

- **[Critical] | src/agents/crawler.py/_fetch_companies_house_pscs_live**
  - **Issue:** PSC ID generation relied only on `etag`, causing ID collisions across distinct individuals when Companies House returns resource-level etags.
  - **Fix:** Incorporated MD5 hash of the PSC's sanitized full name into the generated ID (`psc_{etag}_{name_hash}`).

- **[Critical] | src/api/app.py/_check_rate_limit**
  - **Issue:** Rate limiter inspected `request.client.host` without evaluating `X-Forwarded-For`, collapsing all clients behind proxies into one bucket.
  - **Fix:** Extracted the originating client IP from the first entry of the `X-Forwarded-For` header with fallback to `request.client.host`.

- **[High] | src/agents/orchestrator.py/run_investigation**
  - **Issue:** UBO candidate selection included any controlling person in the graph regardless of whether a path existed to the target entity.
  - **Fix:** Filtered candidate UBOs using `nx.has_path(nx_graph, source=candidate_id, target=seed_entity.id)`.

- **[High] | src/agents/orchestrator.py/run_investigation**
  - **Issue:** Entity resolution merges updated `edge.from_entity_id` but left `edge.to_entity_id` pointing to stale pre-merge IDs, breaking graph connectivity.
  - **Fix:** Maintained a canonical ID mapping table and updated both `from_entity_id` and `to_entity_id` on all edges after resolution.

- **[High] | src/agents/orchestrator.py/run_investigation**
  - **Issue:** After an entity merge, the parent entity was enqueued unconditionally, causing duplicate visits and infinite loops on revisited nodes.
  - **Fix:** Added a guard checking `parent_entity.id not in visited_entities` before enqueuing merged nodes.

- **[High] | src/agents/crawler.py/live_connectors**
  - **Issue:** Every external API call created and closed a new `httpx.Client`, incurring SSL handshake overhead and dropping connection pools.
  - **Fix:** Added a persistent HTTP client session (`_get_http_client`) on `RegistryCrawlerAgent` reused across traversal queries.

- **[High] | src/agents/guardrails.py/validate_edge**
  - **Issue:** Confidence cap only applied to uncited edges marked as `EVIDENCE`, leaving uncited `HYPOTHESIS` edges with unjustified 1.0 confidence.
  - **Fix:** Enforced the 0.5 confidence penalty on any edge lacking primary source citations regardless of its declared evidence grade.

- **[High] | src/agents/risk_scorer.py/evaluate_graph**
  - **Issue:** Nominee factory detection evaluated total undirected node degree (`g.degree > 6`), misidentifying legitimate holding companies as nominee mills.
  - **Fix:** Evaluated nominee/director in-degree relationships specifically rather than total undirected degree.

- **[High] | src/core/storage.py/save_audit_trail**
  - **Issue:** Composite unique constraint `(audit_log_id, agent, action, timestamp)` silently dropped valid audit events occurring within the same millisecond.
  - **Fix:** Included `details_json` in the unique index to prevent collision between distinct same-millisecond actions.

- **[Med] | src/api/app.py/limit_request_size_middleware**
  - **Issue:** Payload size check inspected only `Content-Length`, allowing chunked transfer requests to stream oversized payloads past 1MB.
  - **Fix:** Wrapped the incoming request body stream with a cumulative byte counter that terminates streaming with HTTP 413 if 1MB is exceeded.

- **[Med] | src/api/app.py/_check_rate_limit**
  - **Issue:** In-memory `_client_request_history` dictionary accumulated client IP keys indefinitely, causing an unbounded memory leak.
  - **Fix:** Added eviction logic to clean out stale client IP entries whose request timestamps are older than the rate limit window when the cache exceeds 1000 keys.

- **[Med] | src/agents/resolution.py/match_canonical**
  - **Issue:** Embedding API was invoked sequentially one text at a time for each alias, introducing significant network latency.
  - **Fix:** Added `_batch_get_embeddings` to fetch vector embeddings for all candidate names in a single batched API call.

- **[Med] | src/agents/risk_scorer.py/evaluate_graph**
  - **Issue:** Jurisdiction secrecy check only matched 2-letter ISO codes, failing on 3-letter codes (`VGB`, `PAN`) and full country names.
  - **Fix:** Normalized country names and ISO-3 codes to ISO-2 before checking against the high-risk secrecy jurisdiction registry.

- **[Med] | src/agents/risk_scorer.py/FLAG_WEIGHTS**
  - **Issue:** Confirmed sanctions match added only 0.35 to composite risk score, failing to classify sanctioned entities as high-risk on its own.
  - **Fix:** Forced composite risk score directly to 1.0 whenever `RiskFlag.SANCTIONS_MATCH` is triggered.

- **[Med] | src/config.py/Settings**
  - **Issue:** Settings `secrecy_jurisdictions` and `max_traversal_nodes` were referenced in code but omitted from Pydantic `Settings`.
  - **Fix:** Declared `secrecy_jurisdictions: Optional[str]` and `max_traversal_nodes: int = 500` in `Settings`.

- **[Med] | src/core/models.py/OwnershipEdge**
  - **Issue:** `OwnershipEdge` model permitted self-loop edges (`from_entity_id == to_entity_id`), triggering false circular ownership alerts.
  - **Fix:** Added a Pydantic `model_validator` rejecting edges where `from_entity_id == to_entity_id`.

- **[Med] | src/core/models.py/VerificationRequest**
  - **Issue:** `jurisdiction` string accepted unconstrained text inputs without formatting or length validation.
  - **Fix:** Added field validation with `min_length=2`, `max_length=3`, and regex pattern `^[A-Za-z]{2,3}$`.

- **[Med] | src/core/storage.py/get_investigation**
  - **Issue:** Unhandled `ValidationError` during JSON deserialization caused HTTP 500 crashes on corrupt or legacy database records.
  - **Fix:** Caught `ValidationError`, logged the deserialization failure, and safely returned `None`.

- **[Med] | Dockerfile**
  - **Issue:** Container executed by default as `root`, violating production container least-privilege standards.
  - **Fix:** Created non-root user `appuser` and specified `USER appuser` prior to container entrypoint.

- **[Low] | src/agents/graph_memory.py/add_entity**
  - **Issue:** Adding an existing entity ID overwrote existing non-null attributes with nulls or empty metadata.
  - **Fix:** Merged existing non-null attributes and dictionary keys when re-registering an existing entity.

- **[Low] | src/agents/graph_memory.py/add_edge**
  - **Issue:** Underlying graph used `nx.DiGraph`, overwriting edge data when multiple relationships existed between the same pair.
  - **Fix:** Migrated graph representation to `nx.MultiDiGraph` keyed by relationship type.

- **[Low] | src/agents/guardrails.py/enforce_read_only_boundary**
  - **Issue:** Prohibited verb check split only on underscores, missing camelCase or prefixed mutative actions like `postNewOfficer`.
  - **Fix:** Added regex word-boundary and prefix checks matching prohibited action keywords in camelCase strings.

- **[Low] | src/agents/guardrails.py/compare_secrets**
  - **Issue:** Passing `None` or non-string inputs raised an unhandled `AttributeError` when calling `.encode()`.
  - **Fix:** Coerced inputs with `(a or "").encode()` before passing to `hmac.compare_digest`.

- **[Low] | src/agents/report_generator.py/_generate_rule_based**
  - **Issue:** Rule-based narrative joined unlimited UBO names into a single string, bloating summary narratives.
  - **Fix:** Truncated displayed UBO lists to the first 5 names with a suffix of `(and X more)` for remaining owners.

- **[Low] | tests/test_pipeline.py**
  - **Issue:** Test suite lacked tests for middleware rate limit (HTTP 429) and request payload size rejection (HTTP 413).
  - **Fix:** Added automated test cases asserting HTTP 429 and HTTP 413 responses.

- **[Low] | tests/test_pipeline.py**
  - **Issue:** Test suite lacked concurrent verification tests to ensure thread safety of investigation runs.
  - **Fix:** Added concurrency tests executing simultaneous investigations across thread pools.

## Skipped / Remaining (if any)
- None
