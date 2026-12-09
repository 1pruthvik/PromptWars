"""Deterministic stress test: would this plan survive real-world shocks?

Borrowed in spirit from the best event-planning projects on GitHub and adapted
to our data model. No LLM required; mitigations are event-specific templates.
"""
from __future__ import annotations

import math
import re

from .models import DraftPlan, PlanRequest, StressReport, StressScenario
from .rules import _catering_amount, _parse_time, money

OUTDOOR_RE = re.compile(
    r"outdoor|open[- ]?air|lawn|garden|beach|terrace|rooftop|ground|park\b|picnic|poolside",
    re.IGNORECASE,
)
RAIN_RE = re.compile(
    r"rain|weather|canopy|tent|shamiana|backup venue|indoor backup|umbrella",
    re.IGNORECASE,
)


def stress_test(req: PlanRequest, draft: DraftPlan) -> StressReport:
    allocated = draft.allocated
    contingency = sum(b.amount for b in draft.budget if "contingency" in b.category.lower())
    reserve = contingency + max(0.0, req.budget - allocated)
    non_reserve = [b for b in draft.budget if "contingency" not in b.category.lower()]
    biggest = max(non_reserve, key=lambda b: b.amount, default=None)

    vendor_need = math.ceil((biggest.amount if biggest else 0) * 0.20)
    vendor_ok = reserve >= vendor_need
    vendor = StressScenario(
        id="vendor_cancels",
        title=f"Biggest vendor cancels ({biggest.category if biggest else 'n/a'})",
        passed=vendor_ok,
        detail=(
            f"A 20% last-minute rebooking premium is {money(vendor_need, req.currency)}, "
            f"against {money(reserve, req.currency)} in reserve."
        ),
        mitigation="" if vendor_ok else (
            "Shortlist a backup vendor with a written quote and raise the contingency line."
        ),
    )

    extra_guests = math.ceil(req.guests * 0.20)
    food = _catering_amount(draft, {"food_key": ""})
    per_guest = food / req.guests if req.guests else 0
    food_need = math.ceil(per_guest * extra_guests)
    guests_ok = reserve >= food_need
    more_guests = StressScenario(
        id="more_guests",
        title=f"{extra_guests} extra guests arrive (+20%)",
        passed=guests_ok,
        detail=(
            f"Feeding them at the planned rate costs {money(food_need, req.currency)}, "
            f"against {money(reserve, req.currency)} in reserve."
        ),
        mitigation="" if guests_ok else (
            "Ask the caterer for a 20% surge option and move part of the reserve into food."
        ),
    )

    outdoor = bool(OUTDOOR_RE.search(f"{req.event_type} {req.notes}"))
    checklist_text = " ".join(item.task for item in draft.checklist)
    covered = bool(RAIN_RE.search(checklist_text))
    rain_ok = not outdoor or covered
    rain = StressScenario(
        id="rain",
        title="It rains on event day",
        passed=rain_ok,
        detail=(
            "The brief does not suggest an outdoor venue, so rain mostly affects travel."
            if not outdoor
            else "A canopy or indoor backup is already in the checklist."
            if covered
            else "The event is outdoors and the checklist has no rain backup."
        ),
        mitigation="" if rain_ok else "Book a canopy or indoor backup space and add it to the checklist.",
    )

    last_end = max(
        (_parse_time(item.time) + item.duration_min for item in draft.schedule),
        default=0,
    )
    deadline = 23 * 60 + 30
    overrun = last_end + 45 - deadline
    late_ok = overrun <= 0
    late = StressScenario(
        id="late_start",
        title="The first session starts 45 minutes late",
        passed=late_ok,
        detail=(
            f"The day still finishes {-overrun} min before the 23:30 cutoff."
            if late_ok
            else f"The day would overrun the 23:30 cutoff by {overrun} min."
        ),
        mitigation="" if late_ok else (
            "Add a 30-minute buffer before the end, or shorten the longest session by 45 minutes."
        ),
    )

    scenarios = [vendor, more_guests, rain, late]
    passed = sum(1 for s in scenarios if s.passed)
    return StressReport(
        resilience=round(passed / len(scenarios) * 100),
        scenarios=scenarios,
    )