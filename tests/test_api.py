from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api, config

SAMPLE = Path(__file__).resolve().parent.parent / "data" / "sample" / "sample_schedule.xlsx"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setattr(config, "UPLOAD_DIR", tmp_path / "uploads")
    return TestClient(api.app)


def make_project(client) -> int:
    r = client.post("/projects", json={"name": "Demo", "reporting_date": "2026-11-30"})
    assert r.status_code == 200
    return r.json()["id"]


def upload_sample(client, pid, name="sample_schedule.xlsx"):
    return client.post(f"/projects/{pid}/documents",
                       files={"file": (name, SAMPLE.read_bytes(), XLSX)})


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_creating_same_project_twice_returns_same_id(client):
    assert make_project(client) == make_project(client)


def test_unknown_project_is_404(client):
    assert client.get("/projects/999/kpis").status_code == 404


def test_upload_then_duplicate(client):
    pid = make_project(client)
    first = upload_sample(client, pid)
    assert first.status_code == 200 and first.json()["status"] == "saved"
    assert upload_sample(client, pid).json()["status"] == "duplicate"


def test_rejects_wrong_extension_and_empty_file(client):
    pid = make_project(client)
    bad = client.post(f"/projects/{pid}/documents", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert bad.status_code == 400
    empty = client.post(f"/projects/{pid}/documents", files={"file": ("a.xlsx", b"", XLSX)})
    assert empty.status_code == 400


def test_corrupt_xlsx_gives_clean_error(client):
    pid = make_project(client)
    r = client.post(f"/projects/{pid}/documents", files={"file": ("broken.xlsx", b"not a real excel file", XLSX)})
    assert r.status_code == 400
    assert "Could not read" in r.json()["detail"]


def test_path_in_file_name_is_stripped(client, tmp_path):
    pid = make_project(client)
    upload_sample(client, pid, name="..\\..\\evil.xlsx")
    stored = list((tmp_path / "uploads").rglob("*.xlsx"))
    assert len(stored) == 1 and stored[0].name == "evil.xlsx"


def test_kpis_match_the_dashboard(client):
    pid = make_project(client)
    upload_sample(client, pid)
    k = client.get(f"/projects/{pid}/kpis").json()
    assert k["status_date"] == "2026-11-30"
    assert k["total_activities"] == 6
    assert k["high_risk_activities"] == 2
    assert k["overdue_activities"] == 1
    assert k["largest_forecast_slip_days"] == 21
    assert k["data_completeness_pct"] == 83.3
    assert k["milestone_completion_pct"] == 0.0
    assert k["on_time_completion_pct"] is None


def test_status_date_changes_results(client):
    pid = make_project(client)
    upload_sample(client, pid)
    k = client.get(f"/projects/{pid}/kpis", params={"status_date": "2026-12-15"}).json()
    assert k["overdue_activities"] == 3     # Foundation, Cable routing, Site access


def test_risks_are_sorted_and_filterable(client):
    pid = make_project(client)
    upload_sample(client, pid)
    allr = client.get(f"/projects/{pid}/risks").json()
    assert [r["level"] for r in allr][:2] == ["High", "High"]
    high = client.get(f"/projects/{pid}/risks", params={"level": "high"}).json()
    assert [r["activity"]["name"] for r in high] == ["Foundation design", "Equipment procurement"]
    assert high[0]["reasons"][0] == "Overdue by 10 days"
    assert high[0]["activity"]["source"]["row"] == 2


def test_milestones(client):
    pid = make_project(client)
    upload_sample(client, pid)
    names = [m["name"] for m in client.get(f"/projects/{pid}/milestones").json()]
    assert names == ["Site access approval", "Equipment procurement", "Commissioning plan"]