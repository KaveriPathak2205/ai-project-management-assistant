from datetime import date

from app import db
from app.ingest.excel import load_schedule
from app.ingest.validate import to_activities

PATH = "data/sample/sample_schedule.xlsx"

conn = db.connect()
db.init_db(conn)

project_id = db.get_or_create_project(conn, "Demo Substation Project", date(2026, 11, 30))
doc_id, is_new = db.add_document(conn, project_id, PATH)

if is_new:
    df = load_schedule(PATH)
    activities, problems = to_activities(df, file="sample_schedule.xlsx")
    saved = db.save_activities(conn, project_id, doc_id, activities)
    print(f"New file: saved {saved} activities, {len(problems)} rejected")
else:
    print("This file was already uploaded. Nothing added.")

print("\nRead back from the database:")
for a in db.load_activities(conn, project_id):
    print(f"  {a.name:<24} due {a.planned_finish}  milestone={a.is_milestone}  row {a.source.row}")

print("\nA plain SQL question:")
for r in conn.execute("SELECT owner, COUNT(*) AS n FROM activities GROUP BY owner ORDER BY n DESC, owner"):
    print(f"  {r['owner']}: {r['n']} activities")
conn.close()