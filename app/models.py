"""Pydantic schemas shared across the agent pipeline and the API."""
from __future__ import annotations

import re
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field, field_validator


class PlanRequest(BaseModel):
    """Everything the user tells us about their event."""

    event_type: str = Field(default="Wedding", max_length=40)
    event_date: date
    budget: float = Field(gt=0, le=1_000_000_000)
    guests: int = Field(ge=1, le=100_000)
    currency: str = Field(default="INR", max_length=8)
    city: str = Field(default="", max_length=80)
    event_name: str = Field(default="", max_length=80)
    notes: str = Field(default="", max_length=600)

    @field_validator("event_type")
    @classmethod
    def _strip_type(cls, v: str) -> str:
        return v.strip() or "Wedding"

    @field_validator("currency")
    @classmethod
    def _upper_currency(cls, v: str) -> str:
        return (v or "INR").strip().upper()


class ScheduleItem(BaseModel):
    time: str = Field(description="24h start time, e.g. 18:30")
    duration_min: int = Field(ge=5, le=1440)
    activity: str
    details: str = ""
    owner: str = ""

    @field_validator("time")
    @classmethod
    def _valid_time(cls, v: str) -> str:
        match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", v or "")
        if not match:
            raise ValueError(f"invalid 24h time: {v!r}")
        hours, minutes = int(match.group(1)), int(match.group(2))
        if hours > 23 or minutes > 59:
            raise ValueError(f"invalid 24h time: {v!r}")
        return f"{hours:02d}:{minutes:02d}"


class BudgetItem(BaseModel):
    category: str
    amount: float = Field(ge=0)
    percent: float = Field(ge=0)
    rationale: str = ""


class ChecklistItem(BaseModel):
    task: str
    category: str = "General"
    priority: Literal["high", "medium", "low"] = "medium"
    due: str = ""


class DraftPlan(BaseModel):
    version: int = 1
    schedule: list[ScheduleItem] = []
    budget: list[BudgetItem] = []
    checklist: list[ChecklistItem] = []
    assumptions: list[str] = []
    total_budget: float = 0

    @computed_field
    @property
    def allocated(self) -> float:
        return round(sum(b.amount for b in self.budget), 2)


class Issue(BaseModel):
    severity: Literal["critical", "warning", "info"] = "warning"
    area: Literal["budget", "schedule", "checklist", "general"] = "general"
    message: str
    fix: str = ""


class ReviewResult(BaseModel):
    verdict: Literal["approve", "revise"] = "approve"
    score: int = 100
    issues: list[Issue] = []
    summary: str = ""


class MastermindPlan(BaseModel):
    event_summary: str
    budget_per_guest: float
    formality: str = "medium"
    tasks: list[dict] = []
    risk_focus: list[str] = []
    planning_notes: list[str] = []


class Check(BaseModel):
    """A deterministic, code-level verification result (not an LLM opinion)."""

    id: str
    label: str
    passed: bool
    severity: Literal["error", "warning"] = "error"
    detail: str = ""


class StressScenario(BaseModel):
    id: str
    title: str
    passed: bool
    detail: str
    mitigation: str = ""


class StressReport(BaseModel):
    resilience: int = 0
    scenarios: list[StressScenario] = []


class TranscriptEvent(BaseModel):
    type: str
    agent: Optional[str] = None
    text: Optional[str] = None
    data: Optional[dict] = None


class FinalPlan(BaseModel):
    request: PlanRequest
    provider: str
    engine: str
    models: dict[str, str]
    mastermind: MastermindPlan
    drafts: list[DraftPlan]
    reviews: list[ReviewResult]
    final: DraftPlan
    approved: bool
    final_score: int
    verified: bool = False
    checks: list[Check] = []
    stress: Optional[StressReport] = None
    transcript: list[TranscriptEvent]
    generated_at: str