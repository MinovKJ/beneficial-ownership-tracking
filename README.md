# Beneficial Ownership Tracking via Agentic AI
### Google Buildathon Submission

---

## Problem Statement

Financial crime costs the global economy an estimated $3.1 trillion annually (UNODC). A primary enabler is the deliberate opacity of corporate ownership. A beneficial owner can conceal their identity behind multiple layers of shell companies, nominee directors, offshore trusts, and jurisdictions with structurally weak or inaccessible registries.

Investigators at agencies such as FinCEN, the FATF, and national Financial Intelligence Units (FIUs) must trace these ownership chains manually — across inconsistent registries, in multiple languages — a process that routinely takes months per case. The Corporate Transparency Act (CTA), effective January 2024, and FATF Recommendations 24 and 25 have tightened global disclosure standards, yet the underlying data remains deeply fragmented. No unified investigative query system exists that can traverse it reliably or produce findings that meet evidentiary standards.

Three compounding problems make this especially difficult:

- **Registry fragmentation:** Corporate registries differ in schema, language, access rules, update frequency, and depth of disclosure. Many offshore jurisdictions publish nothing, or publish records only in local languages with no machine-readable format.
- **Fuzzy entity resolution:** The same individual may appear under different transliterations, name orderings, or abbreviations across jurisdictions. Correctly merging these records — without incorrectly conflating distinct individuals — is a core unsolved problem in this domain.
- **Evidentiary integrity:** Investigative findings that lead to asset freezes, Suspicious Activity Reports, or prosecutorial referrals must meet strict attribution standards. Every asserted link must be traceable to a primary source. Current LLM-based systems cannot reliably enforce this constraint.

---

## Proposed Solution

A multi-agent AI investigation pipeline that accepts a seed entity — a company name, registration number, or individual — and autonomously traverses corporate registries across jurisdictions to construct a verifiable ownership chain.

The system maintains a persistent investigation graph in which every node is a canonicalised entity and every edge carries a mandatory citation to its primary source document. No relationship is asserted without a traceable reference. Findings are classified as either `EVIDENCE` (fully cited) or `HYPOTHESIS` (inferred but unverified), and only evidence-grade findings appear in the final investigation report.

Key capabilities:

- **Multi-hop registry traversal:** The agent queries a registry, identifies linked entities, follows them across jurisdictions, and repeats — without manual intervention.
- **Multilingual entity resolution:** Semantic embeddings reconcile name variants across languages and transliterations, with confidence scoring on every merge decision.
- **Structural risk detection:** Graph analytics identify high-risk ownership patterns such as circular structures, nominee factory topologies, and anomalous shared-address clusters.
- **Prompt injection defence:** All ingested text from external registries and filings is sanitised before reaching any LLM context window, mitigating the documented risk of adversarial instruction injection via malicious corporate filings.
- **Immutable audit log:** Every agent action — query issued, entity resolved, edge added, claim rejected — is written to an append-only log, providing the accountability record required by any investigative or regulatory oversight framework.

---

## Solution Architecture

The system is built as a multi-agent pipeline using Google's Agent Development Kit (ADK). Each agent has a defined role, a bounded toolset, and operates within strict read-only constraints. Human escalation gates control any action that moves beyond information gathering.

```
Investigator Interface (Web UI / API)
        |
        v
Orchestrator Agent  [Gemini + ADK]
  Task decomposition, loop control, escalation gates
        |
        |---- Registry Crawler Agent
        |       Structured API queries: OpenCorporates, GLEIF,
        |       UK Companies House, OpenSanctions, FinCEN BOI
        |
        |---- Entity Resolution Agent
        |       Multilingual semantic matching
        |       Vertex AI Matching Engine + text-embedding-004
        |
        |---- Graph Memory Agent
        |       Persistent ownership graph with citation enforcement
        |       Cloud Spanner Graph
        |
        |---- Risk Scoring Agent
        |       Structural pattern detection
        |       BigQuery ML + graph motif heuristics
        |
        |---- Report Generator Agent
        |       Citation-grounded evidence synthesis
        |       Gemini structured output with JSON schema enforcement
        |
        |---- Guardrail Monitor  [cross-cutting]
                Intercepts all LLM outputs before propagation
                Claim-level citation verification + injection detection
```

**Outputs:**
- Structured investigation report (JSON + PDF) with inline citations
- Visual ownership graph (Looker Studio / D3.js)
- Full immutable audit log per investigation session

**Data Sources:**

| Source | Coverage |
|---|---|
| OpenCorporates | 220M+ entities across 200+ jurisdictions |
| GLEIF LEI Registry | Global Legal Entity Identifiers |
| ICIJ Offshore Leaks Database | Panama Papers, Pandora Papers, Luanda Leaks |
| OpenSanctions | OFAC, UN, EU and national sanctions lists |
| UK Companies House | 5M+ UK entities with PSC beneficial owner records |
| FinCEN BOI Database | US beneficial ownership reports under CTA (2024) |

---

## Google AI Tools

**Google AI Studio**
Used during prototyping and prompt development for the Orchestrator, Entity Resolution, and Report Generator agents. AI Studio's grounding capabilities with Google Search are used to test citation enforcement before integrating into the full ADK pipeline.

**Google Antigravity**
Used as the primary agentic development environment throughout the buildathon. Antigravity's multi-agent tooling, file and command execution capabilities, and built-in agent orchestration support the iterative development and testing of the full agent pipeline within a single environment.

**Google Agent Skills**
Agent Skills are used to encapsulate the specialised capabilities of each agent in the pipeline — registry crawling, entity resolution, risk scoring — as reusable, composable skill units within the ADK framework. This modular design allows individual agents to be tested, evaluated, and improved independently before integration.

---

## Google AI Models

| Model | Usage |
|---|---|
| **Gemini 2.0 Flash** | Orchestrator reasoning, multi-step task decomposition, real-time registry query interpretation |
| **Gemini 1.5 Pro** | Report generation, long-context synthesis of multi-hop ownership chains, structured output with JSON schema enforcement |
| **text-embedding-004** | Multilingual entity name embeddings for semantic matching across transliterations and language variants |
| **Vertex AI Matching Engine** | Approximate nearest-neighbour search over the entity embedding space for fast, scalable entity resolution |
| **BigQuery ML** | Structural risk scoring models over the investigation graph, trained on known high-risk ownership pattern data |

---

## Pitch Deck

> To be uploaded separately following the programme's prescribed format.

The pitch deck will cover: problem framing and regulatory context, system architecture diagram, live demo walkthrough (seed entity to ownership graph), evaluation methodology, safety and auditability design, and buildathon MVP scope versus post-buildathon roadmap.

---

## References

- FATF (2024). *Guidance on Beneficial Ownership of Legal Persons* — fatf-gafi.org
- FinCEN. *Beneficial Ownership Information Reporting* — fincen.gov/boi
- ICIJ Offshore Leaks Database — offshore.icij.org
- OpenCorporates API — opencorporates.com
- GLEIF LEI Search — gleif.org
- Google ADK Documentation — google.github.io/adk-docs
