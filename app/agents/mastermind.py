"""MASTERMIND - breaks the brief into steps and assigns them."""
from __future__ import annotations

from .. import rules
from ..models import MastermindPlan, PlanRequest
from .common import AgentContext, brief


async def run(ctx: AgentContext) -> tuple[MastermindPlan, str]:
    req = ctx.request
    await ctx.say("agent_start", "mastermind", "Mastermind is breaking the brief into steps…")

    if ctx.use_llm:
        try:
            data = await ctx.llm_json(
                "mastermind",
                f"EVENT BRIEF:\n{brief(req)}\n\nReturn the JSON plan now.",
                temperature=0.3,
            )
            data.setdefault("budget_per_guest", round(req.budget / req.guests, 2))
            plan = MastermindPlan(**data)
            logs = [
                f"Brief received: {req.event_type} · {req.guests} guests · {req.budget} {req.currency}.",
                plan.event_summary,
                "Work split into: " + ", ".join(t.get("title", t.get("id", "task")) for t in plan.tasks) + ".",
                "Risk focus: " + ", ".join(plan.risk_focus) + ".",
            ]
            for line in logs:
                await ctx.say("agent_log", "mastermind", line)
            await ctx.say("agent_done", "mastermind", plan.event_summary)
            return plan, ctx.model_for("mastermind")
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            await ctx.say("agent_log", "mastermind", f"⚠️ LLM unavailable ({str(exc)[:160]}). Using rule engine.")

    plan, logs = rules.mastermind(req)
    for line in logs:
        await ctx.say("agent_log", "mastermind", line)
    await ctx.say("agent_done", "mastermind", plan.event_summary)
    return plan, "rule-engine-v1"