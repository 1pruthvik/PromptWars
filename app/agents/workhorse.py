"""WORKHORSE - builds (and rebuilds) the schedule, budget and checklist."""
from __future__ import annotations

from typing import Optional

from .. import rules
from ..models import DraftPlan, Issue, MastermindPlan
from .common import AgentContext, brief


async def run(
    ctx: AgentContext,
    plan: MastermindPlan,
    version: int,
    previous: Optional[DraftPlan] = None,
    issues: Optional[list[Issue]] = None,
) -> tuple[DraftPlan, str]:
    label = "drafting the plan" if version == 1 else f"revising the plan (v{version})"
    await ctx.say("agent_start", "workhorse", f"Workhorse is {label}…")

    if ctx.use_llm:
        try:
            prompt_parts = [
                f"EVENT BRIEF:\n{brief(ctx.request)}",
                f"MASTERMIND PLAN:\n{plan.model_dump_json(indent=2)}",
            ]
            if previous is not None:
                prompt_parts.append(f"PREVIOUS_DRAFT:\n{previous.model_dump_json(indent=2)}")
            if issues:
                prompt_parts.append(
                    "REVIEW_ISSUES (fix every one):\n"
                    + "\n".join(f"- [{i.severity}/{i.area}] {i.message} Fix: {i.fix}" for i in issues)
                )
            prompt_parts.append("Return the full JSON plan now.")
            data = await ctx.llm_json("workhorse", "\n\n".join(prompt_parts), temperature=0.45)
            data["version"] = version
            data["total_budget"] = ctx.request.budget
            draft = DraftPlan(**data)
            if not draft.schedule or not draft.budget or not draft.checklist:
                raise ValueError("model returned an incomplete plan")
            logs = [
                f"Drafted a {len(draft.schedule)}-block run-of-show.",
                f"Allocated {sum(b.amount for b in draft.budget):,.0f} {ctx.request.currency} across {len(draft.budget)} budget lines.",
                f"Built a {len(draft.checklist)}-task preparation checklist.",
            ]
            for line in logs:
                await ctx.say("agent_log", "workhorse", line)
            await ctx.say(
                "agent_done",
                "workhorse",
                f"v{version}: {len(draft.schedule)} schedule blocks, {len(draft.budget)} budget lines, {len(draft.checklist)} tasks.",
            )
            return draft, ctx.model_for("workhorse")
        except Exception as exc:  # noqa: BLE001
            await ctx.say("agent_log", "workhorse", f"⚠️ LLM unavailable ({str(exc)[:160]}). Using rule engine.")

    draft, logs = rules.workhorse(ctx.request, plan, version=version, previous=previous, issues=issues)
    for line in logs:
        await ctx.say("agent_log", "workhorse", line)
    await ctx.say(
        "agent_done",
        "workhorse",
        f"v{version}: {len(draft.schedule)} schedule blocks, {len(draft.budget)} budget lines, {len(draft.checklist)} tasks.",
    )
    return draft, "rule-engine-v1"