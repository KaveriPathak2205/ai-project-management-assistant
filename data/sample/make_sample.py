"""Creates a fictional project schedule as an Excel file."""
from pathlib import Path
import pandas as pd

rows = [
    # ID, Activity, Owner, Milestone, Planned Finish, Forecast Finish, Actual Finish, % Complete, Blocker
    ("A1", "Foundation design",      "Mona",  "No",  "2026-11-20", "2026-11-27", None, 85,   None),
    ("A2", "Equipment procurement",  "Omar",  "Yes", "2026-12-18", "2027-01-08", None, 50,   None),
    ("A3", "Cable routing drawings", "Layla", "No",  "2026-12-09", None,         None, 40,   None),
    ("A4", "Site access approval",   "Sara",  "Yes", "2026-12-11", None,         None, 75,   "Permit pending"),
    ("A5", "Test procedure",         "Omar",  "No",  "2026-12-22", None,         None, None, None),
    ("A6", "Commissioning plan",     "Mona",  "Yes", "2027-02-15", None,         None, 10,   None),
]
columns = ["ID", "Activity", "Owner", "Milestone", "Planned Finish",
           "Forecast Finish", "Actual Finish", "% Complete", "Blocker"]

df = pd.DataFrame(rows, columns=columns)
out = Path(__file__).parent / "sample_schedule.xlsx"
df.to_excel(out, sheet_name="Schedule", index=False)
print("Created", out)