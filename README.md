# Beneficial Ownership Intelligence — Automated KYB Infrastructure
### Google Buildathon Submission

> [!NOTE]
> **Engineering Hardening & Bug Fixes Documented:**
> All architectural enhancements, security fixes (CORS, API Auth, Prompt Injection Sanitization), traversal optimizations ($O(1)$ deque, circular cycle handling), and UBO extraction corrections are fully detailed in [CHANGES.md](file:///c:/gOOGLE/CHANGES.md).
> All 11 test suites are passing (`pytest tests/`).

---

## Problem Statement

Verifying who actually controls a business — its ultimate beneficial owner — is a legal requirement for every fintech, bank, and regulated financial institution onboarding a corporate customer. It is also one of the most expensive, slow, and error-prone steps in that process.

Today, a single KYB (Know Your Business) check that involves a layered corporate structure — shell companies, nominee directors, trusts, cross-border holdings — takes a human analyst between 3 and 10 days and costs $40 to $150 per entity. For fintechs processing thousands of business onboardings per month, this is their primary operational bottleneck. Many either delay onboarding, offshore the work at scale, or accept the risk and skip depth checks entirely.

The underlying data exists. Corporate registries, sanctions lists, beneficial ownership databases, and leaked datasets collectively contain most of the information needed to trace ownership chains across jurisdictions. The problem is that this data is fragmented across hundreds of sources in different formats, languages, and access models — and no system can traverse it automatically, accurately, and in a way that produces auditable, citation-grounded output.

Existing vendors — Refinitiv, Dun & Bradstreet, Sayari — serve large enterprise clients with static, pre-processed datasets. They do not perform live multi-hop traversal. They do not resolve entities across languages. They do not produce a traceable evidence chain. Mid-market fintechs and financial institutions cannot afford them, and even those that can find their depth insufficient for complex structures.

The Corporate Transparency Act (2024) in the US, FATF Recommendations 24 and 25, and the EU Anti-Money Laundering Directive have all tightened beneficial ownership disclosure requirements. The compliance burden is growing by law. The tooling has not kept pace.

---

## Proposed Solution

An API-first beneficial ownership intelligence platform that accepts a seed entity — a company name, registration number, or individual — and returns a structured, citation-grounded ownership graph in seconds rather than days.

The system is built on a multi-agent AI pipeline that traverses corporate registries across jurisdictions, resolves entity identities across languages and name variants, detects high-risk structural patterns, and produces output where every asserted relationship links to its primary source document.

**Primary use cases:**

- **Automated KYB for fintech onboarding:** Replace the manual analyst step with an API call. `POST /verify-entity` returns an ownership graph, risk score, and audit-ready citation trail.
- **Vendor and third-party due diligence:** Mid-market companies with FCPA, UK Bribery Act, or EU Supply Chain Due Diligence obligations can run automated checks on their entire vendor list without a compliance team.
- **Continuous monitoring:** Re-run checks automatically when ownership structures change, triggering alerts for compliance review.

**What differentiates this from incumbents:**

- Live, multi-hop traversal rather than static pre-processed data
- Multilingual entity resolution across transliterations and name variants
- Every output is citation-grounded — no assertion without a traceable primary source
- Fully auditable action log per query, suitable for regulatory review
- API-first architecture designed for integration into existing onboarding and compliance workflows

**Business model:** Per-API-call pricing for high-volume KYB use cases; subscription tiers for continuous monitoring. No enterprise procurement required.

---

## Solution Architecture

The platform is built as a multi-agent pipeline using Google's Agent Development Kit (ADK). Each agent has a defined role, a bounded toolset, and operates in read-only mode against external data sources. All outputs pass through a Guardrail Monitor before being written to the investigation graph or returned to the caller.

```
Client Application (API Consumer)
        |
        v
API Gateway  [Cloud Run]
        |
        v
Orchestrator Agent  [Gemini + ADK]
  Task decomposition, traversal loop control, escalation gates
        |
        |---- Registry Crawler Agent
        |       Live queries: OpenCorporates, GLEIF, UK Companies House,
        |       OpenSanctions, FinCEN BOI, EU Business Registers
        |
        |---- Entity Resolution Agent
        |       Multilingual semantic matching with confidence scoring
        |       Vertex AI Matching Engine + text-embedding-004
        |
        |---- Graph Memory Agent
        |       Persistent ownership graph, citation enforcement on every edge
        |       Cloud Spanner Graph
        |
        |---- Risk Scoring Agent
        |       Structural pattern detection: circular chains, nominee factories,
        |       anomalous address clusters, synthetic identity signals
        |       BigQuery ML + graph motif heuristics
        |
        |---- Report Generator Agent
        |       Structured JSON output with inline citations
        |       Gemini 1.5 Pro with JSON schema enforcement
        |
        |---- Guardrail Monitor  [cross-cutting]
                Intercepts all LLM outputs before propagation
                Rejects ungrounded claims, detects prompt injection
```

**API Response Structure:**
```json
{
  "seed_entity": "...",
  "ownership_graph": {
    "nodes": [...],
    "edges": [
      {
        "from": "Entity A",
        "to": "Entity B",
        "relationship": "director",
        "confidence": 0.94,
        "citation": {
          "source": "UK Companies House",
          "url": "...",
          "retrieved_at": "2026-11-15T19:00:00Z",
          "field": "director_name"
        }
      }
    ]
  },
  "risk_score": 0.78,
  "risk_flags": ["nominee_factory", "circular_ownership"],
  "evidence_grade": "SUPPORTED",
  "audit_log_id": "..."
}
```

**Data Sources:**

| Source | Coverage |
|---|---|
| OpenCorporates | 220M+ entities across 200+ jurisdictions |
| GLEIF LEI Registry | Global Legal Entity Identifiers |
| ICIJ Offshore Leaks Database | Panama Papers, Pandora Papers, Luanda Leaks |
| OpenSanctions | OFAC, UN, EU and national sanctions lists |
| UK Companies House | 5M+ UK entities with PSC beneficial owner records |
| FinCEN BOI Database | US beneficial ownership reports under CTA (2024) |

**Infrastructure:**

| Layer | Technology |
|---|---|
| Agent framework | Google ADK |
| Graph storage | Cloud Spanner Graph |
| Analytics and ML | BigQuery ML |
| Audit log | Cloud Spanner (append-only) |
| Deployment | Cloud Run |
| Monitoring | Cloud Logging + Vertex AI Model Monitoring |
| Client dashboard | Firebase |

---

## Google AI Tools

**Google AI Studio**
Used during prototyping and prompt engineering for the Orchestrator, Entity Resolution, and Report Generator agents. AI Studio's grounded generation capabilities are used to enforce citation requirements before integrating agents into the full ADK pipeline.

**Google Antigravity**
Used as the primary development environment throughout the buildathon. Antigravity's multi-agent tooling, integrated command execution, and agent orchestration support the end-to-end development, iteration, and testing of the full pipeline within a single environment.

**Google Agent Skills**
Registry crawling, entity resolution, risk scoring, and guardrail monitoring are each encapsulated as composable Agent Skills within the ADK framework. This modular structure allows individual capabilities to be tested, evaluated, versioned, and improved independently before integration.

---

## Google AI Models

| Model | Role |
|---|---|
| Gemini 2.0 Flash | Orchestrator reasoning, multi-step traversal planning, registry query interpretation |
| Gemini 1.5 Pro | Ownership chain synthesis, long-context reasoning across multi-hop paths, structured JSON output |
| text-embedding-004 | Multilingual entity name embeddings for semantic matching across transliterations and name variants |
| Vertex AI Matching Engine | Approximate nearest-neighbour search over the entity embedding space for high-speed entity resolution |
| BigQuery ML | Structural risk scoring over the ownership graph using learned and heuristic pattern models |

---

## Pitch Deck

> To be uploaded separately following the programme's prescribed format.

The pitch deck will cover: the KYB market problem and regulatory tailwind, product architecture and API design, differentiation from incumbent data vendors, go-to-market strategy (fintech onboarding as the initial wedge), unit economics and pricing model, live demo, and buildathon MVP scope versus post-buildathon roadmap.

---

## References

- FATF (2024). *Guidance on Beneficial Ownership of Legal Persons* — fatf-gafi.org
- FinCEN. *Beneficial Ownership Information Reporting* — fincen.gov/boi
- ICIJ Offshore Leaks Database — offshore.icij.org
- OpenCorporates API — opencorporates.com
- GLEIF LEI Search — gleif.org
- Google ADK Documentation — google.github.io/adk-docs
