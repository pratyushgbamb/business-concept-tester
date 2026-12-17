import os
import streamlit as st
from agents import run_stress_test

st.set_page_config(page_title="AI Business Stress-Tester", layout="wide")

st.title("Multi-Agent Business Feasibility Stress-Tester")
st.caption("Builder vs. Web-Searching Skeptic vs. Judge (with automatic Round 2 Reflection)")

# Read API key from Streamlit Cloud Secrets (or local environment variable)
api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY"))

if not api_key:
    st.error("Missing GEMINI_API_KEY. Add it in Streamlit Cloud Settings - Secrets.")
    st.stop()

idea = st.text_area(
    "Describe your business idea:",
    placeholder="e.g., A small-scale B2B soybean protein manufacturing unit in Maharashtra starting from Soybean DOC.",
    height=100,
)

if st.button("Run Stress Test", type="primary"):
    if not idea.strip():
        st.warning("Please enter a business idea first.")
        st.stop()

    with st.status("Running multi-agent debate...", expanded=True) as status:
        try:
            res = run_stress_test(idea, api_key, status_callback=st.write)
            status.update(label="Stress test complete!", state="complete", expanded=False)
        except Exception as e:
            status.update(label="Error occurred", state="error")
            st.error(f"Agent pipeline failed: {e}")
            st.stop()

    # Determine final verdict to display at the top
    final_judge = res["r2_judge"] if res["triggered_round_2"] else res["r1_judge"]

    col1, col2, col3 = st.columns(3)
    col1.metric("Final Verdict", final_judge.verdict)
    col2.metric("Final Viability Score", f"{final_judge.viability_score} / 10")
    col3.metric("Round 2 Reflection", "Triggered" if res["triggered_round_2"] else "Not Needed")

    st.info(f"**Judge's Rationale:** {final_judge.rationale}")

    # Organize agent outputs into tabs
    tab_names = ["1. Builder (Round 1)", "2. Skeptic (Live Web Search)", "3. Judge & Next Steps"]
    if res["triggered_round_2"]:
        tab_names.insert(2, "2.5 Builder Revision (Round 2)")

    tabs = st.tabs(tab_names)

    # Tab 1: Round 1 Builder
    with tabs[0]:
        b1 = res["r1_builder"]
        st.subheader("Business Summary")
        st.write(b1.business_summary)
        st.write(f"**Estimated Capex:** {b1.estimated_capex}")
        st.write(f"**Unit Economics:** {b1.unit_economics}")
        st.subheader("Go-to-Market")
        for step in b1.go_to_market:
            st.markdown(f"- {step}")
        st.subheader("Key Assumptions")
        for assumption in b1.key_assumptions:
            st.markdown(f"- {assumption}")

    # Tab 2: Skeptic
    with tabs[1]:
        s1 = res["r1_skeptic"]
        st.subheader("Live Market Reality Check")
        st.write(s1.market_reality_check)
        st.subheader("Fatal Flaws")
        for flaw in s1.fatal_flaws:
            st.markdown(f"- {flaw}")
        st.write(f"**Working Capital Traps:** {s1.working_capital_traps}")
        st.warning(f"**Hardest Question:** {s1.hardest_question}")
        if s1.sources_referenced:
            st.subheader("Web Data & Entities Checked")
            for src in s1.sources_referenced:
                st.markdown(f"- {src}")

    # Optional Tab: Round 2 Builder Revision
    if res["triggered_round_2"]:
        with tabs[2]:
            b2 = res["r2_builder"]
            st.success(
                f"Round 1 scored {res['r1_judge'].viability_score}/10. "
                "The Builder pivoted the plan to address the Skeptic's critique:"
            )
            st.write(b2.business_summary)
            st.write(f"**Revised Capex:** {b2.estimated_capex}")
            st.write(f"**Revised Unit Economics:** {b2.unit_economics}")
            st.subheader("Revised Go-to-Market")
            for step in b2.go_to_market:
                st.markdown(f"- {step}")

    # Final Tab: Judge & Experiments
    with tabs[-1]:
        st.subheader("Recommended De-Risking Experiments")
        for exp in final_judge.de_risking_experiments:
            st.markdown(f"- {exp}")
        if res["triggered_round_2"]:
            st.divider()
            st.caption(
                f"Round 1 Score was {res['r1_judge'].viability_score}/10 "
                f"({res['r1_judge'].verdict}) before the Builder's revision."
            )
