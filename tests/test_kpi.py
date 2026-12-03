from datetime import date

from app.models import Activity, SourceRef
from app.rules.kpi import compute_kpis

TODAY = date(2026, 11, 30)


def make(**kw) -> Activity:
    return Activity(name="X", owner="Mona", source=SourceRef(file="t.xlsx", row=2), **kw)


def test_empty_list_gives_none_not_a_crash():
    k = compute_kpis([], TODAY)
    assert k["milestone_completion_pct"] is None
    assert k["data_completeness_pct"] is None
    assert k["total_activities"] == 0


def test_milestone_completion():
    acts = [
        make(is_milestone=True, planned_finish=date(2026, 11, 1), actual_finish=date(2026, 11, 1), percent_complete=100),
        make(is_milestone=True, planned_finish=date(2026, 12, 20), percent_complete=10),
        make(is_milestone=False, planned_finish=date(2026, 12, 20), percent_complete=10),
    ]
    assert compute_kpis(acts, TODAY)["milestone_completion_pct"] == 50.0


def test_on_time_completion():
    acts = [
        make(planned_finish=date(2026, 11, 10), actual_finish=date(2026, 11, 9), percent_complete=100),
        make(planned_finish=date(2026, 11, 10), actual_finish=date(2026, 11, 12), percent_complete=100),
    ]
    assert compute_kpis(acts, TODAY)["on_time_completion_pct"] == 50.0


def test_overdue_ignores_finished_activities():
    acts = [
        make(planned_finish=date(2026, 11, 10), actual_finish=date(2026, 11, 9), percent_complete=100),
        make(planned_finish=date(2026, 11, 10), percent_complete=50),
    ]
    assert compute_kpis(acts, TODAY)["overdue_activities"] == 1


def test_forecast_slip_and_completeness():
    acts = [
        make(planned_finish=date(2026, 12, 18), forecast_finish=date(2027, 1, 8), percent_complete=50),
        make(planned_finish=date(2026, 12, 22)),   # no progress -> incomplete data
    ]
    k = compute_kpis(acts, TODAY)
    assert k["largest_forecast_slip_days"] == 21
    assert k["data_completeness_pct"] == 50.0