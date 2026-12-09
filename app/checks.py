"""Deterministic verification checks.

The LLM review is an opinion; these are facts. A plan only earns the
"Verified" badge when every code check passes *and* the review loop approved it.
"""
from __future__ import annotations

import re
from datetime import date

from .models import Check, DraftPlan, PlanRequest
from .rules import (
    TEMPLATES,
    _catering_amount,
    _find_overlaps,
    _missing_essentials,
    _parse_time,
    money,
    normalize_event_type,
)

OUTDOOR_RE = re.compile(
    r"outdoor|open[- ]?air|lawn|garden|beach|terrace|rooftop|ground|park\b|picnic|poolside",
    re.IGNORECASE,
)

AV_RE = re.compile(r"projector|audio|\bmic\b|sound|\bav\b|equipment|laptop|screen|wifi|internet|\bdj\b|stream", re.IGNORECASE)
SPEAKER_RE = re.compile(r"speaker|trainer|instructor|facilitator|presenter|host|keynote", re.IGNORECASE)


def _checklist_text(draft: DraftPlan) -> str:
    return " ".join(item.task.lower() for item in draft.checklist)


def _contingency(draft: DraftPlan) -> float:
    return sum(b.amount for b in draft.budget if "contingency" in b.category.lower())


def run_checks(req: PlanRequest, draft: DraftPlan) -> list[Check]:
    key = normalize_event_type(req.event_type)
    template = TEMPLATES[key]
    checks: list[Check] = []

    allocated = draft.allocated
    budget_ok = 0 < allocated <= req.budget * 1.005 and allocated >= req.budget * 0.95
    checks.append(
        Check(
            id="budget_total",
            label="Budget adds up",
            passed=budget_ok,
            detail=(
                f"{money(allocated, req.currency)} allocated of "
                f"{money(req.budget, req.currency)} budget."
            ),
        )
    )

    positive = all(item.amount > 0 for item in draft.budget)
    seen: set[str] = set()
    duplicate = False
    for item in draft.budget:
        slug = item.category.strip().lower()
        if slug in seen:
            duplicate = True
        seen.add(slug)
    checks.append(
        Check(
            id="budget_lines",
            label="Budget lines are valid",
            passed=positive and not duplicate,
            detail="Every category is positive and unique." if positive and not duplicate
            else "Found a zero/negative or duplicate budget line.",
        )
    )

    reserve = _contingency(draft) + max(0.0, req.budget - allocated)
    reserve_share = reserve / req.budget if req.budget else 0
    checks.append(
        Check(
            id="contingency",
            label="Contingency reserve ≥ 5%",
            passed=reserve_share >= 0.05 - 1e-9,
            detail=f"{money(reserve, req.currency)} ({reserve_share * 100:.1f}%) is protected for surprises.",
        )
    )

    if req.currency == "INR":
        minimum, _ = template["food_per_guest"]
        catering = _catering_amount(draft, template)
        per_guest = catering / req.guests if req.guests else 0
        budget_per_guest = req.budget / req.guests if req.guests else 0
        infeasible = budget_per_guest < minimum * 1.5
        food_ok = per_guest >= minimum or infeasible
        checks.append(
            Check(
                id="per_guest",
                label="Catering is realistic per guest",
                passed=food_ok,
                severity="warning" if infeasible and per_guest < minimum else "error",
                detail=(
                    f"{money(per_guest, req.currency)} per guest against a "
                    f"{money(minimum, req.currency)} realistic minimum"
                    + (" — the total budget itself is tight, so this needs a user decision."
                       if infeasible and per_guest < minimum else ".")
                ),
            )
        )

    overlaps = _find_overlaps(draft.schedule)
    last_end = max(
        (_parse_time(item.time) + item.duration_min for item in draft.schedule),
        default=0,
    )
    schedule_ok = not overlaps and last_end <= 23 * 60 + 30
    checks.append(
        Check(
            id="schedule",
            label="Schedule has no clashes",
            passed=schedule_ok,
            detail=(
                "No overlapping blocks; the event ends by 23:30."
                if schedule_ok
                else f"{len(overlaps)} overlap(s); last activity ends at "
                f"{last_end // 60:02d}:{last_end % 60:02d}."
            ),
        )
    )

    missing = _missing_essentials(draft, req)
    text = _checklist_text(draft)
    type_missing: list[str] = []
    if key in ("conference", "corporate"):
        if not SPEAKER_RE.search(text):
            type_missing.append("speakers/facilitators")
        if not AV_RE.search(text):
            type_missing.append("AV/equipment")
    if req.guests >= 100:
        if not re.search(r"first[- ]?aid|medical|ambulance|doctor|nurse", text):
            type_missing.append("first aid")
        if not re.search(r"security|crowd|marshal|volunteer", text):
            type_missing.append("crowd/security")
    if OUTDOOR_RE.search(f"{req.event_type} {req.notes}") and not re.search(
        r"rain|weather|canopy|tent|shamiana|backup venue|indoor backup|umbrella", text
    ):
        type_missing.append("weather backup")
    all_missing = missing + [m for m in type_missing if m not in missing]
    checks.append(
        Check(
            id="checklist",
            label="Checklist covers essentials",
            passed=not all_missing,
            detail="All essential tasks are present." if not all_missing
            else "Missing: " + ", ".join(all_missing) + ".",
        )
    )

    days_left = (req.event_date - date.today()).days
    checks.append(
        Check(
            id="date",
            label="Event date is in the future",
            passed=days_left >= 0,
            detail=(
                f"{days_left} day(s) to go."
                if days_left >= 0
                else f"The date {req.event_date.isoformat()} is in the past."
            ),
        )
    )

    return checks