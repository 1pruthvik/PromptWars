"""The Agent Trio orchestrator.

    Mastermind ──▶ Workhorse ──▶ Devil's Advocate
                       ▲              │
                       └── revise ────┘   (max N loops, then ship with notes)
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from ..checks import run_checks
from ..config import Settings
from ..models import FinalPlan, PlanRequest
from ..stress import stress_test
from . import advocate, mastermind, workhorse
from .common import AgentContext, EmitFn


async def run_pipeline(req: PlanRequest, settings: Settings, emit: EmitFn) -> FinalPlan:
    provider = settings.resolve_provider()
    ctx = AgentContext(settings=settings, request=req, emit=emit, provider=provider)
    pacing = 0.32 if provider == "offline" else 0.03

    original_say = ctx.say

    async def paced_say(event_type, agent=None, text=None, data=None):
        await original_say(event_type, agent, text, data)
        if event_type == "agent_log":
            await asyncio.sleep(pacing)

    ctx.say = paced_say  # type: ignore[assignment]

    await ctx.say(
        "run_start",
        data={
            "provider": provider,
            "engine": "llm" if provider != "offline" else "rules",
            "models": settings.public_config()["models"],
        },
    )

    models_used: dict[str, str] = {}
    mastermind_plan, models_used["mastermind"] = await mastermind.run(ctx)

    drafts = []
    reviews = []
    draft, models_used["workhorse"] = await workhorse.run(ctx, mastermind_plan, version=1)
    drafts.append(draft)

    review, models_used["advocate"] = await advocate.run(ctx, draft)
    reviews.append(review)

    revision = 1
    while review.verdict == "revise" and revision <= settings.max_revisions:
        revision += 1
        draft, models_used["workhorse"] = await workhorse.run(
            ctx, mastermind_plan, version=revision, previous=draft, issues=review.issues
        )
        drafts.append(draft)
        review, models_used["advocate"] = await advocate.run(ctx, draft)
        reviews.append(review)

    engines = set(models_used.values())
    engine = (
        "rules"
        if engines == {"rule-engine-v1"}
        else "llm"
        if "rule-engine-v1" not in engines
        else "hybrid"
    )

    checks = run_checks(req, drafts[-1])
    verified = all(check.passed for check in checks) and review.verdict == "approve"
    stress = stress_test(req, drafts[-1])

    final = FinalPlan(
        request=req,
        provider=provider,
        engine=engine,
        models=models_used,
        mastermind=mastermind_plan,
        drafts=drafts,
        reviews=reviews,
        final=drafts[-1],
        approved=review.verdict == "approve",
        final_score=review.score,
        verified=verified,
        checks=checks,
        stress=stress,
        transcript=ctx.transcript,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
    await ctx.say(
        "final",
        text=("Plan approved and ready to use." if final.approved else "Plan shipped with open notes."),
        data=final.model_dump(mode="json"),
    )
    return final