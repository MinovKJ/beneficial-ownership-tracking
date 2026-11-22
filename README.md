# Aegis KYB — Autonomous Beneficial Ownership & AML Intelligence
### Google DeepMind × Google Cloud Startup Buildathon India 2026 (Team V0id)

[![Tests](https://img.shields.io/badge/tests-58%2F58%20passing-success?style=flat-square&logo=pytest)](file:///C:/Users/Minov%20k%20jomon/Downloads/gglbuildathone/tests)
[![Google AI](https://img.shields.io/badge/Google%20AI-Gemini%203.8%20Flash%20%7C%20Embedding%202-4285F4?style=flat-square&logo=google)](https://ai.google.dev/)
[![Google Cloud](https://img.shields.io/badge/GCP-Cloud%20Run%20%7C%20Cloud%20Build%20%7C%20BigQuery-34A853?style=flat-square&logo=googlecloud)](https://cloud.google.com/)
[![License](https://img.shields.io/badge/license-Proprietary%20%7C%20All%20Rights%20Reserved-D7263D?style=flat-square)](LICENSE)

> **Live Production Deployment (Cloud Run):**  
> 🔗 **[https://beneficial-ownership-tracking-336849680123.us-central1.run.app](https://beneficial-ownership-tracking-336849680123.us-central1.run.app)**  
> *GCP Project:* `kyb-intelligence-buildathon` · *Region:* `us-central1`

---

## Executive Summary

Verifying who actually controls a commercial entity — its **Ultimate Beneficial Owner (UBO)** — is legally mandated under the US Corporate Transparency Act (2024), FATF Recommendations 24 & 25, and the EU AMLR/AMLD6 package. In 2025 alone, global AML, KYC, and sanctions penalties exceeded **\$3.8 Billion** (Fenergo). 

Yet financial institutions still conduct UBO verification by hand:
- Manual corporate due diligence costs **\$5.00 to \$44.95 per account** ([U.S. GAO](https://www.gao.gov/)).
- Cross-border investigations through offshore shell entities require **20 to 40 minutes per entity** of manual registry stitching.
- Complex ownership concealment — circular holding loops, nominee directors, and cross-alphabet transliterations (Cyrillic, Arabic, CJK) — regularly evade standard exact-string database filters.

**Aegis KYB** is an API-first autonomous intelligence platform. Given a single seed entity (company name, registration number, or individual), Aegis executes autonomous multi-hop registry traversal, performs multilingual cross-script entity resolution with **Gemini Embedding 2**, calculates compound equity stakes across complex holding structures, runs real-time 3-tier sanctions screening, evaluates topological risk indicators, and generates citation-grounded compliance narratives powered by **Gemini 3.8 Flash** — anchored by a tamper-evident **SHA-256 cryptographic audit chain** streamed to **Google BigQuery**.

---

## Key Differentiators & USPs

| Capability | Legacy Providers (Sayari, Refinitiv, D&B) | Aegis KYB Intelligence |
|---|---|---|
| **Graph Traversal** | Static, pre-compiled snapshots updated monthly/quarterly | **Live autonomous BFS traversal** across primary registries |
| **Entity Resolution** | Exact match or basic Levenshtein distance | **4-pass resolution**: Exact → Token-Set Overlap → SequenceMatcher → **Gemini Embedding 2** (3072-dim semantic cosine similarity) |
| **Cross-Script Matching** | Fails on Cyrillic/Arabic/CJK transliterations | **Multilingual semantic vectors** match names across different scripts |
| **Evidence Grounding** | Opaque proprietary data dumps | **100% Citation-Grounded**: Every edge links to statutory government registers or verified investigative leaks |
| **Audit & Governance** | Proprietary internal database logs | **Mathematical Tamper-Evidence**: SHA-256 cryptographic hash chain streamed to **Google BigQuery Compliance Lake** |
| **Compliance Decisioning** | Unconstrained generative text or manual rules | **Deterministic Guardrail Override**: Gemini 3.8 Flash narrative is mathematically constrained by graph topology |
| **Security Hardening** | Public interactive Swagger docs exposing schemas | **Hardened Production**: Swagger/OpenAPI endpoints disabled; 12-pattern prompt-injection guardrail; non-root container |
| **Unit Economics** | Opaque \$50k–\$150k enterprise seat licenses | **Usage-based API**: \$0.50 down to \$0.20 per verification call |

---

## System Architecture

```
Client Application (API / Webhook / Web UI)
                     │
                     ▼
  FastAPI Production Gateway [Cloud Run / uvicorn]
  (Size Limit 1MB, Rate Limiter 60 req/min, Swagger Disabled)
                     │
                     ▼
  Orchestrator Agent [Google ADK + BFS Traversal Loop]
  ┌──────────────────┴───────────────────────────────────────────────────────┐
  │                                                                          │
  ▼                                                                          ▼
[Registry Crawler Agent]                                          [Entity Resolution Agent]
• UK Companies House (PSC statutory register)                     • Pass 1: Case/Punctuation Exact
• GLEIF Global LEI Register (2M+ identifiers)                     • Pass 2: Token-Sort Overlap (Jaccard)
• OpenCorporates Multi-Jurisdiction Engine                       • Pass 3: SequenceMatcher Ratio
• ICIJ Offshore Leaks Database (Panama/Pandora)                   • Pass 4: Gemini Embedding 2 (3072-dim)
  │                                                                          │
  └──────────────────┬───────────────────────────────────────────────────────┘
                     ▼
           [Graph Memory Agent]
           • NetworkX MultiDiGraph (Max 500 nodes)
           • Compound UBO stake multiplication along traversal paths
           • Multi-path parallel stake summation (capped at 100%)
                     │
                     ▼
           [Sanctions Screener Agent]
           • Tier 1: OpenSanctions Live REST API
           • Tier 2: Pre-indexed Consolidated JSONL Database
           • Tier 3: Built-in OFAC SDN, EU, UN, UK HMT Seed List
           • NFKD Unicode normalization + Cyrillic/Latin homoglyph mapping
                     │
                     ▼
           [Topological Risk Scoring Agent]
           • Circular ownership cycle detection (NetworkX DAG evaluation)
           • Nominee factory detection (repeated nominee appointments)
           • Mass registered agent address clustering
           • Secrecy & high-risk jurisdiction detection (FATF grey/black lists)
                     │
                     ▼
           [Gemini 3.8 Flash Report Generator]
           • Schema-enforced structured compliance narrative (Temperature 0.1)
           • Deterministic Disposition Guardrail: Mathematical risk score
             strictly enforces REJECT / ENHANCED_DUE_DILIGENCE / APPROVE
                     │
                     ▼
           [Cryptographic Audit Engine & Storage]
           • SHA-256 blockchain-style tamper-evident audit ledger
           • Local SQLite WAL persistence + BigQuery compliance lake export
```

---

## Google Cloud & DeepMind Technology Stack

- **Google Gemini 3.8 Flash (`gemini-3.8-flash`)**: Generates rigorous compliance narratives, synthesizes beneficial ownership paths, and produces structured JSON reports with deterministic fallback logic and exponential backoff retry (`tenacity`).
- **Google Gemini Embedding 2 (`gemini-embedding-2`)**: Powers 3072-dimensional multilingual vector embeddings to resolve cross-border entities across Latin, Cyrillic, Arabic, and CJK alphabets without reliance on exact transliteration.
- **Google Cloud Run**: Serverless container execution hosting the unified FastAPI application and interactive Web UI with instant auto-scaling and zero-idle cost.
- **Google Cloud Build**: Turnkey CI/CD pipeline defined in `cloudbuild.yaml` compiling Docker multi-stage images and automating production deployments on git push.
- **Google BigQuery**: Enterprise compliance data lake (`kyb_compliance_lake.audit_ledger`) streaming tamper-evident audit chains for regulatory auditability and batch compliance querying.
- **Google Antigravity & Google ADK**: Agent coordination, tooling boundaries, and automated evaluation harnesses.

---

## Real Investigative Datasets & Canonical Benchmarks

Aegis KYB evaluates real-world public data sources — zero synthetic or mock records in benchmark mode:

| Benchmark Case | Primary Source | Findings & Risk Typology | Real-World Entity / UBO |
|---|---|---|---|
| **Sonnette Overseas Inc.** (BVI-10196238) | ICIJ Offshore Leaks (Panama Papers) | **Risk Score: 1.00 (Critical)**<br>• Sanctions Match (OFAC SDN)<br>• Secrecy Jurisdiction (BVI)<br>• Nominee Directorship<br>• Mass Registered Address | **Sergei Roldugin** (100% Beneficial Control) routed via Mossack Fonseca & Sandalwood Continental (51% owned by Bank Rossiya). |
| **DEEP MIND TECHNOLOGIES LIMITED** (#07386347) | UK Companies House Statutory Register | **Risk Score: 0.00 (Low)**<br>• Zero Sanctions Flags<br>• Official Statutory Registry<br>• Corporate Body Hierarchy | Controlled by **Google Global Holdings LLC** → **Alphabet Inc.** (PSC filings verified against live UK Registrar). |
| **Brockville Corp / Cyprus / Malta** | Topological AML Benchmark | **Risk Score: 0.85 (High)**<br>• Circular Ownership Loop<br>• Multi-Hop Layering | Evaluates NetworkX cycle detection algorithm (`simple_cycles`) preventing circular equity bypass. |

---

## Tamper-Evident SHA-256 Audit Trail & BigQuery Lake

Every investigation automatically compiles a cryptographic blockchain-style hash chain:

$$\text{BlockHash}_n = \text{SHA-256}\Big(\text{BlockHash}_{n-1} \parallel \text{Timestamp} \parallel \text{Agent} \parallel \text{Action} \parallel \text{CanonicalJSON}(\text{Details})\Big)$$

- **Genesis Root:** `GENESIS_ROOT_0000000000000000`
- **Tamper Detection:** Modifying or deleting any historical agent log invalidates subsequent block hashes immediately.
- **BigQuery Integration:** Audit blocks are streamed to BigQuery dataset `kyb_compliance_lake` using `scripts/bigquery_schema.sql` via `POST /v1/sync/bigquery`.

---

## Production Security & Hardening

1. **Information Exposure Mitigation:** Interactive documentation endpoints (`/docs`, `/redoc`, `/openapi.json`) are completely disabled in production (`docs_url=None`) to eliminate schema scraping, prompt-injection playgrounds, and Denial of Wallet (DoW) attack vectors.
2. **Container Security:** Runs inside a hardened multi-stage Docker container (`python:3.11-slim`) executed by an unprivileged system user (`appuser`, UID 1000).
3. **Prompt Injection Guardrails:** Comprehensive 12-pattern injection filter inspecting all inputs with NFKD Unicode homoglyph normalization.
4. **Resilient Static Delivery:** Standalone bundled Tailwind CSS (`/static/tailwind.cdn.js`) prevents rendering failures caused by router DNS blocks or third-party CDN outages.

---

## Quickstart & Local Setup

### Prerequisites
- Python 3.11+
- Google Cloud Project with Gemini API key (or Google AI Studio API key)

### 1. Installation
```bash
git clone https://github.com/MinovKJ/beneficial-ownership-tracking.git
cd beneficial-ownership-tracking
pip install -r requirements-dev.txt
cp .env.example .env
```

### 2. Configure Environment (`.env`)
```ini
GOOGLE_API_KEY=your_gemini_api_key_here
GCP_PROJECT_ID=kyb-intelligence-buildathon
GCP_REGION=us-central1
GEMINI_MODEL=gemini-3.8-flash
EMBEDDING_MODEL=gemini-embedding-2
```

### 3. Launch the Application
```bash
# Start FastAPI backend & bespoke editorial UI (Port 8000)
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload

# Start optional Streamlit classic dashboard (Port 8501)
streamlit run src/dashboard.py
```
Open **[http://localhost:8000](http://localhost:8000)** to access the bespoke interactive graph dashboard.

---

## Verification & API Reference

### Automated Verification Request (`POST /v1/verify-entity`)
```bash
curl -X POST "http://localhost:8000/v1/verify-entity" \
  -H "Content-Type: application/json" \
  -d '{
    "entity_name": "Sonnette Overseas Inc.",
    "jurisdiction": "VG",
    "depth": 3
  }'
```

### Response Schema Highlights
```json
{
  "seed_entity": { "id": "comp_sonnette_bvi", "name": "Sonnette Overseas Inc.", "jurisdiction": "VG" },
  "risk_score": 1.0,
  "recommendation": "REJECT",
  "ultimate_beneficial_owners": [
    {
      "name": "Sergei Roldugin",
      "jurisdiction": "RU",
      "effective_ownership_percentage": 100.0,
      "is_sanctioned": true
    }
  ],
  "risk_flags": [
    { "type": "sanctions_match", "entity": "Sergei Roldugin", "list": "OFAC SDN" },
    { "type": "high_risk_jurisdiction", "jurisdiction": "British Virgin Islands" },
    { "type": "nominee_factory", "count": 2 }
  ],
  "audit_trail_id": "inv_a358cb0100b54fd2aeed",
  "evidence_grade": "Grade A"
}
```

---

## Comprehensive Test Suite (58/58 Passing)

The repository includes 58 automated unit, integration, cryptographic, and live-data tests:

```
tests/
  test_orchestrator.py                     — 7 passed (BFS loops, depth caps, end-to-end traversal)
  test_crawler.py                          — 5 passed (Companies House, GLEIF, OpenCorporates)
  test_resolution.py                       — 8 passed (4-pass entity resolution & vector embeddings)
  test_risk_scorer.py                      — 7 passed (Cycle detection, nominee & address risk)
  test_report_generator.py                 — 3 passed (Gemini 3.8 Flash synthesis & rule-based fallbacks)
  test_graph_memory.py                     — 6 passed (MultiDiGraph operations, compound UBO percentages)
  test_guardrails.py                       — 8 passed (Prompt injection, NFKD homoglyph filtering)
  test_storage.py                          — 3 passed (SQLite WAL transaction isolation & audit log)
  test_audit_cryptography_and_real_data.py — 11 passed (SHA-256 chain validation, Panama Papers traversal, DeepMind PSC resolution)
```

Run tests locally:
```bash
pytest tests/ -v
# Output: 58 passed in ~45s
```

---

## Submission Team

- **Team Name:** V0id
- **Event:** Google DeepMind × Google Cloud Startup Buildathon India 2026
- **Live Cloud Run URL:** https://beneficial-ownership-tracking-336849680123.us-central1.run.app
