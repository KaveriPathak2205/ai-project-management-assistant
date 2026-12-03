from datetime import date

from app import db
from app.rules.risk import assess_all

TODAY = date(2026, 11, 30)   # the report's status date, fixed so results are repeatable

conn = db.connect()
project_id = db.get_or_create_project(conn, "Demo Substation Project")
activities = db.load_activities(conn, project_id)

# Because Step 4 may have loaded the file more than once, keep one copy of each activity.
unique = {(a.id, a.source.row): a for a in activities}.values()

for a, r in assess_all(list(unique), TODAY):
    print(f"[{r.level}] {a.name} (row {a.source.row})")
    for reason in r.reasons:
        print(f"      - {reason}")
conn.close()