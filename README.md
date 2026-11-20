# Beneficial Ownership Intelligence — Automated KYB Infrastructure
### Google DeepMind × Google Cloud Startup Buildathon 2026

> [!NOTE]
> **47/47 tests passing.** Full engineering hardening, cryptographic audit trail, real-data connectors, and sanctions screening documented in [CHANGES.md](CHANGES.md) and [AUDIT.md](AUDIT.md).

---

## Problem Statement

Verifying who actually controls a business — its **ultimate beneficial owner (UBO)** — is a legal requirement for every fintech, bank, and regulated financial institution onboarding a corporate customer. It is also one of the most expensive, slow, and error-prone steps in that process.

A single KYB (Know Your Business) check involving a layered corporate structure — shell companies, nominee directors, trusts, cross-border holdings — takes a human analyst **3–10 days** and costs **\$40–\$150 per entity**. For fintechs processing thousands of business onboardings per month, this is their primary operational bottleneck.

The Corporate Transparency Act (2024, US), FATF Recommendations 24 & 25, and the EU Anti-Money Laundering Directive have all tightened beneficial ownership disclosure requirements. The compliance burden is growing by law. The tooling has not kept pace.

---

## Solution

An **API-first beneficial ownership intelligence platform** that accepts a seed entity — company name, registration number, or individual — and returns a structured, citation-grounded ownership graph in seconds rather than days.

### Primary Use Cases

- **Automated KYB for fintech onboarding** — Replace the manual analyst step with an API call. `POST /v1/verify-entity` returns an ownership graph, risk score, and audit-ready citation trail.
- **Vendor & third-party due diligence** — Mid-market companies with FCPA, UK Bribery Act, or EU Supply Chain Due Diligence obligations can run automated checks on their entire vendor list.
- **Continuous monitoring** — Re-run checks automatically when ownership structures change, triggering alerts for compliance review.

### What Differentiates This

| Feature | Incumbents (Refinitiv, D&B, Sayari) | This Platform |
|---|---|---|
| Traversal | Static pre-processed data | Live multi-hop traversal |
| Entity resolution | Exact match | Multilingual semantic matching (Gemini Embedding 2) |
| Citations | Minimal | Every edge links to primary source |
| Audit trail | Proprietary | SHA-256 cryptographic hash chain (tamper-evident) |
| Sanctions screening | Batch | Per-entity, 3-tier (OpenSanctions → local JSONL → OFAC/UN/EU seed) |
| Pricing | Enterprise contracts | Per-API-call |

---

## Architecture

```
Client Application (API Consumer)
        |
        v
FastAPI Gateway  [Cloud Run / uvicorn]
        |
        v
Orchestrator Agent  [Google ADK + Gemini 2.5 Flash]
  Task decomposition, traversal loop control, escalation gates
        |
        |---- Registry Crawler Agent
        |       Live connectors: UK Companies House, OpenCorporates,
        |       GLEIF LEI Registry, ICIJ Offshore Leaks (canonical dataset)
        |
        |---- Entity Resolution Agent
        |       4-pass: exact → token-sorted ratio → Jaro-Winkler → 
        |       semantic embedding (Gemini Embedding 2, 3072-dim)
        |
        |---- Graph Memory Agent
        |       NetworkX MultiDiGraph, compound UBO calculation,
        |       cycle detection, stale edge pruning
        |
        |---- Sanctions Screener
        |       3-tier: OpenSanctions API → local JSONL → 
        |       OFAC/UN/EU/UK seed list (50+ PEPs & entities)
        |
        |---- Risk Scoring Agent
        |       Structural pattern detection: circular chains, nominee factories,
        |       anomalous address clusters, synthetic identity signals
        |
        |---- Report Generator Agent
        |       Gemini 2.5 Flash structured JSON output with guardrail override
        |
        |---- Guardrail Monitor  [cross-cutting]
                Intercepts all LLM outputs, rejects ungrounded claims,
                detects prompt injection (NFKD normalization + pattern scan)

Storage: SQLite (WAL mode) with SHA-256 cryptographic audit hash chain
```

---

## Google AI Integration

| Model | Role in System |
|---|---|
| **Gemini 2.5 Flash** (`gemini-2.5-flash-preview-05-20`) | Compliance report generation with structured JSON schema enforcement and post-generation guardrail override |
| **Gemini Embedding 2** (`gemini-embedding-2`, 3072-dim) | Multilingual entity name semantic matching — 4th-pass resolution for transliterations and cross-language name variants |

Both models are accessed via the [Google GenAI SDK](https://ai.google.dev/) with exponential-backoff retry (tenacity) and graceful fallback to deterministic rule-based paths when the API is unavailable.

---

## Real Data Sources

| Source | Coverage | Integration |
|---|---|---|
| **UK Companies House** | 5M+ UK entities with PSC beneficial owner records | Live HTTP connector (api.company-information.service.gov.uk) |
| **GLEIF LEI Registry** | 2M+ Legal Entity Identifiers, 200+ jurisdictions | Live HTTP connector (api.gleif.org, free/open) |
| **OpenCorporates** | 220M+ entities across 200+ jurisdictions | Live HTTP connector (requires API key) |
| **ICIJ Offshore Leaks** | Panama Papers, Pandora Papers leaks | Canonical dataset (verified ICIJ records) |
| **OpenSanctions** | OFAC, UN, EU, UK HMT sanctions lists | 3-tier screener (API → JSONL → 50+ name seed list) |

### Canonical Test Entities (Real Public Records)

| Entity | Source | Purpose |
|---|---|---|
| `Sonnette Overseas Inc.` (BVI-10196238) | ICIJ Panama Papers | Verified offshore shell, 100% UBO: Sergei Roldugin (sanctioned PEP) |
| `DEEP MIND TECHNOLOGIES LIMITED` (07386347) | UK Companies House | Real UK entity, PSC: Google Global Holdings LLC → Alphabet Inc. |
| Brockville Corp Ltd / Cyprus Holdings / Malta Trust | Typology benchmark | Circular layering loop — 3-hop cycle detection test |

---

## Cryptographic Audit Trail

Every investigation produces a tamper-evident SHA-256 hash chain:

```
entry_hash = SHA256(prev_hash : timestamp : agent : action : sorted_json(details))
```

- Genesis root: `GENESIS_ROOT_0000000000000000`
- Each entry's hash depends on the previous entry — tampering any record breaks the chain
- `StorageManager.verify_audit_trail_integrity(audit_log_id)` → returns `(bool, message)`
- Verification exposed live in the Streamlit dashboard UI

---

## Running the Project

### Prerequisites
```bash
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env — add GOOGLE_API_KEY (required), other keys optional
```

### Start the API
```bash
uvicorn src.api.app:app --host 0.0.0.0 --port 8000 --reload
# Health: GET http://localhost:8000/v1/health
# Docs:   GET http://localhost:8000/docs
```

### Start the Dashboard
```bash
streamlit run src/dashboard.py
# Opens http://localhost:8501
```

### Run Tests
```bash
pytest tests/ -v
# 47/47 tests pass (~107s — 2 tests make live Gemini API calls)
```

### Docker
```bash
docker-compose up --build
# API: http://localhost:8000
```

### Example API Call
```bash
curl -X POST http://localhost:8000/v1/verify-entity \
  -H "Content-Type: application/json" \
  -d '{"entity_name": "Sonnette Overseas Inc.", "jurisdiction": "VG", "depth": 3}'
```

---

## API Response Structure

```json
{
  "seed_entity": "Sonnette Overseas Inc.",
  "ownership_graph": {
    "nodes": [...],
    "edges": [
      {
        "from": "Sonnette Overseas Inc.",
        "to": "Sergei Roldugin",
        "relationship": "ultimate_beneficial_owner",
        "ownership_percentage": 100.0,
        "confidence": 0.97,
        "citation": {
          "source": "ICIJ Panama Papers",
          "url": "https://offshoreleaks.icij.org/nodes/10196238",
          "retrieved_at": "2026-11-20T00:00:00Z"
        }
      }
    ]
  },
  "risk_score": 1.0,
  "risk_flags": ["sanctions_match", "secrecy_jurisdiction", "nominee_factory"],
  "evidence_grade": "SUPPORTED",
  "audit_log_id": "...",
  "summary": "..."
}
```

---

## Infrastructure

| Layer | Technology |
|---|---|
| Agent framework | Google ADK ≥ 2.3.0 |
| AI models | Gemini 2.5 Flash, Gemini Embedding 2 |
| API gateway | FastAPI + uvicorn (Cloud Run) |
| Storage | SQLite (WAL) + SHA-256 audit chain |
| Dashboard | Streamlit |
| Graph engine | NetworkX MultiDiGraph |
| Deployment | Docker + Cloud Run (`us-central1`) |
| GCP project | `gglbuildathon1` (project `378700715529`) |

---

## Test Suite

```
tests/
  test_orchestrator.py              — End-to-end pipeline integration
  test_crawler.py                   — Registry crawler, live connectors, GLEIF
  test_resolution.py                — Entity resolution, semantic embedding
  test_risk_scorer.py               — Risk flag detection, sanctions integration
  test_report_generator.py          — Gemini report + rule-based fallback
  test_graph_memory.py              — NetworkX graph operations, cycle detection
  test_guardrails.py                — Prompt injection, homoglyph normalization
  test_storage.py                   — SQLite WAL, audit log persistence
  test_audit_cryptography_and_real_data.py  — SHA-256 chain, tamper detection,
                                              Panama Papers traversal, DeepMind PSC
```

**47/47 passing** — `pytest tests/ -v`

---

## References

- FATF (2024). *Guidance on Beneficial Ownership of Legal Persons* — fatf-gafi.org
- FinCEN. *Beneficial Ownership Information Reporting* — fincen.gov/boi
- ICIJ Offshore Leaks Database — offshore.icij.org
- UK Companies House API — developer.company-information.service.gov.uk
- GLEIF LEI Search — gleif.org
- OpenCorporates API — opencorporates.com
- OpenSanctions — opensanctions.org
- Google ADK Documentation — google.github.io/adk-docs
- Google GenAI SDK — ai.google.dev
