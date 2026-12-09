from datetime import date, timedelta

from app import rules
from app.checks import run_checks
from app.models import PlanRequest
from app.stress import stress_test


def make_request(**overrides):
    payload = {
        "event_type": "Wedding",
        "event_date": date.today() + timedelta(days=45),
        "budget": 1_500_000,
        "guests": 350,
        "currency": "INR",
        "city": "Bengaluru",
        "notes": "Outdoor evening wedding.",
    }
    payload.update(overrides)
    return PlanRequest(**payload)


def test_code_checks_pass_for_healthy_plan(offline_env):
    req = make_request()
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=2)
    checks = run_checks(req, draft)
    assert {c.id for c in checks} >= {
        "budget_total", "budget_lines", "contingency", "per_guest", "schedule", "checklist", "date"
    }
    assert all(check.passed for check in checks), [c.model_dump() for c in checks]


def test_checks_catch_over_budget_and_past_date(offline_env):
    req = make_request(event_date=date.today() - timedelta(days=1))
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=1)
    checks = {c.id: c for c in run_checks(req, draft)}
    assert checks["budget_total"].passed is False
    assert checks["schedule"].passed is False
    assert checks["checklist"].passed is False
    assert checks["date"].passed is False


def test_stress_report_shape_and_scenarios(offline_env):
    req = make_request()
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=2)
    report = stress_test(req, draft)
    assert len(report.scenarios) == 4
    assert {s.id for s in report.scenarios} == {"vendor_cancels", "more_guests", "rain", "late_start"}
    assert 0 <= report.resilience <= 100
    for scenario in report.scenarios:
        assert scenario.detail
        if not scenario.passed:
            assert scenario.mitigation


def test_stress_detects_outdoor_rain_risk(offline_env):
    req = make_request(notes="Outdoor lawn event", event_type="Wedding")
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=1)
    report = stress_test(req, draft)
    rain = next(s for s in report.scenarios if s.id == "rain")
    assert rain.passed is False
    assert "backup" in rain.mitigation