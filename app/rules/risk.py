"""Delay risk rules. Plain Python, so every flag can be explained and repeated."""
from datetime import date

from pydantic import BaseModel

from app.models import Activity

DUE_SOON_DAYS = 14        # "due soon" window
LOW_PROGRESS_PCT = 70     # below this, a due-soon activity is a concern


class RiskResult(BaseModel):
    level: str            # High, Medium, Unknown, No rule triggered, Completed
    reasons: list[str]


def assess(a: Activity, today: date,
           window: int = DUE_SOON_DAYS, low_progress: float = LOW_PROGRESS_PCT) -> RiskResult:
    if a.actual_finish:
        return RiskResult(level="Completed", reasons=[])

    if a.percent_complete is not None and a.percent_complete >= 100:
        # Reported as done, so it is not "overdue"; the missing date is a data gap worth showing.
        return RiskResult(level="Completed", reasons=["Marked 100% complete but has no actual finish date"])

    high, medium = [], []
    if a.planned_finish:
        days_left = (a.planned_finish - today).days
        if days_left < 0:
            high.append(f"Overdue by {-days_left} days")
        if a.forecast_finish and a.forecast_finish > a.planned_finish:
            slip = (a.forecast_finish - a.planned_finish).days
            high.append(f"Forecast is {slip} days later than plan")
        if 0 <= days_left <= window:
            if a.percent_complete is not None and a.percent_complete < low_progress:
                medium.append(f"Due in {days_left} days and only {a.percent_complete:.0f}% complete")
            if a.blocker:
                medium.append(f"Due in {days_left} days with open blocker: {a.blocker}")

    if high:
        return RiskResult(level="High", reasons=high + medium)
    if medium:
        return RiskResult(level="Medium", reasons=medium)
    if a.planned_finish is None or (a.percent_complete is None and a.forecast_finish is None):
        return RiskResult(level="Unknown", reasons=["Not enough data to assess"])
    return RiskResult(level="No rule triggered", reasons=[])


def assess_all(activities: list[Activity], today: date):
    """Returns [(activity, result)] with the most urgent first."""
    order = {"High": 0, "Medium": 1, "Unknown": 2, "No rule triggered": 3, "Completed": 4}
    pairs = [(a, assess(a, today)) for a in activities]
    return sorted(pairs, key=lambda p: (order[p[1].level], p[0].planned_finish or date.max))
