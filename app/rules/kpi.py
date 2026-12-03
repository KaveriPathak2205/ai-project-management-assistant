"""KPI calculations for the dashboard."""
from datetime import date

from app.models import Activity
from app.rules.risk import assess


def _pct(part: int, whole: int):
    """Percentage, or None when there is nothing to divide by."""
    return round(100 * part / whole, 1) if whole else None


def compute_kpis(activities: list[Activity], today: date) -> dict:
    milestones = [a for a in activities if a.is_milestone]
    milestones_done = [a for a in milestones if a.actual_finish]

    finished_with_plan = [a for a in activities if a.actual_finish and a.planned_finish]
    on_time = [a for a in finished_with_plan if a.actual_finish <= a.planned_finish]

    overdue = [a for a in activities
               if not a.actual_finish and a.planned_finish and a.planned_finish < today]

    high_risk = [a for a in activities if assess(a, today).level == "High"]

    slips = [(a.forecast_finish - a.planned_finish).days for a in activities
             if not a.actual_finish and a.planned_finish and a.forecast_finish
             and a.forecast_finish > a.planned_finish]

    complete = [a for a in activities
                if a.owner and a.planned_finish and a.percent_complete is not None]

    return {
        "total_activities": len(activities),
        "milestone_completion_pct": _pct(len(milestones_done), len(milestones)),
        "on_time_completion_pct": _pct(len(on_time), len(finished_with_plan)),
        "overdue_activities": len(overdue),
        "high_risk_activities": len(high_risk),
        "largest_forecast_slip_days": max(slips) if slips else 0,
        "data_completeness_pct": _pct(len(complete), len(activities)),
    }