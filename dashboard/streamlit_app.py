"""Project tracking dashboard. Run from the project root:
    streamlit run dashboard/streamlit_app.py
"""
import hashlib
import os
import sys
import tempfile
from datetime import date
from pathlib import Path

# Let Python find the 'app' folder, which sits next to 'dashboard'.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd
import streamlit as st

from app import config, db
from app.ai.extract import check_ollama
from app.ai.index import OllamaEmbedder
from app.ai.qa import answer_question, build_answer_llm
from app.reports import build_facts, build_report_llm, create_report, render_markdown
from app.rules.kpi import compute_kpis
from app.rules.risk import assess_all
from app.service import index_latest_schedule, process_file, process_pdf

def demo_mode() -> bool:
    """True on the hosted demo. Any of these switches it on:
    - the environment variable PM_DEMO_MODE=1
    - a Streamlit secret PM_DEMO_MODE (1, true, yes or on)
    - running on Streamlit Community Cloud, which checks apps out under /mount/src/"""
    if config.DEMO_MODE:
        return True
    try:
        if str(st.secrets.get("PM_DEMO_MODE", "")).strip().lower() in ("1", "true", "yes", "on"):
            return True
    except Exception:           # no secrets file (normal on a laptop) or a badly typed one
        pass
    return str(ROOT).replace("\\", "/").startswith("/mount/src/")


DEMO = demo_mode()
# The hosted demo keeps its throwaway database in a temp folder, because the app folder may be read-only.
DB_FILE = config.DB_PATH if (not DEMO or os.getenv("DATABASE_PATH")) else str(Path(tempfile.gettempdir()) / "pm_demo.db")
UPLOAD_DIR = config.UPLOAD_DIR
SAMPLE_XLSX = ROOT / "data" / "sample" / "sample_schedule.xlsx"
SAMPLE_PDF = ROOT / "data" / "sample" / "sample_report.pdf"


def handle_file(path: Path, conn, project_id: int):
    """Saves a schedule (.xlsx) or a report (.pdf) and makes it searchable."""
    if path.suffix.lower() == ".pdf":
        return process_pdf(path, conn, project_id, OllamaEmbedder())
    kind, text = process_file(path, conn, project_id)
    if kind in ("success", "warning", "info"):      # "info" = already uploaded; indexing again is harmless
        text += " " + index_latest_schedule(conn, project_id, OllamaEmbedder())
    return kind, text


def show(value, suffix=""):
    return "n/a" if value is None else f"{value}{suffix}"


st.set_page_config(page_title="Project Tracker", layout="wide")
st.title("AI Project Management Assistant")

conn = db.connect(DB_FILE)
db.init_db(conn)

# ---- Sidebar: project, status date, upload ----
st.sidebar.header("Project")
project_name = st.sidebar.text_input("Project name", "Demo Substation Project", disabled=DEMO)
status_date = st.sidebar.date_input("Status date", date(2026, 11, 30))
project_id = db.get_or_create_project(conn, project_name, status_date)

if DEMO:
    st.info("Hosted demo with fictional sample data. Questions to the documents and AI-written summaries "
            "need a local AI model (Ollama), so they are switched off here. "
            "Run the full version on your own computer: see the GitHub repository.")
    if not db.load_latest_activities(conn, project_id):
        st.session_state["message"] = process_file(SAMPLE_XLSX, conn, project_id)
else:
    uploaded = st.sidebar.file_uploader("Upload an Excel schedule or a PDF report", type=["xlsx", "pdf"])
    if uploaded is not None:
        content = uploaded.getvalue()
        digest = hashlib.sha256(content).hexdigest()
        if st.session_state.get("last_digest") != digest:   # process each file once
            folder = UPLOAD_DIR / digest[:12]
            folder.mkdir(parents=True, exist_ok=True)
            saved_path = folder / Path(uploaded.name).name
            saved_path.write_bytes(content)
            st.session_state["message"] = handle_file(saved_path, conn, project_id)
            st.session_state["last_digest"] = digest

    if st.sidebar.button("Load sample data"):
        st.session_state["message"] = handle_file(SAMPLE_XLSX, conn, project_id)
    if st.sidebar.button("Load sample PDF report"):
        st.session_state["message"] = handle_file(SAMPLE_PDF, conn, project_id)
    if st.sidebar.button("Rebuild search index"):
        st.session_state["message"] = ("info", index_latest_schedule(conn, project_id, OllamaEmbedder()))


kind, text = st.session_state.get("message", (None, None))
if kind:
    getattr(st, kind)(text)

# ---- Main page ----
activities = db.load_latest_activities(conn, project_id)
if not activities:
    st.info("No data yet. Upload an Excel schedule or click 'Load sample data' in the sidebar.")
    st.stop()

st.caption(f"Project: {project_name} | Status date: {status_date.isoformat()}")

k = compute_kpis(activities, status_date)
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Activities", k["total_activities"])
c2.metric("High risk", k["high_risk_activities"])
c3.metric("Overdue", k["overdue_activities"])
c4.metric("Milestones done", show(k["milestone_completion_pct"], "%"))
c5.metric("Data completeness", show(k["data_completeness_pct"], "%"))
st.caption(f"Largest forecast slip: {k['largest_forecast_slip_days']} days. "
           f"On-time completion: {show(k['on_time_completion_pct'], '%')}.")

st.subheader("Risks")
results = assess_all(activities, status_date)
levels = ["High", "Medium", "Unknown", "No rule triggered", "Completed"]
chosen = st.multiselect("Show levels", levels, default=["High", "Medium", "Unknown"])

rows = [
    {
        "Level": r.level,
        "Activity": a.name,
        "Owner": a.owner or "",
        "Planned finish": a.planned_finish.isoformat() if a.planned_finish else "",
        "Progress %": a.percent_complete,
        "Why": "; ".join(r.reasons),
        "Source": f"{a.source.file}, row {a.source.row}",
    }
    for a, r in results if r.level in chosen
]
st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

st.subheader("Upcoming milestones")
upcoming = [
    {"Milestone": a.name, "Planned finish": a.planned_finish.isoformat(),
     "Days left": (a.planned_finish - status_date).days, "Owner": a.owner or ""}
    for a in activities
    if a.is_milestone and not a.actual_finish and a.planned_finish
]
if upcoming:
    st.dataframe(pd.DataFrame(sorted(upcoming, key=lambda x: x["Days left"])),
                 width="stretch", hide_index=True)
else:
    st.write("No open milestones.")

# ---- Ask the documents ----
st.subheader("Ask the documents")
if DEMO:
    st.caption("Not available in the hosted demo: answering needs the local AI model.")
else:
    question = st.text_input("Your question", placeholder="Which activities are at risk of delay?")
    if st.button("Ask") and question.strip():
        problem = check_ollama(config.CHAT_MODEL) or check_ollama(config.EMBED_MODEL)
        if problem:
            st.error(problem)
        else:
            with st.spinner("Thinking... this can take a minute or more on a CPU"):
                result = answer_question(conn, project_id, question.strip(), status_date,
                                         OllamaEmbedder(), build_answer_llm())
            st.session_state["answer"] = result.model_dump()

    ans = st.session_state.get("answer")
    if ans:
        st.markdown(f"**Q:** {ans['question']}")
        if ans["found"]:
            st.write(ans["text"])
        else:
            st.warning(ans["text"])
        if ans["references"]:
            st.caption("References (built by the application from stored sources)")
            st.dataframe(pd.DataFrame([{"ID": r["id"], "Source": r["label"], "Text": r["text"]}
                                       for r in ans["references"]]),
                         width="stretch", hide_index=True)
        for w in ans["warnings"]:
            st.caption(f"Warning: {w}")


# ---- Reports ----
st.subheader("Reports")
if DEMO:
    if st.button("Preview report (not saved)"):
        st.session_state["demo_report"] = render_markdown(project_name, build_facts(activities, status_date), None)
    if st.session_state.get("demo_report"):
        with st.expander("Report preview", expanded=True):
            st.markdown(st.session_state["demo_report"])
            st.download_button("Download .md", st.session_state["demo_report"], file_name="report_preview.md")
else:
    use_ai = st.checkbox("Add an AI-written summary paragraph (slower, needs Ollama)")
    if st.button("Generate draft report"):
        _, _, warns = create_report(conn, project_id, project_name, status_date, "on_demand",
                                    build_report_llm() if use_ai else None)
        st.session_state["report_warnings"] = warns
    for w in st.session_state.pop("report_warnings", []):
        st.warning(w)
    for rep in db.list_reports(conn, project_id)[:5]:
        with st.expander(f"Report #{rep['id']} | status date {rep['status_date']} | {rep['status']}"):
            st.markdown(rep["markdown"])
            left, right = st.columns(2)
            left.download_button("Download .md", rep["markdown"], file_name=f"report_{rep['id']}.md",
                                 key=f"download_{rep['id']}")
            if rep["status"] == "draft" and right.button("Approve", key=f"approve_{rep['id']}"):
                db.approve_report(conn, rep["id"])
                st.rerun()
conn.close()
