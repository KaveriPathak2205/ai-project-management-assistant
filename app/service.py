"""Shared business logic, used by both the dashboard and the API."""
from pathlib import Path

from app import db
from app.ingest.excel import load_schedule
from app.ingest.validate import to_activities


def process_file(path: Path, conn, project_id: int):
    """Read, validate and save a schedule. Returns (message type, text)."""
    try:
        df = load_schedule(str(path))
    except Exception as e:
        return "error", f"Could not read the file: {e}"

    activities, problems = to_activities(df, file=path.name, sheet=df.attrs.get("sheet", "Schedule"))
    if not activities:
        return "error", "No valid activities found. Check the column names and values."

    doc_id, is_new = db.add_document(conn, project_id, str(path))
    if not is_new:
        return "info", "This exact file was already uploaded, so nothing was added."

    db.save_activities(conn, project_id, doc_id, activities)
    text = f"Saved {len(activities)} activities from {path.name}."
    notes = df.attrs.get("notes", [])
    if problems:
        details = "; ".join(f"row {p['row']}: {p['problem']}" for p in problems)
        text += f" {len(problems)} rows were rejected ({details})."
    if notes:
        text += " Please check: " + " ".join(notes)
    return ("warning" if problems or notes else "success"), text


def process_pdf(path: Path, conn, project_id: int, embedder):
    """Registers a PDF report and makes its text searchable. Returns (message type, text)."""
    from app.ai.index import index_pdf
    from app.ingest.pdf import looks_scanned, read_pdf

    try:
        pages = read_pdf(str(path))
    except Exception as e:
        return "error", f"Could not read the file: {e}"
    if all(looks_scanned(p["text"]) for p in pages):
        return "error", "No readable text found (scanned image?). OCR is not supported yet."

    doc_id, is_new = db.add_document(conn, project_id, str(path))
    if not is_new:
        return "info", "This exact file was already uploaded, so nothing was added."
    try:
        n = index_pdf(embedder, project_id, doc_id, path.name, pages)
    except Exception as e:                      # e.g. Ollama not running
        db.delete_document(conn, doc_id)        # undo, so a retry is not treated as a duplicate
        return "error", f"Could not index the PDF ({type(e).__name__}). Is Ollama running? Nothing was saved."
    return "success", f"Indexed {n} text chunks from {len(pages)} pages of {path.name}."


def index_latest_schedule(conn, project_id: int, embedder) -> str:
    """Makes the latest schedule searchable. Returns a short status text; never raises."""
    from app.ai.index import index_schedule

    activities = db.load_latest_activities(conn, project_id)
    if not activities:
        return "No schedule to index."
    doc_id = conn.execute("SELECT MAX(document_id) AS d FROM activities WHERE project_id = ?",
                          (project_id,)).fetchone()["d"]
    try:
        n = index_schedule(embedder, project_id, doc_id, activities)
    except Exception as e:
        return f"Not searchable yet ({type(e).__name__}). Is Ollama running with the embedding model?"
    return f"Indexed {n} schedule rows for questions."
