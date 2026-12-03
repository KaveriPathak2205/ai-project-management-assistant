from app.ingest.excel import load_schedule
from app.ingest.validate import to_activities

path = "data/sample/sample_schedule.xlsx"
df = load_schedule(path)

# Deliberately damage two rows to see validation catch them.
df.loc[2, "percent_complete"] = 140                 # impossible percentage
df.loc[4, "activity"] = None                        # missing name

activities, problems = to_activities(df, file="sample_schedule.xlsx")

print(f"Valid: {len(activities)}   Rejected: {len(problems)}\n")
for a in activities:
    print(f"{a.name:<24} due {a.planned_finish}  source: row {a.source.row}")
print()
for p in problems:
    print(f"Row {p['row']} rejected -> {p['problem']}")