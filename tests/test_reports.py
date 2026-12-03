from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api, config, db
from app.ai.qa import AnswerResult
from app.reports import (build_facts, facts_text, narrative_is_safe, render_markdown,
                         upcoming_deadlines, write_narrative)
from app.service import process_file
from tests.test_qa import FakeEmbedder, FakeLLM

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "sample_schedule.xlsx"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
TODAY = date(2026, 11, 30)


class TextLLM:
    def __init__(self, text=None, error=None):
        self.text, self.error = text, error

    def invoke(self, messages):
        if self.error:
            raise ConnectionError(self.error)
        return type("Msg", (), {"content": self.text})()


@pytest.fixture
def acts(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    pid = db.get_or_create_project(conn, "Demo", TODAY)
    assert process_file(SAMPLE, conn, pid)[0] == "success"
    yield db.load_latest_activities(conn, pid)
    conn.close()


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(config, "CHROMA_DIR", str(tmp_path / "chroma"))
    api.app.dependency_overrides[api.get_embedder] = lambda: FakeEmbedder()
    api.app.dependency_overrides[api.get_report_llm] = lambda: TextLLM("Two activities are high risk.")
    api.app.dependency_overrides[api.get_answer_llm] = lambda: FakeLLM(
        AnswerResult(answer="Foundation design is high risk [E1].", cited_ids=["E1"]))
    yield TestClient(api.app)
    api.app.dependency_overrides.clear()


def project_with_data(client):
    pid = client.post("/projects", json={"name": "Demo", "reporting_date": "2026-11-30"}).json()["id"]
    client.post(f"/projects/{pid}/documents", files={"file": ("sample_schedule.xlsx", SAMPLE.read_bytes(), XLSX)})
    return pid


# ---------- deadlines and facts ----------
def test_deadlines_in_the_next_14_days(acts):
    names = [d["activity"] for d in upcoming_deadlines(acts, TODAY, 14)]
    assert names == ["Cable routing drawings", "Site access approval"]


def test_deadlines_exclude_overdue_and_far_future(acts):
    names = [d["activity"] for d in upcoming_deadlines(acts, TODAY, 14)]
    assert "Foundation design" not in names and "Equipment procurement" not in names


def test_facts_text_contains_rule_results(acts):
    t = facts_text(build_facts(acts, TODAY))
    assert "High risk - Foundation design" in t and "Overdue by 10 days" in t


def test_markdown_report_lists_risks_sources_and_draft_note(acts):
    md = render_markdown("Demo", build_facts(acts, TODAY), None)
    assert "**High** - Foundation design" in md and "sample\\_schedule.xlsx, row 2" in md
    assert "Draft" in md and "AI-written" not in md


# ---------- narrative checking ----------
def test_narrative_with_invented_number_is_rejected(acts):
    facts = facts_text(build_facts(acts, TODAY))
    assert narrative_is_safe("2 activities are high risk.", facts)
    assert not narrative_is_safe("47 activities are high risk.", facts)
    assert not narrative_is_safe("", facts)
    assert not narrative_is_safe("Two activities are high risk.", facts)


def test_write_narrative_variants(acts):
    facts = facts_text(build_facts(acts, TODAY))
    assert write_narrative(TextLLM("2 activities are high risk."), facts)[0] == "2 activities are high risk."
    text, warn = write_narrative(TextLLM("Costs rose 93 percent."), facts)
    assert text is None and "not in the facts" in warn
    text, warn = write_narrative(TextLLM(error="down"), facts)
    assert text is None and "Ollama" in warn


# ---------- API ----------
def test_report_is_created_as_draft_then_approved_once(client):
    pid = project_with_data(client)
    r = client.post(f"/projects/{pid}/reports", json={"kind": "weekly"})
    assert r.status_code == 200 and r.json()["status"] == "draft"
    rid = r.json()["id"]
    assert client.get(f"/reports/{rid}").json()["status"] == "draft"
    assert client.post(f"/reports/{rid}/approve").json()["status"] == "approved"
    assert client.post(f"/reports/{rid}/approve").status_code == 409
    listing = client.get(f"/projects/{pid}/reports").json()
    assert listing[0]["status"] == "approved" and "markdown" not in listing[0]


def test_report_with_ai_includes_checked_summary(client):
    pid = project_with_data(client)
    r = client.post(f"/projects/{pid}/reports", json={"use_ai": True}).json()
    assert "Two activities" not in r["markdown"] and r["warnings"]     # spelled-out number: cannot be checked
    api.app.dependency_overrides[api.get_report_llm] = lambda: TextLLM("2 activities are high risk.")
    r = client.post(f"/projects/{pid}/reports", json={"use_ai": True}).json()
    assert "2 activities are high risk." in r["markdown"] and r["warnings"] == []


def test_report_ai_failure_still_gives_rule_based_report(client):
    pid = project_with_data(client)
    api.app.dependency_overrides[api.get_report_llm] = lambda: TextLLM(error="down")
    r = client.post(f"/projects/{pid}/reports", json={"use_ai": True})
    assert r.status_code == 200 and "Foundation design" in r.json()["markdown"] and r.json()["warnings"]


def test_report_without_data_is_400_and_bad_kind_is_422(client):
    pid = client.post("/projects", json={"name": "Empty"}).json()["id"]
    assert client.post(f"/projects/{pid}/reports", json={}).status_code == 400
    assert client.post(f"/projects/{pid}/reports", json={"kind": "x"}).status_code == 422


def test_deadlines_endpoint(client):
    pid = project_with_data(client)
    assert client.get(f"/projects/{pid}/deadlines?days=7").json()["count"] == 0
    body = client.get(f"/projects/{pid}/deadlines?days=14").json()
    assert body["count"] == 2 and body["items"][0]["activity"] == "Cable routing drawings"
    assert client.get(f"/projects/{pid}/deadlines?days=0").status_code == 422
    assert client.get("/projects/999/deadlines").status_code == 404


def test_reindex_then_ask(client):
    pid = project_with_data(client)
    assert "Indexed 6" in client.post(f"/projects/{pid}/reindex").json()["message"]
    a = client.post(f"/projects/{pid}/ask", json={"question": "Which activities are at risk of delay?"}).json()
    assert a["found"] and a["references"][0]["kind"] == "rule"
    assert client.post(f"/projects/{pid}/ask", json={"question": "x"}).status_code == 422


def test_root_redirects_to_docs(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/docs"
