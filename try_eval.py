"""Scores the assistant on data/eval/questions.json. Needs Ollama running and the sample data loaded
(run try_step9.py once first). Usage: python try_eval.py"""
import json
from datetime import date

from app import config, db
from app.ai.extract import check_ollama
from app.ai.index import OllamaEmbedder, search
from app.ai.qa import build_answer_llm
from app.evaluation import load_cases, run_eval

for model in (config.CHAT_MODEL, config.EMBED_MODEL):
    problem = check_ollama(model)
    if problem:
        raise SystemExit(problem)

conn = db.connect(config.DB_PATH)
db.init_db(conn)
pid = db.get_or_create_project(conn, "Demo Substation Project", date(2026, 11, 30))
emb = OllamaEmbedder()
cases = load_cases("data/eval/questions.json")
results = run_eval(cases, conn, pid, date(2026, 11, 30), emb, build_answer_llm())

for c, r in zip(cases, results):
    top = search(emb, pid, c["question"], 1)
    dist = f"{top[0]['distance']:.2f}" if top else "n/a"
    print(f"[{'PASS' if r['passed'] else 'FAIL'}] {r['question']}  ({r['seconds']}s, best match distance {dist})")
    for p in r["problems"]:
        print("        -", p)
    if not r["passed"]:
        print("        answer:", r["answer"][:200].replace("\n", " "))
passed = sum(r["passed"] for r in results)
print(f"\n{passed} of {len(results)} passed")
json.dump(results, open("data/eval/last_results.json", "w"), indent=2)
