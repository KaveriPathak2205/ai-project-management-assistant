from app.ingest.excel import load_schedule

df = load_schedule("data/sample/sample_schedule.xlsx")
print(df[["source_row", "activity", "planned_finish", "percent_complete", "milestone"]].to_string(index=False))
print()
print("Rows loaded:", len(df))
print("Milestones:", int(df["milestone"].sum()))
print("Missing progress:", int(df["percent_complete"].isna().sum()))