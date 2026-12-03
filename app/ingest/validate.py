"""Turns cleaned table rows into validated Activity objects."""
import pandas as pd
from pydantic import ValidationError

from app.models import Activity, SourceRef


def to_activities(df: pd.DataFrame, file: str, sheet: str = "Schedule"):
    """Returns (valid activities, list of problems). One bad row never stops the rest."""
    good, problems = [], []
    for rec in df.to_dict(orient="records"):
        row = rec.get("source_row")
        try:
            good.append(Activity(
                id=rec.get("id"),
                name=rec.get("activity"),
                owner=rec.get("owner"),
                is_milestone=rec.get("milestone", False),
                planned_finish=rec.get("planned_finish"),
                forecast_finish=rec.get("forecast_finish"),
                actual_finish=rec.get("actual_finish"),
                percent_complete=rec.get("percent_complete"),
                blocker=rec.get("blocker"),
                source=SourceRef(file=file, sheet=sheet, row=row),
            ))
        except ValidationError as e:
            reasons = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            problems.append({"row": row, "problem": reasons})
    return good, problems