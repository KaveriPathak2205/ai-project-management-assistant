"""SQLite storage: projects, uploaded documents and activities."""
import hashlib
import sqlite3
from datetime import date
from pathlib import Path

from app.models import Activity, SourceRef

DB_PATH = "data/app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    reporting_date TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    filename TEXT NOT NULL,
    file_hash TEXT NOT NULL,
    uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (project_id, file_hash)
);
CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    document_id INTEGER NOT NULL REFERENCES documents(id),
    activity_code TEXT,
    name TEXT NOT NULL,
    owner TEXT,
    is_milestone INTEGER NOT NULL DEFAULT 0,
    planned_finish TEXT,
    forecast_finish TEXT,
    actual_finish TEXT,
    percent_complete REAL,
    blocker TEXT,
    source_file TEXT,
    source_sheet TEXT,
    source_row INTEGER
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL,
    status_date TEXT NOT NULL,
    markdown TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    approved_at TEXT
);
"""


def connect(db_path: str = DB_PATH) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def get_or_create_project(conn, name: str, reporting_date: date | None = None) -> int:
    row = conn.execute("SELECT id FROM projects WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO projects (name, reporting_date) VALUES (?, ?)",
        (name, reporting_date.isoformat() if reporting_date else None),
    )
    conn.commit()
    return cur.lastrowid


def file_sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def add_document(conn, project_id: int, path: str):
    """Returns (document_id, is_new). The same file twice is not added twice."""
    digest = file_sha256(path)
    row = conn.execute(
        "SELECT id FROM documents WHERE project_id = ? AND file_hash = ?",
        (project_id, digest),
    ).fetchone()
    if row:
        return row["id"], False
    cur = conn.execute(
        "INSERT INTO documents (project_id, filename, file_hash) VALUES (?, ?, ?)",
        (project_id, Path(path).name, digest),
    )
    conn.commit()
    return cur.lastrowid, True


def save_activities(conn, project_id: int, document_id: int, activities: list[Activity]) -> int:
    def iso(d):
        return d.isoformat() if d else None

    conn.executemany(
        """INSERT INTO activities
           (project_id, document_id, activity_code, name, owner, is_milestone,
            planned_finish, forecast_finish, actual_finish, percent_complete,
            blocker, source_file, source_sheet, source_row)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (project_id, document_id, a.id, a.name, a.owner, int(a.is_milestone),
             iso(a.planned_finish), iso(a.forecast_finish), iso(a.actual_finish),
             a.percent_complete, a.blocker,
             a.source.file, a.source.sheet, a.source.row)
            for a in activities
        ],
    )
    conn.commit()
    return len(activities)


def load_activities(conn, project_id: int) -> list[Activity]:
    def parse(s):
        return date.fromisoformat(s) if s else None

    rows = conn.execute(
        "SELECT * FROM activities WHERE project_id = ? ORDER BY planned_finish",
        (project_id,),
    ).fetchall()
    return [
        Activity(
            id=r["activity_code"], name=r["name"], owner=r["owner"],
            is_milestone=bool(r["is_milestone"]),
            planned_finish=parse(r["planned_finish"]),
            forecast_finish=parse(r["forecast_finish"]),
            actual_finish=parse(r["actual_finish"]),
            percent_complete=r["percent_complete"], blocker=r["blocker"],
            source=SourceRef(file=r["source_file"], sheet=r["source_sheet"], row=r["source_row"]),
        )
        for r in rows
    ]


def load_latest_activities(conn, project_id: int) -> list[Activity]:
    """Activities from the most recently uploaded document that has any.
    (PDF reports are documents too, but they hold no schedule rows.)"""
    row = conn.execute(
        "SELECT MAX(document_id) AS latest FROM activities WHERE project_id = ?", (project_id,)
    ).fetchone()
    if row["latest"] is None:
        return []
    return load_activities_for_document(conn, row["latest"])


def load_activities_for_document(conn, document_id: int) -> list[Activity]:
    def parse(s):
        return date.fromisoformat(s) if s else None

    rows = conn.execute(
        "SELECT * FROM activities WHERE document_id = ? ORDER BY planned_finish",
        (document_id,),
    ).fetchall()
    return [
        Activity(
            id=r["activity_code"], name=r["name"], owner=r["owner"],
            is_milestone=bool(r["is_milestone"]),
            planned_finish=parse(r["planned_finish"]),
            forecast_finish=parse(r["forecast_finish"]),
            actual_finish=parse(r["actual_finish"]),
            percent_complete=r["percent_complete"], blocker=r["blocker"],
            source=SourceRef(file=r["source_file"], sheet=r["source_sheet"], row=r["source_row"]),
        )
        for r in rows
    ]


def delete_document(conn, document_id: int) -> None:
    """Used to undo a registration when the follow-up work fails."""
    conn.execute("DELETE FROM activities WHERE document_id = ?", (document_id,))
    conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
    conn.commit()


# ---------- reports ----------
def save_report(conn, project_id: int, kind: str, status_date: date, markdown: str) -> int:
    cur = conn.execute(
        "INSERT INTO reports (project_id, kind, status_date, markdown) VALUES (?, ?, ?, ?)",
        (project_id, kind, status_date.isoformat(), markdown))
    conn.commit()
    return cur.lastrowid


def list_reports(conn, project_id: int) -> list[dict]:
    rows = conn.execute("SELECT * FROM reports WHERE project_id = ? ORDER BY id DESC", (project_id,)).fetchall()
    return [dict(r) for r in rows]


def get_report(conn, report_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
    return dict(row) if row else None


def approve_report(conn, report_id: int) -> bool:
    cur = conn.execute(
        "UPDATE reports SET status = 'approved', approved_at = CURRENT_TIMESTAMP "
        "WHERE id = ? AND status = 'draft'", (report_id,))
    conn.commit()
    return cur.rowcount == 1
