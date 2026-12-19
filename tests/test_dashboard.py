"""Runs the dashboard headless in both modes."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Runs in a fresh process in which the heavy AI packages cannot be imported, like a small free web host.
SCRIPT = textwrap.dedent("""
    import os, sys, tempfile
    for name in ("chromadb", "langchain_ollama", "langchain_core", "pymupdf", "fastapi", "uvicorn"):
        sys.modules[name] = None                     # importing any of these now fails
    d = tempfile.mkdtemp()
    os.environ.update(DATABASE_PATH=d + "/a.db", UPLOAD_DIR=d + "/up", CHROMA_DIR=d + "/ch", PM_DEMO_MODE="1")
    sys.path.insert(0, {root!r})
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file({app!r}, default_timeout=60).run()
    assert not at.exception, at.exception
    assert [m.label for m in at.metric][:2] == ["Activities", "High risk"], at.metric
    assert at.metric[0].value == "6" and at.metric[1].value == "2"
    assert not at.sidebar.button and not at.text_input[1:] , "demo must not offer uploads or questions"
    [b for b in at.button if b.label.startswith("Preview report")][0].click().run()
    assert not at.exception, at.exception
    assert any("Report preview" in e.label for e in at.expander)
    print("DEMO OK")
""")


def test_demo_mode_runs_without_heavy_ai_packages():
    code = SCRIPT.format(root=str(ROOT), app=str(ROOT / "dashboard" / "streamlit_app.py"))
    out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=180,
                         env={**os.environ, "PYTHONPATH": ""})
    assert "DEMO OK" in out.stdout, out.stdout + out.stderr[-2000:]


def test_demo_report_preview_is_not_saved(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app import config, db
    monkeypatch.setattr(config, "DEMO_MODE", True)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "d.db"))
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "d.db"))
    at = AppTest.from_file(str(ROOT / "dashboard" / "streamlit_app.py"), default_timeout=60).run()
    [b for b in at.button if b.label.startswith("Preview report")][0].click().run()
    assert not at.exception
    conn = db.connect(str(tmp_path / "d.db"))
    pid = conn.execute("SELECT id FROM projects").fetchone()[0]
    assert db.list_reports(conn, pid) == []
    conn.close()


def test_demo_switches_on_with_secret_spellings_and_stays_off_otherwise(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from app import config
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "s.db"))
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "s.db"))
    app = str(ROOT / "dashboard" / "streamlit_app.py")
    for value, expected_demo in [("1", True), ("True", True), (" yes ", True), ("0", False), ("", False)]:
        at = AppTest.from_file(app, default_timeout=60)
        at.secrets["PM_DEMO_MODE"] = value
        at.run()
        assert not at.exception
        assert bool(at.info) == expected_demo and (len(at.sidebar.button) == 0) == expected_demo, value
