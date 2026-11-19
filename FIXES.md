## Fixed Issues
- **[Critical] | src/agents/orchestrator.py/run_investigation**
  - **Problem:** Rewriting edge endpoints to canonical IDs where both endpoints resolve to the same entity triggered `OwnershipEdge` self-loop validation and crashed the investigation.
  - **How it was fixed:** Added `if canonical_from == canonical_to: continue` before updating the edge to safely skip collapsed self-loops.

- **[Critical] | src/agents/graph_memory.py/add_edge**
  - **Problem:** Edge merging logic overwrote `EVIDENCE` with `HYPOTHESIS` when an incoming uncited edge reported higher raw confidence.
  - **How it was fixed:** Enforced priority mapping so `EVIDENCE` grade is preserved over `HYPOTHESIS` regardless of confidence score.

- **[High] | src/agents/crawler.py/BoundedDict**
  - **Problem:** `BoundedDict` lacked thread-safety, risking `RuntimeError: dictionary changed size during iteration` under concurrent requests.
  - **How it was fixed:** Added a `threading.Lock` protecting eviction and write operations in `__setitem__`.

- **[High] | src/agents/crawler.py/_fetch_companies_house_pscs_live**
  - **Problem:** PSC ID fallback used `uuid.uuid4().hex[:6]` when etag was missing, generating non-deterministic IDs and breaking deduplication.
  - **How it was fixed:** Derived deterministic fallback IDs using SHA256 hash of company number and person name.

- **[High] | src/agents/risk_scorer.py/evaluate_graph**
  - **Problem:** Checking `total_in_edges > 6` falsely flagged legitimate companies with >6 normal shareholders as fraudulent nominee factories.
  - **How it was fixed:** Removed `total_in_edges > 6`, restricting nominee factory detection to incoming nominee/director roles or nominee acting counts.

- **[High] | src/core/storage.py/save_audit_trail**
  - **Problem:** `json.dumps(entry.details)` lacked a fallback serializer, raising unhandled `TypeError` on non-primitive objects.
  - **How it was fixed:** Added `default=str` to `json.dumps` to guarantee serialization for datetimes, UUIDs, and custom types.

- **[High] | src/agents/guardrails.py/enforce_read_only_boundary**
  - **Problem:** Unanchored prefix matching `clean_action.startswith(v)` falsely flagged benign read actions like `postcode_lookup` as prohibited write operations.
  - **How it was fixed:** Enforced delimiter, end-of-string, and camelCase boundary matching for prohibited verb checks.

- **[Med] | src/agents/resolution.py/_batch_get_embeddings**
  - **Problem:** Sequential iteration in `_batch_get_embeddings` incurred multiple single-item API round-trips for embedding lookups.
  - **How it was fixed:** Batched all missing texts into a single `embed_content` API call with sequential fallback.

- **[Med] | src/api/app.py/_check_rate_limit**
  - **Problem:** Eviction iterated over the entire IP history dictionary on every request once size exceeded 1000 while holding the global lock.
  - **How it was fixed:** Throttled dictionary cleanup to execute at most once per rate limit window (60s).

- **[Med] | src/agents/resolution.py/EntityResolutionAgent**
  - **Problem:** Session embedding cache `_embedding_cache` was unbounded, risking memory bloat over time.
  - **How it was fixed:** Enforced a maximum capacity limit of 1000 entries with FIFO eviction on cache insertions.

- **[Med] | src/core/storage.py/get_audit_trail**
  - **Problem:** Corrupted `details_json` rows caused unhandled 500 errors when fetching investigation audit trails.
  - **How it was fixed:** Wrapped `json.loads` in a `try...except (json.JSONDecodeError, TypeError)` block returning an empty dict fallback.

- **[Med] | src/agents/risk_scorer.py/_normalize_jurisdiction**
  - **Problem:** Unmapped 3-letter country codes remained 3 letters and never matched 2-letter secrecy jurisdiction sets.
  - **How it was fixed:** Expanded `_JURISDICTION_ALPHA2_MAP` with comprehensive ISO-3 alpha mappings for financial centers and offshore jurisdictions.

- **[Med] | src/agents/report_generator.py/_generate_with_gemini**
  - **Problem:** Markdown-fenced or safety-blocked empty Gemini outputs crashed `ComplianceSummary.model_validate_json`.
  - **How it was fixed:** Stripped markdown code fences and verified non-empty content before JSON deserialization, falling back to rule-based generation if empty.

- **[Med] | src/api/app.py/health_check**
  - **Problem:** `/v1/health` returned healthy status without verifying SQLite database connectivity.
  - **How it was fixed:** Added a `SELECT 1` query probe against `storage._connection()`, returning 503 if unreachable.

- **[Low] | src/core/models.py/VerificationRequest**
  - **Problem:** `entity_name` accepted whitespace-only strings (e.g. `"   "`), triggering empty search queries.
  - **How it was fixed:** Added a `@field_validator` stripping whitespace and rejecting empty or blank strings.

- **[Low] | src/agents/orchestrator.py**
  - **Problem:** Dead module-level constant `MAX_TRAVERSAL_NODES = getattr(settings, "max_traversal_nodes", 500)` remained unused.
  - **How it was fixed:** Removed the dead module-level constant.

- **[Low] | src/api/app.py/_check_rate_limit**
  - **Problem:** `import ipaddress` was repeatedly executed inside the per-request rate limit check.
  - **How it was fixed:** Moved `import ipaddress` to top-level module imports.

- **[Low] | src/agents/risk_scorer.py/evaluate_graph**
  - **Problem:** `node.metadata.get("corporate_director_count", 0) > 50` raised `TypeError` if external APIs returned string counts.
  - **How it was fixed:** Coerced director count to integer using `int(raw_count or 0)`.

- **[Low] | src/core/models.py/Entity**
  - **Problem:** `deduplicate_aliases` validator returned `None` when `v is None` instead of an empty list.
  - **How it was fixed:** Returned `[]` when `v is None`.

- **[Low] | src/api/app.py/limit_request_size_middleware**
  - **Problem:** Deprecated `status.HTTP_413_REQUEST_ENTITY_TOO_LARGE` generated Starlette deprecation warnings in logs.
  - **How it was fixed:** Replaced with `status.HTTP_413_CONTENT_TOO_LARGE`.

- **[Low] | src/agents/crawler.py/close**
  - **Problem:** `close()` closed the HTTP client but left `self._http_client` referencing the closed instance.
  - **How it was fixed:** Set `self._http_client = None` after closing.

## Skipped / Remaining (if any)
- None
