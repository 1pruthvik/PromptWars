"""DEVIL'S ADVOCATE - reviews the plan and sends it back when it is unsafe."""
from __future__ import annotations

from .. import rules
from ..models import DraftPlan, ReviewResult
from .common import AgentContext, brief


def _enforce(review: ReviewResult) -> ReviewResult:
    """Never let an agreeable model approve a plan with critical/warning issues."""
    blocking = any(i.severity in ("critical", "warning") for i in review.issues)
    review.verdict = "revise" if blocking else "approve"
    penalty = sum({"critical": 25, "warning": 8, "info": 2}[i.severity] for i in review.issues)
    review.score = max(0, min(100, 100 - penalty))
    return review


async def run(ctx: AgentContext, draft: DraftPlan) -> tuple[ReviewResult, str]:
    await ctx.say("agent_start", "advocate", f"Devil's Advocate is stress-testing draft v{draft.version}…")

    if ctx.use_llm:
        try:
            data = await ctx.llm_json(
                "advocate",
                f"EVENT BRIEF:\n{brief(ctx.request)}\n\nDRAFT PLAN (v{draft.version}):\n"
                f"{draft.model_dump_json(indent=2)}\n\nReview it and return the JSON verdict now.",
                temperature=0.2,
            )
            review = _enforce(ReviewResult(**data))
            logs = [f"Score {review.score}/100 — {review.summary}"]
            logs += [f"[{i.severity.upper()}] {i.message}" for i in review.issues[:4]]
            for line in logs:
                await ctx.say("agent_log", "advocate", line)
            await ctx.say(
                "review",
                "advocate",
                review.summary,
                data={
                    "iteration": draft.version,
                    "verdict": review.verdict,
                    "score": review.score,
                    "issues": [i.model_dump() for i in review.issues],
                },
            )
            return review, ctx.model_for("advocate")
        except Exception as exc:  # noqa: BLE001
            await ctx.say("agent_log", "advocate", f"⚠️ LLM unavailable ({str(exc)[:160]}). Using rule engine.")

    review, logs = rules.advocate(ctx.request, draft)
    for line in logs:
        await ctx.say("agent_log", "advocate", line)
    await ctx.say(
        "review",
        "advocate",
        review.summary,
        data={
            "iteration": draft.version,
            "verdict": review.verdict,
            "score": review.score,
            "issues": [i.model_dump() for i in review.issues],
        },
    )
    return review, "rule-engine-v1"