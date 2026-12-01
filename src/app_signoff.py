"""Streamlit app: run the pipeline, review the draft bulletin, sign off.

    streamlit run src/app_signoff.py

The reviewer sees the draft, the signals, the data-quality report and the guard
result, then approves (writes bulletin_final.md) or rejects with a comment
(the comment is sent back to the drafter for a new draft).

Written with Claude from CONTRACTS.md; reviewed by K. Renne-Glover.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from run_pipeline import run  # noqa: E402
from src.llm import llm_available, model_name  # noqa: E402
from src.signoff import record_signoff  # noqa: E402

st.set_page_config(page_title="IDSR Bulletin Agent", layout="wide")
st.title("IDSR Bulletin Agent: weekly bulletin sign-off")
st.warning("SYNTHETIC DATA: all case counts, deaths and reporting dates are made up for testing.")

with st.expander("How this works"):
    st.markdown(
        "1. Choose the epi week and click **Run pipeline**. The pipeline validates the data, "
        "checks completeness and timeliness, applies the Uganda IDSR 2021 thresholds and drafts "
        "the bulletin.\n"
        "2. Review the **Draft bulletin**, **Signals**, **Data quality** and **Guard** tabs. "
        "The guard checks that every number in the text comes from the data and that alerts are "
        "not called outbreaks.\n"
        "3. **Approve** to write `bulletin_final.md`, or **Reject** with a comment to redraft.\n\n"
        "Nothing is final until a person approves it.")

# ---- Sidebar: choose the week and the drafter ---------------------------------
with st.sidebar:
    st.header("Run")
    year = st.number_input("Epi year", min_value=2000, max_value=2100, value=2026, step=1)
    week = st.number_input("Epi week", min_value=1, max_value=53, value=40, step=1)
    can_use_llm = llm_available()
    use_llm = st.checkbox(f"Draft with {model_name()} (Ollama)", value=False,
                          disabled=not can_use_llm,
                          help=None if can_use_llm else "Ollama is not running on this computer; "
                                                        "the stub drafter is used.")
    if st.button("Run pipeline", type="primary"):
        st.session_state.result = run(int(year), int(week), mode="llm" if use_llm else "stub")
        st.session_state.decision = None

result = st.session_state.get("result")
if not result:
    st.info("Choose an epi week in the sidebar and click **Run pipeline**.")
    st.stop()

out_dir = Path(result["out_dir"])
facts, guard = result["facts"], result["guard"]

# ---- Summary -----------------------------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Signals", len(result["signals"]))
c2.metric("Completeness, all districts", f"{facts['reporting']['all']['completeness_pct']}%")
c3.metric("Timeliness, all districts", f"{facts['reporting']['all']['timeliness_pct']}%")
c4.metric("Guard", "PASSED" if guard["passed"] else "FAILED")
st.caption(f"Drafter: {guard['mode_used']}. Files in {out_dir}")

draft_tab, signals_tab, dq_tab, guard_tab = st.tabs(
    ["Draft bulletin", "Signals", "Data quality", "Guard"])
with draft_tab:
    st.markdown((out_dir / "bulletin_draft.md").read_text())
with signals_tab:
    if result["signals"]:
        st.dataframe(pd.DataFrame(result["signals"]), hide_index=True)
    else:
        st.write("No alert or epidemic thresholds were crossed this week.")
with dq_tab:
    dq = json.loads((out_dir / "dq_report.json").read_text())
    st.dataframe(pd.DataFrame(dq["by_district"]), hide_index=True)
    st.write("Row-level flags (report week and 4-week window):")
    st.dataframe(pd.DataFrame(dq["flags"]), hide_index=True) if dq["flags"] else st.write("None.")
    st.write(f"Rejected input rows in the whole file: {result['rejected_rows']} "
             "(see rejected_rows.csv)")
with guard_tab:
    st.json(guard)

# ---- Sign-off -------------------------------------------------------------------
st.header("Sign-off")
with st.form("signoff"):
    reviewer = st.text_input("Reviewer name and role")
    decision = st.radio("Decision", ["Approve", "Reject"], horizontal=True)
    comment = st.text_area("Comment (required to reject, or to approve a draft that failed the guard)")
    submitted = st.form_submit_button("Submit decision")

if submitted:
    try:
        record = record_signoff(out_dir, reviewer, decision == "Approve", comment)
    except (ValueError, AssertionError) as err:
        st.error(str(err))
    else:
        if record.approved:
            st.success(f"Approved. Final bulletin written to {out_dir / 'bulletin_final.md'}")
        else:
            st.session_state.result = run(int(year), int(week),
                                          mode="llm" if use_llm else "stub",
                                          reviewer_comment=record.comment)
            st.warning("Rejected. The comment was sent to the drafter and a new draft was made. "
                       "Review it above.")
