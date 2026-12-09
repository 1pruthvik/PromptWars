from datetime import date, timedelta

import pytest

from app import rules
from app.models import PlanRequest


def make_request(**overrides):
    payload = {
        "event_type": "Wedding",
        "event_date": date.today() + timedelta(days=45),
        "budget": 1_500_000,
        "guests": 350,
        "currency": "INR",
        "city": "Bengaluru",
        "event_name": "Test Wedding",
        "notes": "Outdoor, vegetarian-friendly.",
    }
    payload.update(overrides)
    return PlanRequest(**payload)


@pytest.mark.parametrize(
    "event_type",
    ["Wedding", "Engagement", "Birthday Party", "Baby Shower", "Corporate Event", "Conference", "Private Party", "Other"],
)
def test_rule_engine_produces_checked_plan(event_type, offline_env):
    req = make_request(event_type=event_type)
    plan, _ = rules.mastermind(req)
    assert plan.budget_per_guest == pytest.approx(req.budget / req.guests, rel=0.01)
    assert len(plan.tasks) == 3

    draft_v1, _ = rules.workhorse(req, plan, version=1)
    review_v1, _ = rules.advocate(req, draft_v1)
    assert review_v1.verdict == "revise"
    assert {i.area for i in review_v1.issues} >= {"budget", "schedule", "checklist"}

    draft_v2, _ = rules.workhorse(req, plan, version=2, previous=draft_v1, issues=review_v1.issues)
    review_v2, _ = rules.advocate(req, draft_v2)
    assert review_v2.verdict == "approve"
    assert review_v2.score == 100
    assert draft_v2.allocated == pytest.approx(req.budget, abs=0.01)
    assert len(draft_v2.schedule) >= 5
    assert len(draft_v2.checklist) >= 15


def test_final_schedule_has_no_overlaps(offline_env):
    req = make_request(event_type="Conference", guests=600)
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=2)
    assert rules._find_overlaps(draft.schedule) == []
    assert all(0 <= rules._parse_time(item.time) < 24 * 60 for item in draft.schedule)


def test_budget_split_sums_to_budget_for_all_templates(offline_env):
    for event_type in ["Wedding", "Birthday Party", "Corporate Event", "Other"]:
        req = make_request(event_type=event_type, budget=875_000, guests=180)
        plan, _ = rules.mastermind(req)
        draft, _ = rules.workhorse(req, plan, version=2)
        assert draft.allocated == pytest.approx(875_000, abs=0.01)
        contingency = next(b for b in draft.budget if "contingency" in b.category.lower())
        assert contingency.amount >= 875_000 * 0.05 - 1


def test_unrealistic_budget_is_reported_not_hidden(offline_env):
    req = make_request(budget=40_000, guests=300)
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=2)
    review, _ = rules.advocate(req, draft)
    assert any("per guest" in issue.message for issue in review.issues)


def test_past_date_is_critical(offline_env):
    req = make_request(event_date=date.today() - timedelta(days=2))
    plan, _ = rules.mastermind(req)
    draft, _ = rules.workhorse(req, plan, version=2)
    review, _ = rules.advocate(req, draft)
    assert review.verdict == "revise"
    assert any(issue.severity == "critical" and "past" in issue.message for issue in review.issues)


def test_event_type_aliases(offline_env):
    assert rules.normalize_event_type("bday") == "birthday"
    assert rules.normalize_event_type("Annual Day") == "corporate"
    assert rules.normalize_event_type("sangeet") == "wedding"
    assert rules.normalize_event_type("completely unknown") == "other"