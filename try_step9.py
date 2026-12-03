import sys
from datetime import date
from pathlib import Path

from app import config, db
from app.ai.extract import check_ollama
from app.ai.index import OllamaEmbedder, index_schedule
from app.ai.qa import answer_question, build_answer_llm
from app.service import process_pdf

for model in (config.CHAT_MODEL, config.EMBED_MODEL):
    problem = check_ollama(model)
    if problem:
        raise SystemExit(problem)

conn = db.connect(config.DB_PATH)
db.init_db(conn)
project_id = db.get_or_create_project(conn, "Demo Substation Project", date(2026, 11, 30))
embedder = OllamaEmbedder()

# 1) index the latest Excel schedule that is already in the database
activities = db.load_latest_activities(conn, project_id)
if not activities:
    raise SystemExit("No schedule in the database. Run try_step4.py first.")
row = conn.execute("SELECT MAX(document_id) AS d FROM activities WHERE project_id = ?", (project_id,)).fetchone()
print("Indexed schedule rows:", index_schedule(embedder, project_id, row["d"], activities))

# 2) register and index the sample PDF report
print(*process_pdf(Path("data/sample/sample_report.pdf"), conn, project_id, embedder))

# 3) ask questions
questions = sys.argv[1:] or [
    "Which activities are at risk of delay?",
    "Why is the equipment procurement delayed?",
    "Who owns the commissioning plan?",
    "What is the budget of the project?",
]
llm = build_answer_llm()
for q in questions:
    print("\n" + "=" * 70 + f"\nQ: {q}")
    a = answer_question(conn, project_id, q, date(2026, 11, 30), embedder, llm)
    print(f"[route: {a.route}]\nA: {a.text}")
    for r in a.references:
        print(f"   [{r.id}] {r.label}")
    for w in a.warnings:
        print("   warning:", w)
conn.close()
