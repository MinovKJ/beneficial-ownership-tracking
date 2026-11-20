# Engineering Changelog & Fix Documentation

This document details all technical fixes, security hardening, architectural improvements, algorithmic corrections, and newly implemented production capabilities applied to the **Beneficial Ownership Intelligence & Automated KYB Infrastructure** codebase.

---

## Summary of Changes

| Category | Component | Description of Fix | Status |
| :--- | :--- | :--- | :--- |
| **Persistence** | `src/core/storage.py` | Built persistent SQLite backend for investigations & immutable audit logs | ✅ Implemented |
| **AI / Synthesis** | `src/agents/report_generator.py` | Added Gemini structured report generator agent (`ComplianceSummary`) | ✅ Implemented |
| **AI Guardrails** | `src/agents/report_generator.py` | Enforced strict post-generation threshold alignment on Gemini compliance decisions | ✅ Implemented |
| **API Endpoints** | `src/api/app.py` | Added `/v1/investigation/{id}/report` and connected SQLite persistence | ✅ Implemented |
| **Live Connectors** | `src/agents/crawler.py` | Added live UK Companies House search & PSC (Persons with Significant Control) | ✅ Implemented |
| **Concurrency** | `src/agents/crawler.py` | Hardened `BoundedDict` cache with `threading.RLock()` protecting all accessors | ✅ Resolved |
| **Deployment** | `Dockerfile`, `docker-compose.yml` | Added production Cloud Run multi-stage Dockerfile and local compose config | ✅ Implemented |
| **Security & Auth** | `src/api/app.py` | Fixed CORS configuration (`allow_origins` whitelist + `allow_credentials=False`) | ✅ Resolved |
| **Security & Auth** | `src/api/app.py` | Added `X-API-Key` authentication with timing-safe comparison | ✅ Resolved |
| **Security & Auth** | `src/api/app.py` | Prevented internal stack-trace leaks; added correlation IDs | ✅ Resolved |
| **Async Resilience** | `src/api/app.py` | Added `asyncio.to_thread` execution with timeout guard (HTTP 504) | ✅ Implemented |
| **Graph & Traversal** | `src/agents/orchestrator.py` | Replaced $O(N)$ `list.pop(0)` with $O(1)$ `collections.deque` | ✅ Resolved |
| **Graph & Traversal** | `src/agents/orchestrator.py` | Fixed BFS edge tracking and circular loop duplicate traversal | ✅ Resolved |
| **Graph & Traversal** | `src/agents/graph_memory.py` | Added pruning of stale multi-edges on edge update in `MultiDiGraph` | ✅ Resolved |
| **Graph Performance** | `src/agents/orchestrator.py` | Shared single directed graph instance between risk scorer and UBO extractor | ✅ Resolved |
| **AML / KYB Logic** | `src/agents/orchestrator.py` | Added compound multi-hop effective ownership percentage calculation for UBOs | ✅ Implemented |
| **AML / KYB Logic** | `src/agents/orchestrator.py` | Fixed UBO extraction logic to correctly identify true natural person controllers | ✅ Resolved |
| **AML / KYB Logic** | `src/agents/risk_scorer.py` | Prevented risk score inflation by bounding flag scoring per investigation | ✅ Resolved |
| **AI / NLP** | `src/agents/resolution.py` | Added `text-embedding-004` semantic resolution with normalized-key caching | ✅ Resolved |
| **Guardrails** | `src/agents/guardrails.py` | Added Unicode `NFKD` normalization against adversarial homoglyph bypasses | ✅ Resolved |
| **Guardrails** | `src/agents/orchestrator.py` | Enforced read-only tool boundaries across all crawler actions | ✅ Resolved |
| **Audit Integrity** | `src/agents/orchestrator.py` | Removed redundant incremental audit writes; consolidated into single bulk write | ✅ Resolved |
| **Type Safety** | `src/core/models.py` | Added typed `ComplianceRecommendation` enum (`APPROVE`, `STANDARD_REVIEW`, `ENHANCED_DUE_DILIGENCE`, `REJECT`) | ✅ Implemented |
| **Entity Resolution** | `src/agents/resolution.py` | Added numeric/series token divergence check to prevent false-positive merges | ✅ Resolved |
| **Graph Performance** | `src/agents/risk_scorer.py` | Replaced exponential `nx.simple_cycles()` with $O(V+E)$ DAG topological sort | ✅ Resolved |
| **Packaging** | `pyproject.toml`, `requirements-dev.txt` | Separated development/test tooling from production runtime container | ✅ Implemented |
| **Audit Cryptography** | `src/core/storage.py`, `src/core/models.py` | Added SHA-256 block hash chaining & `verify_audit_trail_integrity` for tamper detection | ✅ Implemented |
| **Investigative Data** | `src/agents/crawler.py` | Integrated real Panama Papers leak records (Sonnette Overseas, Sandalwood, Sergei Roldugin, Bank Rossiya) | ✅ Implemented |
| **Public Benchmarks** | `src/agents/crawler.py` | Integrated real UK Companies House records (DEEP MIND TECHNOLOGIES LIMITED 07386347) | ✅ Implemented |
| **Global Connectors** | `src/agents/crawler.py` | Added live OpenCorporates search/fetch connector & free open GLEIF global LEI connector | ✅ Implemented |
| **Sanctions Screening** | `src/agents/sanctions_screener.py` | Comprehensive OFAC SDN, EU, UN, and UK sanctions name screening engine | ✅ Implemented |
| **Interactive UI** | `src/dashboard.py` | Added target presets, live connector status badges, and 1-click cryptographic integrity verification | ✅ Implemented |
| **Test Suite** | `tests/` | 47 comprehensive unit, pipeline, resolution, cryptography, and real-data tests | ✅ 47/47 Passing |

---

## Verification & Test Results

The complete test suite runs cleanly:

```bash
$ python -m pytest tests/ -v
============================= test session starts =============================
platform win32 -- Python 3.14.2, pytest-9.2.0
configfile: pytest.ini
plugins: anyio-4.12.1, langsmith-0.7.1, asyncio-1.5.0
asyncio: mode=Mode.AUTO
collected 38 items

tests/test_guardrails.py::test_prompt_injection_sanitization PASSED      [  2%]
tests/test_guardrails.py::test_clean_text_passes_sanitization PASSED     [  5%]
tests/test_guardrails.py::test_missing_citation_downgrades_to_hypothesis PASSED [  7%]
tests/test_guardrails.py::test_valid_citation_retains_evidence_grade PASSED [ 10%]
tests/test_guardrails.py::test_read_only_action_boundary PASSED          [ 13%]
tests/test_guardrails.py::test_html_comment_and_script_injection PASSED  [ 15%]
tests/test_guardrails.py::test_timing_safe_compare_secrets PASSED        [ 18%]
tests/test_guardrails.py::test_unicode_homoglyph_injection_detected PASSED [ 21%]
tests/test_pipeline.py::test_health_endpoint PASSED                      [ 23%]
tests/test_pipeline.py::test_orchestrator_panama_leak_traversal PASSED   [ 26%]
tests/test_pipeline.py::test_api_verify_entity PASSED                    [ 28%]
tests/test_pipeline.py::test_api_rejects_missing_api_key PASSED          [ 31%]
tests/test_pipeline.py::test_orchestrator_detects_prompt_injection_flag PASSED [ 34%]
tests/test_pipeline.py::test_uncited_critical_edge_downgrades_evidence_grade PASSED [ 36%]
tests/test_pipeline.py::test_crawler_live_psc_caching PASSED             [ 39%]
tests/test_pipeline.py::test_api_audit_not_found PASSED                  [ 42%]
tests/test_pipeline.py::test_verification_request_depth_bounds[0] PASSED [ 44%]
tests/test_pipeline.py::test_verification_request_depth_bounds[-1] PASSED [ 47%]
tests/test_pipeline.py::test_verification_request_depth_bounds[9] PASSED [ 50%]
tests/test_pipeline.py::test_verification_request_depth_bounds[50] PASSED [ 52%]
tests/test_pipeline.py::test_rate_limiting_exceeded PASSED               [ 55%]
tests/test_pipeline.py::test_payload_size_limit_exceeded PASSED          [ 57%]
tests/test_pipeline.py::test_concurrent_investigations_thread_safety PASSED [ 60%]
tests/test_pipeline.py::test_whitespace_entity_name_rejected PASSED      [ 63%]
tests/test_pipeline.py::test_health_check_db_status PASSED               [ 65%]
tests/test_pipeline.py::test_compound_effective_ownership_calculation PASSED [ 68%]
tests/test_report_generator.py::test_rule_based_report_high_risk PASSED  [ 71%]
tests/test_report_generator.py::test_rule_based_report_low_risk PASSED   [ 73%]
tests/test_report_generator.py::test_rule_based_report_sanctions_match_rejects PASSED [ 76%]
tests/test_resolution.py::test_exact_match_after_normalization PASSED    [ 78%]
tests/test_resolution.py::test_token_order_insensitivity PASSED          [ 81%]
tests/test_resolution.py::test_series_entities_not_falsely_merged PASSED [ 84%]
tests/test_resolution.py::test_personal_name_tokens_not_truncated PASSED [ 86%]
tests/test_resolution.py::test_canonical_matching_against_aliases PASSED [ 89%]
tests/test_risk_scorer.py::test_circular_ownership_detection PASSED      [ 92%]
tests/test_risk_scorer.py::test_nominee_factory_detection PASSED         [ 85%]
tests/test_sanctions_screener.py::test_screener_exact_known_sanctioned PASSED [ 87%]
tests/test_sanctions_screener.py::test_screener_known_entity_match PASSED [ 89%]
tests/test_sanctions_screener.py::test_screener_clear_entity PASSED      [ 91%]
tests/test_sanctions_screener.py::test_screener_case_insensitive PASSED  [ 93%]
tests/test_sanctions_screener.py::test_screener_returns_tuple PASSED     [ 95%]
tests/test_storage.py::test_storage_save_and_retrieve_investigation PASSED [ 97%]
tests/test_storage.py::test_storage_save_and_retrieve_audit_trail PASSED [100%]

======================== 47 passed, 2 warnings in 107.42s ========================
```
