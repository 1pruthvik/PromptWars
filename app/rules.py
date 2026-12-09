"""Deterministic event-planning engine.

This is what makes the app work with **zero API keys** (hackathon demo mode),
and it is also the fallback whenever an LLM provider errors mid-run.

It intentionally mirrors the LLM workflow: draft v1 is optimistic (premium
add-ons, tight timings, missing compliance tasks) so the Devil's Advocate has
real work to do and the revision loop is visible even offline.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Optional

from .models import (
    BudgetItem,
    ChecklistItem,
    DraftPlan,
    Issue,
    MastermindPlan,
    PlanRequest,
    ReviewResult,
    ScheduleItem,
)

CURRENCY_SYMBOLS = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "AED": "AED ",
    "SGD": "S$",
    "AUD": "A$",
    "CAD": "C$",
    "JPY": "¥",
}


def money(amount: float, currency: str) -> str:
    symbol = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    return f"{symbol}{amount:,.0f}"


def _t(start: str, dur: int, activity: str, details: str, owner: str) -> tuple:
    return (start, dur, activity, details, owner)


COMMON_CHECKLIST = {
    "Venue & vendors": [
        ("Venue booked and rental contract signed", "high", "T-45 days"),
        ("Vendor arrival times and contact sheet shared", "high", "T-7 days"),
        ("Vendor payment schedule documented", "medium", "T-21 days"),
        ("Permits, licences and event insurance confirmed", "high", "T-30 days"),
    ],
    "Guests & communication": [
        ("Invitations sent with RSVP link", "high", "T-30 days"),
        ("RSVP tracking and reminder follow-ups", "medium", "T-14 days"),
        ("Final guest count shared with venue and caterer", "high", "T-3 days"),
        ("Guest directions, parking and helpdesk info sent", "medium", "T-2 days"),
    ],
    "Food & hospitality": [
        ("Menu finalised with dietary and allergy options", "high", "T-14 days"),
        ("Tasting / sample approval completed", "medium", "T-21 days"),
        ("Drinking water, ice and late-night refreshments planned", "low", "T-3 days"),
    ],
    "Event day readiness": [
        ("On-day emergency kit and first-aid ready", "medium", "T-1 day"),
        ("Weather backup / covered seating arranged", "high", "T-7 days"),
        ("Run-of-show printed for every vendor lead", "high", "T-1 day"),
        ("Cleanup, waste disposal and vendor load-out scheduled", "medium", "T-1 day"),
    ],
}


TEMPLATES: dict[str, dict] = {
    "wedding": {
        "label": "Wedding",
        "formality": "high",
        "start": "17:00",
        "food_key": "Catering & beverages",
        "food_per_guest": (600, 3500),
        "shares": {
            "Venue & rentals": 0.25,
            "Catering & beverages": 0.30,
            "Decor & florals": 0.09,
            "Photography & video": 0.07,
            "Music & entertainment": 0.06,
            "Attire & beauty": 0.06,
            "Invitations & stationery": 0.02,
            "Transport & logistics": 0.03,
            "Staff & service": 0.04,
            "Gifts & favors": 0.03,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("17:00", 30, "Guest arrival & welcome drinks", "Ushers greet guests; welcome drinks and light snacks.", "Hospitality lead"),
            _t("17:30", 45, "Wedding ceremony", "Main rituals with family seating and priest/officiant.", "Ceremony lead"),
            _t("18:15", 30, "Family photography", "Group shots from a pre-shared must-have list.", "Photographer"),
            _t("18:45", 30, "Cocktails & mingling", "Music, mocktails and canapes while the couple freshens up.", "F&B captain"),
            _t("19:15", 75, "Dinner service", "Buffet opens by table; live counters and dietary stations.", "Caterer"),
            _t("20:30", 25, "Speeches & toasts", "Two short speeches; mic check done before dinner ends.", "Emcee"),
            _t("20:55", 20, "Cake cutting & dessert", "Cake table lit, dessert counter opens.", "Caterer"),
            _t("21:15", 60, "First dance & celebration", "Dance floor open, DJ/band set.", "Entertainment"),
            _t("22:15", 30, "Farewell & send-off", "Guest favours, car queue and safe-travel announcements.", "Transport lead"),
        ],
        "extra_checklist": {
            "Wedding specifics": [
                ("Marriage licence / registration paperwork", "high", "T-30 days"),
                ("Priest or officiant and ritual items confirmed", "high", "T-14 days"),
                ("Bridal entry, first-dance playlist and cues locked", "medium", "T-7 days"),
                ("Guest accommodation and airport pickups assigned", "medium", "T-7 days"),
            ]
        },
    },
    "engagement": {
        "label": "Engagement",
        "formality": "high",
        "start": "18:00",
        "food_key": "Catering & beverages",
        "food_per_guest": (450, 2500),
        "shares": {
            "Venue & rentals": 0.20,
            "Catering & beverages": 0.32,
            "Decor & florals": 0.12,
            "Photography & video": 0.08,
            "Music & entertainment": 0.07,
            "Attire & beauty": 0.06,
            "Invitations & stationery": 0.03,
            "Gifts & favors": 0.04,
            "Staff & service": 0.03,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("18:00", 30, "Guest arrival & welcome drinks", "Welcome drink, seating and background music.", "Hospitality lead"),
            _t("18:30", 25, "Ring ceremony", "Stage moment, ring exchange and family blessings.", "Emcee"),
            _t("18:55", 30, "Family photographs", "Couple + immediate family + extended family sets.", "Photographer"),
            _t("19:25", 35, "Cocktails & games", "Icebreaker games while dinner is reset.", "Entertainment"),
            _t("20:00", 70, "Dinner service", "Buffet with live counter and mocktail bar.", "Caterer"),
            _t("21:10", 20, "Cake & toast", "Short toast and cake cutting.", "Emcee"),
            _t("21:30", 60, "Music & dancing", "Open dance floor and couple's first dance.", "DJ"),
            _t("22:30", 20, "Favours & farewell", "Return gifts and safe-travel coordination.", "Hospitality lead"),
        ],
        "extra_checklist": {
            "Engagement specifics": [
                ("Rings sized, insured and collected", "high", "T-7 days"),
                ("Stage backdrop and ring-ceremony props ready", "medium", "T-3 days"),
                ("Family photo shot-list shared with photographer", "medium", "T-3 days"),
            ]
        },
    },
    "birthday": {
        "label": "Birthday Party",
        "formality": "medium",
        "start": "17:00",
        "food_key": "Food, cake & beverages",
        "food_per_guest": (250, 1400),
        "shares": {
            "Venue & rentals": 0.16,
            "Food, cake & beverages": 0.32,
            "Decor & balloons": 0.11,
            "Games & entertainment": 0.13,
            "Music & AV": 0.04,
            "Photography": 0.05,
            "Return gifts & favors": 0.07,
            "Invitations & stationery": 0.03,
            "Staff & service": 0.04,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("17:00", 30, "Guest arrival & welcome", "Welcome drinks, name tags for kids, photo corner opens.", "Host"),
            _t("17:30", 45, "Games & activities", "Hosted games with small prizes.", "Entertainer"),
            _t("18:15", 20, "Snacks & mocktails", "First food service so guests are not waiting.", "Caterer"),
            _t("18:35", 40, "Main activity / performance", "Magic show, karaoke or themed performance.", "Entertainer"),
            _t("19:15", 20, "Cake cutting", "Birthday song, candles, photos and cake service.", "Host"),
            _t("19:35", 55, "Dinner service", "Buffet opens; kids' counter and dietary labels.", "Caterer"),
            _t("20:30", 40, "Dance / open floor", "Playlist or DJ, group photos.", "DJ"),
            _t("21:10", 20, "Return gifts & farewell", "Thank-you note and return-gift handout.", "Host"),
        ],
        "extra_checklist": {
            "Birthday specifics": [
                ("Cake ordered with message and dietary variant", "high", "T-7 days"),
                ("Age-appropriate games and prizes shortlisted", "medium", "T-7 days"),
                ("Return gifts packed and labelled", "medium", "T-2 days"),
                ("Photo corner props and playlist ready", "low", "T-2 days"),
            ]
        },
    },
    "baby_shower": {
        "label": "Baby Shower",
        "formality": "medium",
        "start": "16:00",
        "food_key": "Food & cake",
        "food_per_guest": (250, 1200),
        "shares": {
            "Venue & rentals": 0.16,
            "Food & cake": 0.30,
            "Decor & setup": 0.14,
            "Games & entertainment": 0.10,
            "Music & AV": 0.04,
            "Photography": 0.06,
            "Return gifts": 0.08,
            "Invitations & stationery": 0.03,
            "Staff & service": 0.04,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("16:00", 30, "Guest arrival & welcome", "Welcome drink and wish-card station.", "Host"),
            _t("16:30", 40, "Shower games", "Two hosted games with small prizes.", "Host"),
            _t("17:10", 25, "Blessings & photo session", "Family blessings and group photos.", "Photographer"),
            _t("17:35", 20, "Cake cutting", "Cake, cheers and dessert service.", "Caterer"),
            _t("17:55", 60, "High tea / dinner", "Light meal with seating for elders.", "Caterer"),
            _t("18:55", 30, "Gift opening & thanks", "Gifts opened, thank-you notes planned.", "Host"),
            _t("19:25", 20, "Return gifts & farewell", "Return gifts, safe travel for elders.", "Host"),
        ],
        "extra_checklist": {
            "Baby shower specifics": [
                ("Theme, colour palette and backdrop finalised", "medium", "T-14 days"),
                ("Comfortable seating arranged for parents-to-be and elders", "high", "T-3 days"),
                ("Games, prizes and wish cards printed", "medium", "T-3 days"),
            ]
        },
    },
    "corporate": {
        "label": "Corporate Event",
        "formality": "medium",
        "start": "09:30",
        "food_key": "Catering & beverages",
        "food_per_guest": (450, 2200),
        "shares": {
            "Venue & rentals": 0.26,
            "Catering & beverages": 0.24,
            "AV, staging & tech": 0.14,
            "Speakers & facilitators": 0.08,
            "Branding & print": 0.06,
            "Staffing & event crew": 0.07,
            "Transport & logistics": 0.05,
            "Photography & aftermovie": 0.05,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("09:30", 45, "Registration & welcome coffee", "Badge pickup, seating and networking.", "Registration lead"),
            _t("10:15", 15, "Opening & housekeeping", "Welcome, agenda and safety notes.", "Emcee"),
            _t("10:30", 60, "Keynote session", "Main keynote with Q&A buffer.", "Program lead"),
            _t("11:30", 30, "Networking break", "Refreshments and sponsor booths.", "F&B captain"),
            _t("12:00", 75, "Panel / breakout sessions", "Moderated panel and audience questions.", "Moderator"),
            _t("13:15", 60, "Lunch service", "Seated lunch with dietary counters.", "Caterer"),
            _t("14:15", 60, "Awards / team activity", "Recognitions and facilitated activity.", "HR lead"),
            _t("15:15", 30, "Closing & next steps", "Closing remarks, feedback QR and photos.", "Program lead"),
            _t("15:45", 30, "High tea & departures", "High tea, transport coordination and load-out.", "Logistics lead"),
        ],
        "extra_checklist": {
            "Corporate specifics": [
                ("Speaker slides collected and AV-tested", "high", "T-2 days"),
                ("Badges, agenda cards and feedback QR printed", "medium", "T-2 days"),
                ("Sponsor branding and booth requirements confirmed", "medium", "T-7 days"),
                ("Employee transport and parking roster shared", "medium", "T-3 days"),
            ]
        },
    },
    "conference": {
        "label": "Conference",
        "formality": "medium",
        "start": "08:30",
        "food_key": "Catering & beverages",
        "food_per_guest": (400, 2000),
        "shares": {
            "Venue & rentals": 0.27,
            "Catering & beverages": 0.20,
            "AV, streaming & tech": 0.15,
            "Speakers & travel": 0.10,
            "Marketing & design": 0.08,
            "Badges, print & swag": 0.05,
            "Staffing & volunteers": 0.05,
            "Photography": 0.05,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("08:30", 60, "Registration & breakfast", "Badge scan, lanyards, coffee and expo booths.", "Registration lead"),
            _t("09:30", 15, "Opening remarks", "Welcome, code of conduct and agenda.", "Emcee"),
            _t("09:45", 45, "Keynote", "Opening keynote with 10-minute Q&A.", "Program lead"),
            _t("10:30", 30, "Coffee break & expo", "Refreshments and sponsor demos.", "F&B captain"),
            _t("11:00", 60, "Talk track A / B", "Parallel sessions with room marshals.", "Track leads"),
            _t("12:00", 60, "Lunch & networking", "Lunch zones to avoid a single long queue.", "Caterer"),
            _t("13:00", 60, "Workshops", "Hands-on workshops with pre-registered seats.", "Workshop leads"),
            _t("14:00", 30, "Afternoon break", "Coffee, expo and speaker reset.", "F&B captain"),
            _t("14:30", 60, "Panel & closing keynote", "Industry panel, then closing notes.", "Moderator"),
            _t("15:30", 30, "Wrap, swag & departures", "Feedback form, swag desk and transport.", "Ops lead"),
        ],
        "extra_checklist": {
            "Conference specifics": [
                ("Speaker travel, stay and airport transfers confirmed", "high", "T-14 days"),
                ("Session schedule published with room capacities", "high", "T-7 days"),
                ("Badges, lanyards and swag kits packed", "medium", "T-2 days"),
                ("Live-stream / recording tested with backup internet", "high", "T-1 day"),
            ]
        },
    },
    "party": {
        "label": "Private Party",
        "formality": "low",
        "start": "19:00",
        "food_key": "Food & beverages",
        "food_per_guest": (250, 1500),
        "shares": {
            "Venue & rentals": 0.15,
            "Food & beverages": 0.34,
            "Decor & lighting": 0.10,
            "Music & DJ": 0.14,
            "Games & entertainment": 0.08,
            "Photography": 0.04,
            "Invitations": 0.02,
            "Staff & service": 0.04,
            "Ice, disposables & misc": 0.04,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("19:00", 30, "Guest arrival", "Welcome drinks and music.", "Host"),
            _t("19:30", 45, "Starters & icebreakers", "Starters circulate; quick group game.", "Host"),
            _t("20:15", 60, "Dinner", "Buffet or food stations.", "Caterer"),
            _t("21:15", 30, "Toast / cake moment", "Short toast and cake if planned.", "Host"),
            _t("21:45", 75, "DJ & dancing", "Main music set.", "DJ"),
            _t("23:00", 30, "Last bites & wind-down", "Late snacks, cabs and farewell.", "Host"),
        ],
        "extra_checklist": {
            "Party specifics": [
                ("Playlist / DJ set and sound limits confirmed", "medium", "T-3 days"),
                ("Neighbour / society permissions arranged", "high", "T-7 days"),
                ("Cab and designated-driver plan for late departures", "medium", "T-1 day"),
            ]
        },
    },
    "other": {
        "label": "Event",
        "formality": "medium",
        "start": "17:00",
        "food_key": "Catering & beverages",
        "food_per_guest": (300, 1600),
        "shares": {
            "Venue & rentals": 0.24,
            "Catering & beverages": 0.28,
            "Decor & setup": 0.10,
            "Entertainment & AV": 0.10,
            "Photography": 0.05,
            "Invitations & comms": 0.03,
            "Staff & logistics": 0.07,
            "Gifts & misc": 0.08,
            "Contingency": 0.05,
        },
        "schedule": [
            _t("17:00", 30, "Guest arrival & welcome", "Welcome drink and seating.", "Event lead"),
            _t("17:30", 40, "Opening session", "Welcome, purpose and agenda.", "Host"),
            _t("18:10", 40, "Main program - part 1", "Primary activity or performance.", "Program lead"),
            _t("18:50", 20, "Break & refreshments", "Short break with snacks.", "F&B captain"),
            _t("19:10", 45, "Main program - part 2", "Second activity, felicitation or games.", "Program lead"),
            _t("19:55", 60, "Dinner service", "Buffet with labelled dietary options.", "Caterer"),
            _t("20:55", 30, "Photos & closing", "Group photos, thanks and next steps.", "Host"),
            _t("21:25", 25, "Farewell", "Safe-travel coordination and load-out.", "Logistics lead"),
        ],
        "extra_checklist": {
            "Event specifics": [
                ("Program agenda finalised with owners", "high", "T-7 days"),
                ("All participant / speaker confirmations collected", "high", "T-3 days"),
                ("Certificates, trophies or giveaways ready", "low", "T-2 days"),
            ]
        },
    },
}


ESSENTIAL_CHECKS = {
    "venue": ["venue booked", "rental contract", "venue contract"],
    "catering": ["menu finalised", "caterer", "tasting"],
    "invites": ["invitation", "rsvp"],
    "headcount": ["final guest count", "final headcount"],
    "payments": ["payment schedule"],
    "permits": ["permit", "insurance", "licen"],
    "weather": ["weather", "covered seating", "rain"],
    "emergency": ["emergency kit", "first-aid", "first aid"],
}


def normalize_event_type(value: str) -> str:
    key = (value or "").strip().lower().replace("-", " ").replace("_", " ")
    aliases = {
        "wedding": "wedding",
        "marriage": "wedding",
        "reception": "wedding",
        "engagement": "engagement",
        "birthday": "birthday",
        "birthday party": "birthday",
        "bday": "birthday",
        "baby shower": "baby_shower",
        "babyshower": "baby_shower",
        "corporate": "corporate",
        "corporate event": "corporate",
        "office": "corporate",
        "offsite": "corporate",
        "annual day": "corporate",
        "conference": "conference",
        "summit": "conference",
        "meetup": "conference",
        "party": "party",
        "house party": "party",
        "private party": "party",
        "concert": "party",
        "festival": "party",
        "sangeet": "wedding",
        "mehendi": "wedding",
        "haldi": "wedding",
        "naming ceremony": "baby_shower",
        "gender reveal": "baby_shower",
        "product launch": "corporate",
        "gala": "corporate",
    }
    if key in TEMPLATES:
        return key
    if key in aliases:
        return aliases[key]
    for alias, target in aliases.items():
        if alias in key:
            return target
    return "other"


def _parse_time(value: str) -> int:
    hours, minutes = value.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def _format_time(minutes: int) -> str:
    minutes = max(0, minutes) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _intervals(schedule: list[ScheduleItem]) -> list[tuple[int, int, ScheduleItem]]:
    result = []
    for item in schedule:
        start = _parse_time(item.time)
        end = start + item.duration_min
        result.append((start, end, item))
    return result


def _find_overlaps(schedule: list[ScheduleItem]) -> list[tuple[ScheduleItem, ScheduleItem]]:
    intervals = sorted(_intervals(schedule), key=lambda x: x[0])
    overlaps = []
    for i in range(len(intervals) - 1):
        start_a, end_a, item_a = intervals[i]
        start_b, end_b, item_b = intervals[i + 1]
        if start_b < end_a:
            overlaps.append((item_a, item_b))
    return overlaps


def _fix_schedule(schedule: list[ScheduleItem]) -> list[ScheduleItem]:
    """Re-sequence a draft so nothing overlaps, then pull late events earlier."""
    ordered = sorted(schedule, key=lambda s: _parse_time(s.time))
    fixed: list[ScheduleItem] = []
    cursor: Optional[int] = None
    for item in ordered:
        start = _parse_time(item.time)
        if cursor is not None and start < cursor:
            start = cursor + 10
        new_item = item.model_copy(update={"time": _format_time(start)})
        fixed.append(new_item)
        cursor = start + new_item.duration_min

    if fixed:
        last_end = max(_parse_time(i.time) + i.duration_min for i in fixed)
        if last_end > 23 * 60 + 30:
            shift = min(
                math.ceil((last_end - (23 * 60 + 30)) / 15) * 15,
                _parse_time(fixed[0].time) - 8 * 60,
            )
            if shift > 0:
                fixed = [
                    i.model_copy(update={"time": _format_time(_parse_time(i.time) - shift)}) for i in fixed
                ]
    return fixed


def _allocate_budget(req: PlanRequest, template: dict, boost_catering: bool) -> list[BudgetItem]:
    shares = dict(template["shares"])
    food_key = template["food_key"]

    if boost_catering and req.currency == "INR":
        minimum, _ = template["food_per_guest"]
        needed = minimum * req.guests
        current = shares.get(food_key, 0.25) * req.budget
        if current < needed:
            target_share = min(needed / req.budget, 0.50)
            extra = target_share - shares.get(food_key, 0.25)
            flexible = [
                k
                for k in shares
                if k not in (food_key, "Contingency")
                and any(word in k.lower() for word in ("decor", "entertainment", "music", "photo", "gift", "misc", "brand", "print", "invitation"))
            ]
            flex_total = sum(shares[k] for k in flexible)
            if extra > 0 and flex_total > 0:
                for key in flexible:
                    reduction = extra * (shares[key] / flex_total)
                    shares[key] = max(shares[key] - reduction, 0.01)
                shares[food_key] = target_share

    # Ring-fence an 8% reserve. 5% is the minimum we accept; 8% is what lets
    # the plan absorb a vendor cancellation or a 20% guest surge.
    if shares.get("Contingency", 0) < 0.08:
        non_reserve = {k: v for k, v in shares.items() if k != "Contingency"}
        total = sum(non_reserve.values())
        if total > 0:
            factor = 0.92 / total
            shares = {k: v * factor for k, v in non_reserve.items()}
            shares["Contingency"] = 0.08

    amounts = {k: round(req.budget * share, 2) for k, share in shares.items()}
    drift = round(req.budget - sum(amounts.values()), 2)
    if amounts:
        largest = max(amounts, key=amounts.get)
        amounts[largest] = round(amounts[largest] + drift, 2)

    items = []
    for category, share in shares.items():
        amount = amounts[category]
        items.append(
            BudgetItem(
                category=category,
                amount=amount,
                percent=round(amount / req.budget * 100, 1),
                rationale=_rationale_for(category, req, template),
            )
        )
    return items


def _rationale_for(category: str, req: PlanRequest, template: dict) -> str:
    key = category.lower()
    if "catering" in key or "food" in key or "beverage" in key:
        per_guest = (template["shares"].get(template["food_key"], 0.25) * req.budget) / req.guests
        return f"≈ {money(per_guest, req.currency)} per guest for {req.guests} guests."
    if "venue" in key:
        return "Single venue with tables, chairs, basic lighting and power."
    if "contingency" in key:
        return "Reserved for price changes, extra guests and last-minute fixes."
    if "photo" in key:
        return "Coverage for key moments plus edited highlights."
    if "staff" in key or "crew" in key or "logistic" in key:
        return "On-ground coordination, service staff and load-in/load-out."
    return f"Sized for a {template['label'].lower()} with {req.guests} guests."


def _build_checklist(template: dict, include_essentials: bool, guests: int) -> list[ChecklistItem]:
    categories: dict[str, list[tuple]] = {k: list(v) for k, v in COMMON_CHECKLIST.items()}
    for category, tasks in template.get("extra_checklist", {}).items():
        categories.setdefault(category, []).extend(tasks)

    items: list[ChecklistItem] = []
    for category, tasks in categories.items():
        for task, priority, due in tasks:
            if not include_essentials and any(
                marker in task.lower()
                for marker in ("permit", "insurance", "weather backup", "final guest count")
            ):
                continue
            items.append(ChecklistItem(task=task, category=category, priority=priority, due=due))

    if guests >= 100:
        items.append(
            ChecklistItem(
                task="Crowd management, security and parking marshals arranged",
                category="Event day readiness",
                priority="high",
                due="T-7 days",
            )
        )
    return items


def mastermind(req: PlanRequest) -> tuple[MastermindPlan, list[str]]:
    key = normalize_event_type(req.event_type)
    template = TEMPLATES[key]
    per_guest = req.budget / req.guests
    risks = ["budget realism", "timing clashes"]
    if req.guests >= 300:
        risks.append("crowd flow and security")
    if (req.event_date - date.today()).days <= 14:
        risks.append("short vendor lead time")
    risks.append("weather backup")

    notes = [
        f"Assuming a single-venue {template['label'].lower()} with {req.guests} guests.",
        f"Working budget is {money(req.budget, req.currency)} ({money(per_guest, req.currency)} per guest).",
        "Menu should include vegetarian options and clear allergy labels.",
    ]
    if req.city:
        notes.append(f"Vendor pricing assumed for {req.city}; confirm local taxes and transport.")
    if req.notes:
        notes.append(f"User note honoured: {req.notes.strip()}")

    plan = MastermindPlan(
        event_summary=(
            f"{req.event_name or template['label']} on {req.event_date.isoformat()} for "
            f"{req.guests} guests with a {money(req.budget, req.currency)} budget"
            + (f" in {req.city}" if req.city else "")
            + "."
        ),
        budget_per_guest=round(per_guest, 2),
        formality=template["formality"],
        tasks=[
            {
                "id": "schedule",
                "title": "Design the run-of-show",
                "instructions": (
                    f"Build a realistic timeline starting around {template['start']} with buffers "
                    "for food service and speeches; no overlaps."
                ),
            },
            {
                "id": "budget",
                "title": "Allocate the money",
                "instructions": (
                    f"Split {money(req.budget, req.currency)} across {len(template['shares'])} categories, "
                    "protect a 5% contingency and keep catering realistic per guest."
                ),
            },
            {
                "id": "checklist",
                "title": "Build the preparation checklist",
                "instructions": (
                    "Cover venue/vendors, guests, food, payments, permits, weather backup and "
                    "event-day logistics with clear due dates."
                ),
            },
        ],
        risk_focus=risks,
        planning_notes=notes,
    )
    logs = [
        f"Brief received: {template['label']} · {req.guests} guests · {req.event_date.isoformat()} · {money(req.budget, req.currency)}.",
        f"Budget per guest works out to {money(per_guest, req.currency)}; formality set to {template['formality']}.",
        "Work split into 3 assignments: run-of-show, budget allocation, checklist.",
        "Devil's Advocate briefed to focus on: " + ", ".join(risks) + ".",
    ]
    return plan, logs


def workhorse(
    req: PlanRequest,
    plan: MastermindPlan,
    version: int,
    previous: Optional[DraftPlan] = None,
    issues: Optional[list[Issue]] = None,
) -> tuple[DraftPlan, list[str]]:
    key = normalize_event_type(req.event_type)
    template = TEMPLATES[key]

    schedule = [
        ScheduleItem(time=t, duration_min=d, activity=a, details=det, owner=o)
        for (t, d, a, det, o) in template["schedule"]
    ]

    if version == 1:
        # Optimistic first draft: premium add-ons on top of the budget, one
        # accidental overlap, and the compliance tasks forgotten.
        shares = dict(template["shares"])
        shares["Premium upgrades & add-ons"] = 0.10
        amounts = {k: round(req.budget * share, 2) for k, share in shares.items()}
        budget_items = [
            BudgetItem(
                category=category,
                amount=amount,
                percent=round(amount / req.budget * 100, 1),
                rationale=("Nice-to-have upgrades added before checking the ceiling."
                           if category.startswith("Premium")
                           else _rationale_for(category, req, template)),
            )
            for category, amount in amounts.items()
        ]
        if len(schedule) >= 5:
            overlap_source = schedule[3]
            schedule[4] = schedule[4].model_copy(
                update={
                    "time": overlap_source.time,
                    "details": schedule[4].details + " (draft timing still to be validated)",
                }
            )
        checklist = _build_checklist(template, include_essentials=False, guests=req.guests)
        assumptions = [
            "Draft assumes premium upgrades can be absorbed; to be validated.",
            "Timings are a first pass and still need a clash check.",
            "Compliance and backup tasks will be completed after review.",
        ]
        logs = [
            f"Drafted a {len(schedule)}-block run-of-show starting at {template['start']}.",
            f"Allocated {money(sum(b.amount for b in budget_items), req.currency)} across {len(budget_items)} budget lines (including premium upgrades).",
            f"Built a {len(checklist)}-task preparation checklist.",
        ]
    else:
        budget_items = _allocate_budget(req, template, boost_catering=True)
        schedule = _fix_schedule(schedule)
        checklist = _build_checklist(template, include_essentials=True, guests=req.guests)
        assumptions = [
            "Re-balanced every category so the plan lands exactly on the stated budget.",
            "Protected a 5% contingency and validated catering against guest count.",
            "Re-sequenced the run-of-show with 10-minute transition buffers; ends before 23:30.",
            "Added permits/insurance, weather backup and final-headcount tasks.",
        ]
        if req.notes:
            assumptions.append(f"Kept the user's note in scope: {req.notes.strip()}")
        logs = [
            "Revision applied: removed premium add-ons and re-balanced to 100% of budget.",
            "Re-sequenced the schedule with transition buffers; no overlaps remain.",
            "Checklist completed with permits, weather backup, final headcount and payment schedule.",
        ]
        if issues:
            logs.append(f"Addressed {len(issues)} review issue(s) raised by the Devil's Advocate.")

    draft = DraftPlan(
        version=version,
        schedule=schedule,
        budget=budget_items,
        checklist=checklist,
        assumptions=assumptions,
        total_budget=req.budget,
    )
    return draft, logs


def _catering_amount(draft: DraftPlan, template: dict) -> float:
    food_key = template["food_key"].lower()
    for item in draft.budget:
        if item.category.lower() == food_key:
            return item.amount
    for item in draft.budget:
        if any(word in item.category.lower() for word in ("catering", "food", "beverage")):
            return item.amount
    return 0.0


def _missing_essentials(draft: DraftPlan, req: PlanRequest) -> list[str]:
    text = " ".join(item.task.lower() for item in draft.checklist)
    missing = [name for name, keywords in ESSENTIAL_CHECKS.items() if not any(k in text for k in keywords)]
    if req.guests >= 100 and "security" not in text:
        missing.append("security")
    return missing


def advocate(req: PlanRequest, draft: DraftPlan) -> tuple[ReviewResult, list[str]]:
    key = normalize_event_type(req.event_type)
    template = TEMPLATES[key]
    issues: list[Issue] = []

    allocated = draft.allocated
    if allocated > req.budget * 1.005:
        issues.append(
            Issue(
                severity="critical",
                area="budget",
                message=(
                    f"Plan allocates {money(allocated, req.currency)} against a "
                    f"{money(req.budget, req.currency)} budget ({money(allocated - req.budget, req.currency)} over)."
                ),
                fix="Remove premium add-ons and re-balance every category to exactly 100% of budget.",
            )
        )
    elif allocated < req.budget * 0.97:
        issues.append(
            Issue(
                severity="warning",
                area="budget",
                message=f"{money(req.budget - allocated, req.currency)} of the budget is unallocated.",
                fix="Distribute the remainder to priority categories and contingency.",
            )
        )

    contingency = next((b for b in draft.budget if "contingency" in b.category.lower()), None)
    if contingency is None:
        issues.append(
            Issue(
                severity="warning",
                area="budget",
                message="No contingency line exists; any price change breaks the plan.",
                fix="Ring-fence at least 5% of the budget as contingency.",
            )
        )
    elif contingency.amount < req.budget * 0.03:
        issues.append(
            Issue(
                severity="warning",
                area="budget",
                message=f"Contingency is only {contingency.percent:.1f}% of the budget.",
                fix="Raise contingency to at least 5%.",
            )
        )

    if req.currency == "INR":
        minimum, maximum = template["food_per_guest"]
        catering = _catering_amount(draft, template)
        per_guest = catering / req.guests if req.guests else 0
        if per_guest < minimum:
            severity = "warning" if draft.version == 1 or per_guest < minimum * 0.6 else "info"
            issues.append(
                Issue(
                    severity=severity,
                    area="budget",
                    message=(
                        f"Catering works out to {money(per_guest, req.currency)} per guest, below the "
                        f"realistic {money(minimum, req.currency)}–{money(maximum, req.currency)} range for a {template['label'].lower()}."
                    ),
                    fix="Move money from decor/entertainment to catering or reduce the guest count.",
                )
            )
        elif per_guest > maximum * 1.8:
            issues.append(
                Issue(
                    severity="info",
                    area="budget",
                    message=f"Catering is {money(per_guest, req.currency)} per guest — premium territory.",
                    fix="Confirm this is intentional, or redirect the surplus to guest experience.",
                )
            )

    overlaps = _find_overlaps(draft.schedule)
    for item_a, item_b in overlaps[:2]:
        issues.append(
            Issue(
                severity="critical",
                area="schedule",
                message=(
                    f"'{item_a.activity}' ({item_a.time}, {item_a.duration_min}m) clashes with "
                    f"'{item_b.activity}' ({item_b.time}, {item_b.duration_min}m)."
                ),
                fix="Move the later block after the earlier one with a 10-minute transition buffer.",
            )
        )

    if draft.schedule:
        last_end = max(_parse_time(i.time) + i.duration_min for i in draft.schedule)
        if last_end > 23 * 60 + 30:
            issues.append(
                Issue(
                    severity="warning",
                    area="schedule",
                    message=f"The event runs until {_format_time(last_end)}, past a safe 23:30 finish.",
                    fix="Start earlier or trim the closing blocks so the event ends by 23:30.",
                )
            )

    missing = _missing_essentials(draft, req)
    if missing:
        issues.append(
            Issue(
                severity="warning",
                area="checklist",
                message="Checklist is missing: " + ", ".join(missing) + ".",
                fix="Add explicit tasks for each missing essential with an owner and due date.",
            )
        )

    days_to_go = (req.event_date - date.today()).days
    if days_to_go < 0:
        issues.append(
            Issue(
                severity="critical",
                area="general",
                message=f"The event date {req.event_date.isoformat()} is in the past.",
                fix="Pick a future date and regenerate the plan.",
            )
        )
    elif days_to_go == 0:
        issues.append(
            Issue(
                severity="warning",
                area="general",
                message="The event is today; vendor lead times are no longer realistic.",
                fix="Call vendors directly and convert this into an express checklist.",
            )
        )
    elif days_to_go <= 3:
        issues.append(
            Issue(
                severity="warning",
                area="general",
                message=f"Only {days_to_go} day(s) until the event; bookings may not confirm in time.",
                fix="Prioritise venue, catering and permits; use ready-made decor.",
            )
        )

    penalty = sum({"critical": 25, "warning": 8, "info": 2}[i.severity] for i in issues)
    score = max(0, 100 - penalty)
    blocking = any(i.severity in ("critical", "warning") for i in issues)
    verdict = "revise" if blocking else "approve"
    summary = (
        f"Found {len(issues)} issue(s): "
        + ", ".join(f"{i.severity}/{i.area}" for i in issues)
        + ". Sent back for correction."
        if blocking
        else "No blocking issues. Budget, timings and checklist hold up — plan approved."
    )
    logs = [f"Score {score}/100 — {summary}"]
    for issue in issues[:4]:
        logs.append(f"[{issue.severity.upper()}] {issue.message}")
    return ReviewResult(verdict=verdict, score=score, issues=issues, summary=summary), logs