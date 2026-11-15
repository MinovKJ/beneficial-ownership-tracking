# Tracking Beneficial Ownership Through Shell Company Networks

## Problem Overview
Financial crime investigation agencies (such as FinCEN, the FATF, and national financial intelligence units) struggle to identify who actually controls an entity when ownership runs through layers of shell companies, nominee directors, trusts, and jurisdictions with weak registries. 

Currently, investigators trace these ownership chains mostly by hand across inconsistent corporate registries and leaked datasets—a process that often takes months per case.

---

## Why AI Agents Fit
- **Multi-step, exploratory investigation:** Querying a registry, identifying a linked entity, following it into another jurisdiction, cross-checking addresses, directors, and filing dates, and repeating the cycle.
- **Fuzzy entity resolution:** Reconciling identities across inconsistent representations (e.g., the same person's name transliterated or spelled differently across jurisdictions and languages).
- **Hypothesis tracking:** Dynamically building and maintaining a persistent, verifiable investigation graph.

---

## Key Challenges & Open Blockers
- **Fragmented registries:** Disparate data formats, differing access controls/rules, and multi-lingual records.
- **Evidentiary standards & hallucination risks:** Legal and investigative standards require every link and inference to be verifiable and citation-grounded; uncontrolled LLM agents hallucinate relationships.
- **Security & prompt injection:** Ingesting untrusted corporate filings or unstructured data creates adversarial attack surfaces (e.g., prompt injection embedded within corporate records).
- **Auditability & governance:** Absence of a standardized audit and accountability framework for autonomous investigative agent actions.

---

## Core Research Focus
The fundamental research problem is designing and evaluating AI agents that produce **verifiable, citation-grounded evidence chains** with **strict action boundaries and guardrails**, operating at the intersection of agent control, information extraction, and security.
