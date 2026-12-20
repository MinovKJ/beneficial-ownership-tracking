# Aegis KYB — Autonomous Beneficial Ownership & AML Intelligence

API-first Know Your Business (KYB) and Ultimate Beneficial Owner (UBO) verification platform built by Team V0id for the Google DeepMind x Google Cloud Startup Buildathon India 2026.

- **Live Deployment (Cloud Run):** https://beneficial-ownership-tracking-336849680123.us-central1.run.app
- **Models:** Google Gemini 3.8 Flash (`gemini-3.8-flash`) and Gemini Embedding 2 (`gemini-embedding-2`)
- **GCP Project / Region:** `kyb-intelligence-buildathon` · `us-central1`
- **Test Suite:** 58/58 passing (`pytest tests/ -v`)
- **License:** Proprietary — All Rights Reserved ([LICENSE](LICENSE))

---

## Executive Summary

Verifying Ultimate Beneficial Owners (UBOs) is legally required under the U.S. Corporate Transparency Act, FATF Recommendations 24 and 25, and the EU AMLR/AMLD6 framework. Global AML, KYC, and sanctions fines exceeded $3.8B in 2025 (Fenergo), while manual due diligence costs $5.00–$44.95 per account (U.S. GAO) and 20–40 minutes per entity for cross-border shell structures.

Aegis KYB accepts a seed entity (company name, registration number, or individual) and returns a citation-grounded multi-hop ownership graph, compound effective ownership percentages, 3-tier sanctions screening results, topological risk indicators, a structured compliance summary, and a tamper-evident SHA-256 audit trail.

---

## Key Differentiators

| Capability | Legacy Providers | Aegis KYB |
|---|---|---|
| **Graph Traversal** | Static pre-compiled snapshots | Live multi-hop BFS traversal (depth 1–8, 500-node cap) |
| **Entity Resolution** | Exact string or basic fuzzy match | 4-pass resolution: Exact, Token-Set Overlap, SequenceMatcher, and Gemini Embedding 2 (3072-dim cosine similarity) |
| **Cross-Script Matching** | Misses Cyrillic, Arabic, and CJK transliterations | Multilingual vector similarity + NFKD Unicode normalization |
| **Citations** | Opaque proprietary records | Primary-source citation and evidence grade on every edge |
| **Audit Trail** | Mutable internal logs | SHA-256 cryptographic hash chain synced to SQLite WAL and Google BigQuery (`kyb_intelligence`) |
| **Compliance Decisions** | Unconstrained LLM output | Deterministic disposition guardrail override consistent with graph risk score |
| **Production Security** | Exposed interactive schemas | `/docs`, `/redoc`, and `/openapi.json` disabled; per-IP rate limiting; 12-pattern prompt-injection scan; non-root container |

---

## Multi-Agent Pipeline & Architecture

| Component | Responsibility | Primary Implementation |
|---|---|---|
| **FastAPI Gateway** | Request validation, size limits (1 MB), auth (`X-API-Key`), rate limits (20 req/min), security headers | [src/api/app.py](src/api/app.py) |
| **Orchestrator Agent** | Multi-hop BFS traversal loop, depth bounds, escalation handling | [src/agents/orchestrator.py](src/agents/orchestrator.py) |
| **Registry Crawler Agent** | Queries UK Companies House, GLEIF Global LEI, OpenCorporates, and ICIJ Offshore Leaks | [src/agents/crawler.py](src/agents/crawler.py) |
| **Entity Resolution Agent** | 4-pass deduplication and cross-script matching via Gemini Embedding 2 | [src/agents/resolution.py](src/agents/resolution.py) |
| **Graph Memory Agent** | NetworkX MultiDiGraph construction, compound UBO percentage math, cycle detection | [src/agents/graph_memory.py](src/agents/graph_memory.py) |
| **Sanctions Screener** | 3-tier screening: OpenSanctions API, local JSONL dataset, and built-in OFAC/UN/EU/UK seed list | [src/agents/sanctions_screener.py](src/agents/sanctions_screener.py) |
| **Risk Scoring Agent** | Structural anomaly flags: circular loops, nominee factories, secrecy jurisdictions, mass addresses | [src/agents/risk_scorer.py](src/agents/risk_scorer.py) |
| **Report Generator Agent** | Structured JSON narrative via Gemini 3.8 Flash (temperature 0.1) with retry and deterministic fallback | [src/agents/report_generator.py](src/agents/report_generator.py) |
| **Guardrail Monitor** | Prompt-injection scan (12 patterns + homoglyph normalization), citation grounding, disposition override | [src/agents/guardrails.py](src/agents/guardrails.py) |
| **Storage & Audit Ledger** | SQLite WAL persistence, SHA-256 hash chain verification, BigQuery lake export | [src/core/storage.py](src/core/storage.py), [src/core/bigquery_client.py](src/core/bigquery_client.py) |

---

## Real Data Sources & Benchmarks

| Benchmark Entity | Primary Data Source | Outcome & Risk Profile |
|---|---|---|
| **Sonnette Overseas Inc.** (`VG`) | ICIJ Offshore Leaks (Panama Papers) | Risk Score 1.00 (Critical) — `REJECT`; 100% UBO Sergei Roldugin (OFAC SDN match), Mossack Fonseca nominee links, Bank Rossiya indirect ownership |
| **DEEP MIND TECHNOLOGIES LIMITED** (`GB`) | UK Companies House Statutory Register (`#07386347`) | Risk Score 0.00 (Low) — `APPROVE`; verified PSC chain via Google Global Holdings LLC to Alphabet Inc. |
| **Brockville Corporation Ltd** (`VG`) | Topological AML Benchmark | Risk Score High — circular ownership loop detection across intermediate holdings |

---

## Cryptographic Audit Trail & BigQuery Compliance Lake

- Every investigation constructs an append-only SHA-256 hash chain starting from `GENESIS_ROOT_0000000000000000`, linking each block via `SHA256(prev_hash : timestamp : agent : action : details)`.
- Tampering with any historical entry breaks all subsequent block hashes and is detected by `StorageManager.verify_audit_trail_integrity`.
- Audit records, graph snapshots, and entity classifications sync to Google BigQuery dataset `kyb_intelligence` (tables `investigations`, `audit_trail`, `entities` defined in [scripts/bigquery_schema.sql](scripts/bigquery_schema.sql)) via `POST /v1/investigation/{investigation_id}/sync-bigquery`.

---

## Production Security & Hardening

- Interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are disabled in FastAPI (`docs_url=None`, `redoc_url=None`, `openapi_url=None`) to prevent schema exposure and unauthenticated Gemini prompt-injection sandboxing.
- Defensive HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`) are attached to every response.
- Per-IP sliding-window rate limiting (`20` requests/minute) and 1 MB request size enforcement protect all `/v1/*` verification, report, audit, and BigQuery sync endpoints.
- Containerized with a non-root user (`appuser`, UID 1000) in [Dockerfile](Dockerfile), with bundled local Tailwind fallback (`/static/tailwind.cdn.js`) for reliable UI rendering.
- See [SECURITY.md](SECURITY.md) for vulnerability reporting and [AUDIT.md](AUDIT.md) / [CHANGES.md](CHANGES.md) for security audit history.

---

## Local Setup & API Usage

1. **Install dependencies:** Clone `https://github.com/MinovKJ/beneficial-ownership-tracking.git`, copy `.env.example` to `.env`, and run `pip install -r requirements-dev.txt`.
2. **Configure environment variables in `.env`:** Set `GOOGLE_API_KEY`, `GCP_PROJECT_ID` (default `kyb-intelligence-buildathon`), `GCP_REGION` (`us-central1`), `GEMINI_MODEL` (`gemini-3.8-flash`), `EMBEDDING_MODEL` (`gemini-embedding-2`), and `API_SECRET_KEY`. Optional live connector keys: `COMPANIES_HOUSE_API_KEY`, `OPENCORPORATES_API_KEY`, `OPENSANCTIONS_API_KEY`.
3. **Run the API and Editorial Web UI (port 8000):** Run `uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload`, then open `http://localhost:8000`.
4. **Run the optional Streamlit dashboard (port 8501):** Run `streamlit run src/dashboard.py`.
5. **Run with Docker Compose:** Run `docker-compose up --build` (see [docker-compose.yml](docker-compose.yml)).
6. **Call the verification API:** Send `POST /v1/verify-entity` with headers `Content-Type: application/json` and `X-API-Key: <your_api_secret_key>` and JSON body `{"entity_name": "Sonnette Overseas Inc.", "jurisdiction": "VG", "max_depth": 3}`.
7. **Sync to BigQuery:** Send `POST /v1/investigation/{investigation_id}/sync-bigquery` with header `X-API-Key: <your_api_secret_key>`.

---

## Test Suite

Run all 58 automated test cases (55 test functions including parametrized boundary checks) with `pytest tests/ -v`.

| Test File | Coverage |
|---|---|
| [tests/test_pipeline.py](tests/test_pipeline.py) | End-to-end API endpoints, auth checks, depth bounds, rate limit (429), size limit (413), concurrency |
| [tests/test_audit_cryptography_and_real_data.py](tests/test_audit_cryptography_and_real_data.py) | SHA-256 chain verification, tamper detection, real Panama Papers and UK Companies House DeepMind traversals |
| [tests/test_bigquery_integration.py](tests/test_bigquery_integration.py) | BigQuery dataset formatting, sync endpoint, error handling |
| [tests/test_guardrails.py](tests/test_guardrails.py) | 12-pattern prompt-injection detection, NFKD homoglyph checks, citation & recommendation overrides |
| [tests/test_report_generator.py](tests/test_report_generator.py) | Gemini 3.8 Flash structured report synthesis and rule-based fallback paths |
| [tests/test_resolution.py](tests/test_resolution.py) | 4-pass entity resolution, cross-type merge prevention, Gemini Embedding 2 similarity |
| [tests/test_risk_scorer.py](tests/test_risk_scorer.py) | Circular ownership detection, nominee factory, secrecy jurisdiction, and clean entity scoring |
| [tests/test_sanctions_screener.py](tests/test_sanctions_screener.py) | Exact, fuzzy, and clean entity screening against consolidated sanctions lists |
| [tests/test_storage.py](tests/test_storage.py) | SQLite WAL persistence, investigation retrieval, audit trail storage |

---

## Team & License

- **Team:** Team V0id (Minov K Jomon)
- **License:** Proprietary & Source-Available Evaluation License — All Rights Reserved ([LICENSE](LICENSE)). Automated KYB outputs are decision-support tools only and do not constitute legal or regulatory compliance advice.
