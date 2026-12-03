from datetime import date

from app.models import Activity, SourceRef
from app.rules.risk import assess

TODAY = date(2026, 11, 30)


def make(**kwargs) -> Activity:
    return Activity(name="Test activity", source=SourceRef(file="test.xlsx", row=2), **kwargs)


def test_completed_activity_is_completed():
    r = assess(make(actual_finish=date(2026, 11, 1)), TODAY)
    assert r.level == "Completed"


def test_overdue_is_high():
    r = assess(make(planned_finish=date(2026, 11, 25), percent_complete=80), TODAY)
    assert r.level == "High"
    assert "Overdue by 5 days" in r.reasons


def test_forecast_later_than_plan_is_high():
    r = assess(make(planned_finish=date(2026, 12, 20), forecast_finish=date(2027, 1, 8),
                    percent_complete=50), TODAY)
    assert r.level == "High"
    assert "Forecast is 19 days later than plan" in r.reasons


def test_forecast_earlier_than_plan_is_not_a_risk():
    r = assess(make(planned_finish=date(2026, 12, 20), forecast_finish=date(2026, 12, 10),
                    percent_complete=90), TODAY)
    assert r.level == "No rule triggered"


def test_due_soon_and_low_progress_is_medium():
    r = assess(make(planned_finish=date(2026, 12, 9), percent_complete=40), TODAY)
    assert r.level == "Medium"


def test_due_soon_with_blocker_is_medium():
    r = assess(make(planned_finish=date(2026, 12, 11), percent_complete=75,
                    blocker="Permit pending"), TODAY)
    assert r.level == "Medium"


def test_due_today_counts_as_due_soon_not_overdue():
    r = assess(make(planned_finish=TODAY, percent_complete=40), TODAY)
    assert r.level == "Medium"


def test_day_14_is_inside_window():
    r = assess(make(planned_finish=date(2026, 12, 14), percent_complete=40), TODAY)
    assert r.level == "Medium"


def test_day_15_is_outside_window():
    r = assess(make(planned_finish=date(2026, 12, 15), percent_complete=40), TODAY)
    assert r.level == "No rule triggered"


def test_missing_progress_and_forecast_is_unknown():
    r = assess(make(planned_finish=date(2026, 12, 22)), TODAY)
    assert r.level == "Unknown"


def test_missing_planned_date_is_unknown():
    r = assess(make(percent_complete=50), TODAY)
    assert r.level == "Unknown"


def test_overdue_by_one_day_is_high():
    r = assess(make(planned_finish=date(2026, 11, 29), percent_complete=90), TODAY)
    assert r.level == "High"