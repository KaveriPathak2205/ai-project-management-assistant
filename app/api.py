"""REST API. Run with:  uvicorn app.api:app --reload --port 8000"""
import hashlib
from contextlib import contextmanager
from datetime import date
from typing import Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app import config, db
from app.models import Activity
from app.rules.kpi import compute_kpis
from app.rules.risk import assess_all
from app import reports as reports_mod
from app.ai import qa
from app.service import index_latest_schedule, process_file

app = FastAPI(title="Project Management Assistant API", version="0.1")


# ---------- helpers ----------
@contextmanager
def get_db():
    conn = db.connect(config.DB_PATH)
    try:
        db.init_db(conn)
        yield conn
    finally:
        conn.close()


def get_project(conn, project_id: int):
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Project not found")
    return row


def resolve_status_date(project_row, status_date: Optional[date]) -> date:
    """Query value first, then the project's reporting date, then today."""
    if status_date:
        return status_date
    if project_row["reporting_date"]:
        return date.fromisoformat(project_row["reporting_date"])
    return date.today()


# AI helpers are created per request, and tests replace them with fakes.
def get_embedder():
    from app.ai.index import OllamaEmbedder
    return OllamaEmbedder()


def get_answer_llm():
    return qa.build_answer_llm()


def get_report_llm():
    return reports_mod.build_report_llm()


# ---------- response shapes ----------
class ProjectIn(BaseModel):
    name: str = Field(min_length=1)
    reporting_date: Optional[date] = None


class ProjectOut(BaseModel):
    id: int
    name: str
    reporting_date: Optional[date] = None


class UploadResult(BaseModel):
    status: str       # "saved" or "duplicate"
    message: str


class RiskItem(BaseModel):
    level: str
    reasons: list[str]
    activity: Activity


# ---------- endpoints ----------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/projects", response_model=ProjectOut)
def create_project(body: ProjectIn):
    """Creates the project, or returns it if the name already exists."""
    with get_db() as conn:
        pid = db.get_or_create_project(conn, body.name.strip(), body.reporting_date)
        row = get_project(conn, pid)
        return ProjectOut(id=row["id"], name=row["name"], reporting_date=row["reporting_date"])


@app.get("/projects", response_model=list[ProjectOut])
def list_projects():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM projects ORDER BY id").fetchall()
        return [ProjectOut(id=r["id"], name=r["name"], reporting_date=r["reporting_date"]) for r in rows]


@app.post("/projects/{project_id}/documents", response_model=UploadResult)
def upload_document(project_id: int, file: UploadFile = File(...)):
    # Keep only the bare file name, so "..\\..\\x.xlsx" cannot escape the folder.
    name = (file.filename or "").replace("\\", "/").split("/")[-1]
    if not name.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are accepted")

    max_bytes = config.MAX_UPLOAD_MB * 1024 * 1024
    content = file.file.read(max_bytes + 1)
    if not content:
        raise HTTPException(status_code=400, detail="The file is empty")
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File is larger than {config.MAX_UPLOAD_MB} MB")

    with get_db() as conn:
        get_project(conn, project_id)

        # Store each file in a folder named after its fingerprint, so equal
        # file names with different content never overwrite each other.
        folder = config.UPLOAD_DIR / hashlib.sha256(content).hexdigest()[:12]
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / name
        path.write_bytes(content)

        kind, text = process_file(path, conn, project_id)

    if kind == "error":
        raise HTTPException(status_code=400, detail=text)
    return UploadResult(status="duplicate" if kind == "info" else "saved", message=text)


@app.get("/projects/{project_id}/milestones", response_model=list[Activity])
def milestones(project_id: int):
    with get_db() as conn:
        get_project(conn, project_id)
        return [a for a in db.load_latest_activities(conn, project_id) if a.is_milestone]


@app.get("/projects/{project_id}/risks", response_model=list[RiskItem])
def risks(project_id: int, status_date: Optional[date] = None, level: Optional[str] = None):
    with get_db() as conn:
        project = get_project(conn, project_id)
        today = resolve_status_date(project, status_date)
        activities = db.load_latest_activities(conn, project_id)
    results = assess_all(activities, today)
    return [
        RiskItem(level=r.level, reasons=r.reasons, activity=a)
        for a, r in results
        if level is None or r.level.lower() == level.lower()
    ]


@app.get("/projects/{project_id}/kpis")
def kpis(project_id: int, status_date: Optional[date] = None):
    with get_db() as conn:
        project = get_project(conn, project_id)
        today = resolve_status_date(project, status_date)
        activities = db.load_latest_activities(conn, project_id)
    return {"status_date": today.isoformat(), **compute_kpis(activities, today)}


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


# ---------- deadlines, questions, reports ----------
class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    status_date: Optional[date] = None


class ReportIn(BaseModel):
    kind: str = Field(default="on_demand", pattern="^(on_demand|weekly)$")
    use_ai: bool = False
    status_date: Optional[date] = None


@app.get("/projects/{project_id}/deadlines")
def deadlines(project_id: int, days: int = 7, status_date: Optional[date] = None):
    if not 1 <= days <= 90:
        raise HTTPException(status_code=422, detail="days must be between 1 and 90")
    with get_db() as conn:
        project = get_project(conn, project_id)
        today = resolve_status_date(project, status_date)
        items = reports_mod.upcoming_deadlines(db.load_latest_activities(conn, project_id), today, days)
    return {"status_date": today.isoformat(), "days": days, "count": len(items), "items": items}


@app.post("/projects/{project_id}/reindex")
def reindex(project_id: int, embedder=Depends(get_embedder)):
    with get_db() as conn:
        get_project(conn, project_id)
        return {"message": index_latest_schedule(conn, project_id, embedder)}


@app.post("/projects/{project_id}/ask", response_model=qa.Answer)
def ask(project_id: int, body: AskIn, embedder=Depends(get_embedder), llm=Depends(get_answer_llm)):
    with get_db() as conn:
        project = get_project(conn, project_id)
        today = resolve_status_date(project, body.status_date)
        return qa.answer_question(conn, project_id, body.question.strip(), today, embedder, llm)


@app.post("/projects/{project_id}/reports")
def create_report(project_id: int, body: ReportIn, llm=Depends(get_report_llm)):
    """Creates a DRAFT report. use_ai adds a checked summary paragraph (needs Ollama)."""
    with get_db() as conn:
        project = get_project(conn, project_id)
        today = resolve_status_date(project, body.status_date)
        try:
            rid, md, warnings = reports_mod.create_report(conn, project_id, project["name"], today, body.kind, llm if body.use_ai else None)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    return {"id": rid, "status": "draft", "markdown": md, "warnings": warnings}


@app.get("/projects/{project_id}/reports")
def list_project_reports(project_id: int):
    with get_db() as conn:
        get_project(conn, project_id)
        return [{k: v for k, v in r.items() if k != "markdown"} for r in db.list_reports(conn, project_id)]


@app.get("/reports/{report_id}")
def read_report(report_id: int):
    with get_db() as conn:
        r = db.get_report(conn, report_id)
    if r is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return r


@app.post("/reports/{report_id}/approve")
def approve(report_id: int):
    with get_db() as conn:
        if db.get_report(conn, report_id) is None:
            raise HTTPException(status_code=404, detail="Report not found")
        if not db.approve_report(conn, report_id):
            raise HTTPException(status_code=409, detail="Report is already approved")
    return {"id": report_id, "status": "approved"}
