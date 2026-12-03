"""Shows exactly what the model is given and what it returns for one question.
Usage: python try_debug9.py "Which activities are at risk of delay?"
"""
import sys
from datetime import date

from app import config, db
from app.ai.index import OllamaEmbedder
from app.ai import qa

q = " ".join(sys.argv[1:]) or "Which activities are at risk of delay?"
conn = db.connect(config.DB_PATH)
pid = db.get_or_create_project(conn, "Demo Substation Project", date(2026, 11, 30))
emb = OllamaEmbedder()
items = []
if qa.is_risk_question(q):
    items += qa._rule_evidence(db.load_latest_activities(conn, pid), date(2026, 11, 30))
items += qa._passage_evidence(emb, pid, q, 4 if items else config.TOP_K)
print(f"Evidence items found: {len(items)}")
for i, it in enumerate(items, 1):
    print(f"[E{i}] ({it['label']}) {it['text'][:150]}")
if not items:
    raise SystemExit("\nNothing indexed. Click 'Rebuild search index' in the dashboard first.")
text = "\n".join(f"[E{i}] ({it['label']}) {it['text']}" for i, it in enumerate(items, 1))
res, err = qa._ask_model(qa.build_answer_llm(), [("system", qa.SYSTEM_PROMPT),
                                                 ("human", f"Question: {q}\n\nEvidence:\n{text}")])
print("\nRaw model result:", res if res else f"FAILED: {err}")
