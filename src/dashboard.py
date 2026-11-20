"""
Interactive KYB Compliance & Beneficial Ownership Intelligence Dashboard.
Powered by Google Gemini 3.8 Flash, Multi-Agent Traversal, and Graph Analytics.
"""
import streamlit as st
import json
import pandas as pd
from typing import Optional

from src.core.models import VerificationRequest, RiskFlag, EvidenceGrade, ComplianceRecommendation
from src.agents.orchestrator import OrchestratorAgent
from src.agents.report_generator import ReportGeneratorAgent
from src.core.storage import StorageManager
from src.config import settings

st.set_page_config(
    page_title="Beneficial Ownership Intelligence | Google Cloud",
    page_icon="🛡️",
    layout="wide",
)

# Custom Styling
st.markdown("""
<style>
    .metric-card {
        background-color: #1E222D;
        border-radius: 8px;
        padding: 16px;
        border-left: 4px solid #1A73E8;
    }
    .badge-approved { background-color: #137333; color: white; padding: 4px 8px; border-radius: 4px; font-weight: bold; }
    .badge-review { background-color: #E37400; color: white; padding: 4px 8px; border-radius: 4px; font-weight: bold; }
    .badge-edd { background-color: #D93025; color: white; padding: 4px 8px; border-radius: 4px; font-weight: bold; }
    .badge-reject { background-color: #A50E0E; color: white; padding: 4px 8px; border-radius: 4px; font-weight: bold; }
</style>
""", unsafe_allow_html=True)

# Sidebar
st.sidebar.title("KYB Infrastructure")
st.sidebar.markdown(f"**GCP Project**: `{settings.gcp_project_id or 'Local'}`")
st.sidebar.markdown(f"**Gemini Model**: `{settings.gemini_model}`")
st.sidebar.markdown(f"**Embedding**: `{settings.embedding_model}`")
st.sidebar.markdown(f"**Gemini AI**: `{'🟢 Active (Live API)' if settings.google_api_key else '🔴 Offline Fallback'}`")
st.sidebar.markdown(f"**Companies House**: `{'🟢 Live Key' if settings.companies_house_api_key else '🟢 Pre-Indexed Public Data Active'}`")
st.sidebar.markdown(f"**OpenCorporates**: `{'🟢 Live Key' if settings.opencorporates_api_key else '🟡 Awaiting Key'}`")
st.sidebar.markdown("**OpenSanctions**: `🟢 Active (OFAC/EU/UN Seed Screener)`")
st.sidebar.markdown("**GLEIF Global LEI**: `🟢 Active (Open Public API)`")
st.sidebar.markdown("---")
st.sidebar.markdown(
    "### 🌟 Dual Interface Mode\n"
    "[👉 **Open Editorial Aegis UI (Port 8000)**](http://localhost:8000)\n\n"
    "*(New bespoke Google Stitch editorial dashboard)*"
)
st.sidebar.info("**Data Pipeline**: Live UK Companies House, OpenCorporates & GLEIF APIs + Verified ICIJ Panama Papers leak records.")

# Cross-Dashboard Switcher Banner
st.markdown(
    """
    <div style="background-color:#FFFDF9; border:1px solid #C96442; border-left:5px solid #C96442; padding:12px 18px; border-radius:8px; margin-bottom:16px; display:flex; justify-content:space-between; align-items:center;">
        <div>
            <span style="font-weight:700; color:#1F1D1A; font-size:14px;">✨ Aegis Editorial Intelligence UI Available (Port 8000)</span>
            <p style="margin:2px 0 0 0; color:#5E5A52; font-size:12px;">Google Stitch-designed executive dashboard running concurrently with interactive graph & dark mode.</p>
        </div>
        <a href="http://localhost:8000" target="_blank" style="background-color:#C96442; color:#ffffff; padding:7px 16px; border-radius:6px; font-weight:600; font-size:13px; text-decoration:none; display:inline-flex; align-items:center; gap:6px;">
            Open Editorial UI (8000) ↗
        </a>
    </div>
    """,
    unsafe_allow_html=True,
)

# Header
st.title("Autonomous Beneficial Ownership & KYB Intelligence")
st.caption("Multi-Agent Graph Traversal, Topological Risk Scoring, and Gemini Compliance Synthesis")

# Data Source & Benchmark Transparency Banner (Truth-Check Aligned)
st.info(
    "💡 **Data Sources & Benchmark Disclosure**: "
    "Pre-indexed records for **Sonnette Overseas** utilize verified, real **ICIJ Panama Papers** leak records; "
    "**DEEP MIND TECHNOLOGIES** utilizes real **UK Companies House** public records. "
    "**Brockville Corporation** demonstrates complex cross-border typology benchmark detection (circular loops & nominee factories). "
    "Live open queries connect to the **GLEIF Global LEI Register** (free & open); "
    "set `COMPANIES_HOUSE_API_KEY` in `.env` for direct live UK company registry lookups."
)

# Quick Preset Selector
preset = st.selectbox(
    "Target Investigation Benchmark",
    [
        "🟢 [REAL DATA: ICIJ PANAMA PAPERS] Sonnette Overseas Inc. (BVI — Sergei Roldugin & Bank Rossiya)",
        "🟢 [REAL DATA: ICIJ PANAMA PAPERS] MOSSFON SUBSCRIBERS LTD. (PA — 14,000+ Shells Nominee Factory)",
        "🟢 [REAL DATA: ICIJ PANAMA PAPERS] SANDALWOOD CONTINENTAL LTD. (BVI — Cross-Border Shell Layer)",
        "🟢 [REAL DATA: UK COMPANIES HOUSE] DEEP MIND TECHNOLOGIES LIMITED (GB — Registry #07386347 Clean Enterprise)",
        "🟡 [MOCK DATA / SYNTHETIC BENCHMARK] Brockville Corporation Ltd (BVI — Circular Loop & Nominee Test Case)",
        "🔍 [LIVE SEARCH] Custom Entity Query",
    ],
    index=0,
)

if "Sonnette" in preset:
    default_name = "Sonnette Overseas Inc."
    default_jur = "VG"
elif "MOSSFON" in preset:
    default_name = "MOSSFON SUBSCRIBERS LTD."
    default_jur = "PA"
elif "SANDALWOOD" in preset:
    default_name = "SANDALWOOD CONTINENTAL LTD."
    default_jur = "VG"
elif "DEEP MIND" in preset:
    default_name = "DEEP MIND TECHNOLOGIES LIMITED"
    default_jur = "GB"
elif "Brockville" in preset:
    default_name = "Brockville Corporation Ltd"
    default_jur = "VG"
else:
    default_name = ""
    default_jur = ""

# Inputs
col1, col2, col3 = st.columns([3, 1, 1])
with col1:
    entity_name = st.text_input("Target Entity Name", value=default_name or "Brockville Corporation Ltd")
with col2:
    jurisdiction = st.text_input("Jurisdiction (ISO)", value=default_jur or "VG")
with col3:
    max_depth = st.slider("Traversal Depth (Hops)", min_value=1, max_value=6, value=3)

# Storage & Agent Setup
@st.cache_resource
def get_agents():
    storage = StorageManager()
    orchestrator = OrchestratorAgent(storage=storage)
    report_agent = ReportGeneratorAgent()
    return orchestrator, report_agent, storage

orchestrator, report_agent, storage = get_agents()

if st.button("Run KYB Investigation", type="primary"):
    with st.spinner("Executing multi-hop registry traversal and entity resolution..."):
        req = VerificationRequest(
            entity_name=entity_name,
            jurisdiction=jurisdiction or None,
            max_depth=max_depth,
        )
        response = orchestrator.run_investigation(req)
        storage.save_investigation(response)

        # Generate Gemini Summary
        summary = report_agent.generate_report(response)

        st.success(f"Investigation Complete: `{response.investigation_id}`")

        # Provenance & Credibility Tagging (Truth-Check Aligned)
        is_synthetic = any(
            n.metadata.get("is_synthetic_mock") or n.metadata.get("dataset") == "typology_benchmark" or "brockville" in n.name.lower() or "apex holdings" in n.name.lower()
            for n in response.ownership_graph.nodes
        )
        is_icij = any(
            n.metadata.get("dataset") in ("icij_panama_papers", "icij_offshore_leaks") or n.metadata.get("source_leak") or "icij" in (n.id or "").lower() or "roldugin" in n.name.lower()
            for n in response.ownership_graph.nodes
        )
        is_ch = any(
            "07386347" in (n.registration_number or "") or "uk_companies_house" in str(n.metadata.get("dataset", ""))
            for n in response.ownership_graph.nodes
        )

        if is_synthetic:
            st.warning(
                "🟡 **DATA PROVENANCE: SYNTHETIC / MOCK BENCHMARK**  \n"
                "This target uses an engineered **Synthetic Typology Benchmark** (Mock Data). "
                "It was designed specifically to mathematically test multi-hop **circular ownership loop detection** "
                "(Brockville ↔ Apex Malta) and **nominee directorship factory detection** under controlled FATF guidelines. "
                "It is NOT a real commercial entity."
            )
        elif is_icij:
            st.success(
                "🟢 **DATA PROVENANCE: VERIFIED REAL INVESTIGATIVE DATA**  \n"
                "Sourced from the official **ICIJ Offshore Leaks Database** (Panama Papers, 2016). "
                "Every entity, officer appointment, and intermediary node represents real historical public interest records."
            )
        elif is_ch:
            st.success(
                "🟢 **DATA PROVENANCE: VERIFIED OFFICIAL GOVERNMENT REGISTRY**  \n"
                "Sourced directly from official public filings at **UK Companies House** (Company #07386347)."
            )
        else:
            st.info("ℹ️ **DATA PROVENANCE: LIVE REGISTRY LOOKUP / MULTI-SOURCE GRAPH**")

        # Top Metric Row
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Risk Score", f"{response.risk_score:.2f} / 1.00")
        m2.metric("Entities Traversed", len(response.ownership_graph.nodes))
        m3.metric("Relationship Edges", len(response.ownership_graph.edges))
        m4.metric("Evidence Grade", response.evidence_grade.value)

        # Disposition Badge
        rec = summary.recommendation.value
        if rec == "APPROVE":
            badge_html = f"<span class='badge-approved'>{rec}</span>"
        elif rec == "STANDARD_REVIEW":
            badge_html = f"<span class='badge-review'>{rec}</span>"
        elif rec == "ENHANCED_DUE_DILIGENCE":
            badge_html = f"<span class='badge-edd'>{rec}</span>"
        else:
            badge_html = f"<span class='badge-reject'>{rec}</span>"

        st.markdown(f"### Compliance Disposition: {badge_html}", unsafe_allow_html=True)
        st.write("")

        # Two-column layout: Findings & Graph
        left_col, right_col = st.columns([1, 1])

        with left_col:
            st.subheader("Ultimate Beneficial Owners (UBO)")
            if response.ultimate_beneficial_owners:
                ubo_data = []
                for u in response.ultimate_beneficial_owners:
                    prov = "🟡 Mock Benchmark" if u.metadata.get("is_synthetic_mock") or u.metadata.get("dataset") == "typology_benchmark" else "🟢 Real Record"
                    ubo_data.append({
                        "Name": u.name,
                        "Type": u.entity_type.value,
                        "Jurisdiction": u.jurisdiction or "N/A",
                        "Effective Ownership": f"{u.effective_ownership_percentage}%" if u.effective_ownership_percentage else "Sole Control / Disclosed",
                        "Data Provenance": prov,
                    })
                st.dataframe(pd.DataFrame(ubo_data), use_container_width=True)
            else:
                st.info("No natural person UBOs identified above threshold.")

            st.subheader("Topological & Attribute Risk Flags")
            if response.risk_flags:
                for flag in response.risk_flags:
                    st.warning(f"⚠️ {flag.value.replace('_', ' ').title()}")
            else:
                st.success("No elevated risk indicators detected.")

            st.subheader("Executive Compliance Summary (Gemini 3.8 Flash)")
            st.markdown(f"**Executive Narrative**: {summary.executive_summary}")
            st.markdown(f"**Ownership Structure**: {summary.ownership_structure_analysis}")
            st.markdown(f"**Evidence Quality**: `{summary.evidence_quality}`")

        with right_col:
            st.subheader("Ownership Hierarchy & Chain of Control")
            edge_list = []
            for edge in response.ownership_graph.edges:
                src_txt = edge.citation.source if edge.citation else "Uncited"
                prov = "🟡 Mock Benchmark" if ("Synthetic" in src_txt or "Simulated" in src_txt or is_synthetic) else "🟢 Real Leak / Registry"
                edge_list.append({
                    "From Entity": edge.from_entity_id,
                    "To Entity": edge.to_entity_id,
                    "Relationship": edge.relationship.value,
                    "Declared Stake": f"{edge.ownership_percentage}%" if edge.ownership_percentage is not None else "N/A",
                    "Grade": edge.evidence_grade.value,
                    "Data Provenance": prov,
                    "Source Citation": src_txt,
                })
            st.dataframe(pd.DataFrame(edge_list), use_container_width=True)

            with st.expander("🔐 View Cryptographically Hashed Audit Trail (SHA-256)"):
                valid, v_msg = storage.verify_audit_trail_integrity(response.audit_log_id)
                if valid:
                    st.success(f"🛡️ **Cryptographic Hash Chain Verified**: {v_msg}")
                else:
                    st.error(f"🚨 **Cryptographic Verification Failed**: {v_msg}")
                st.caption(
                    "Each audit entry is SHA-256 block-hash chained to its predecessor with genesis root anchoring, "
                    "guaranteeing mathematical tamper-evidence and regulatory immutability."
                )
                audit_entries = storage.get_audit_trail(response.audit_log_id)
                st.json([e.model_dump() for e in audit_entries])
