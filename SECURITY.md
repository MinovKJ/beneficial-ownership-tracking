# Security Policy

## Overview
This repository contains the architecture and prototype implementation for an automated Beneficial Ownership Intelligence and KYB platform. Given that this system processes corporate registry filings, unstructured corporate documentation, and multi-agent workflows, security and data integrity are fundamental priorities.

---

## Supported Versions

Only the current active development branch is supported with security updates and vulnerability triage.

| Version | Status |
| :--- | :--- |
| `main` (v0.1.x prototype) | Supported |
| Legacy / Experimental branches | Not supported |

---

## Areas of Particular Security Interest

When evaluating or testing this system, reports related to the following vectors are prioritized:

1. **Adversarial Input & Prompt Injection:** Injection payloads embedded in scraped corporate filings or registry notes designed to hijack agent reasoning or bypass data extraction guardrails.
2. **Citation & Evidence Tampering:** Techniques that circumvent the Guardrail Monitor or forge citation metadata in generated reports.
3. **Data Isolation & Registry API Security:** Unauthorized exposure of API credentials, cached corporate records, or audit log tampering.

---

## Reporting a Vulnerability

Please do not open public GitHub issues for security vulnerabilities or exploit demonstrations.

### Submission Process
- **Preferred Method:** Use GitHub's built-in [Private Vulnerability Reporting](https://github.com/MinovKJ/beneficial-ownership-tracking/security/advisories/new) feature on this repository.
- **Alternative:** Email security disclosures directly to the project maintainer with the subject line `[SECURITY DISCLOSURE] - beneficial-ownership-tracking`.

### What to Include
To ensure rapid triage, please provide:
- A clear description of the vulnerability and its potential impact.
- Step-by-step reproduction instructions or a minimal proof of concept (PoC).
- Any proposed remediation or mitigation steps, if available.

### Response Timelines
- **Initial Acknowledgment:** Within 48 hours of receipt.
- **Triage & Assessment:** Within 5 business days.
- **Resolution & Coordinated Disclosure:** Timelines will be communicated based on severity. We request that reporters adhere to coordinated vulnerability disclosure principles until a fix has been deployed.
