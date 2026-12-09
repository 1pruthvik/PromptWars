"""Shared plumbing for the three agents."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

from ..config import Settings
from ..llm import LLMError, chat_json, load_prompt
from ..models import PlanRequest, TranscriptEvent

EmitFn = Callable[[dict], Awaitable[None]]


@dataclass
class AgentContext:
    settings: Settings
    request: PlanRequest
    emit: EmitFn
    provider: str = "offline"
    transcript: list[TranscriptEvent] = field(default_factory=list)

    @property
    def use_llm(self) -> bool:
        return self.provider != "offline"

    def model_for(self, agent: str) -> str:
        return self.settings.model_for(agent)

    async def say(self, event_type: str, agent: str | None = None, text: str | None = None,
                  data: dict | None = None) -> None:
        event = TranscriptEvent(type=event_type, agent=agent, text=text, data=data)
        self.transcript.append(event)
        await self.emit(event.model_dump())

    async def llm_json(self, agent: str, user_prompt: str, temperature: float = 0.4) -> dict:
        base_url, api_key = self.settings.credentials(self.provider)
        return await chat_json(
            base_url=base_url,
            api_key=api_key,
            model=self.settings.model_for(agent),
            system=load_prompt(agent),
            user=user_prompt,
            temperature=temperature,
            timeout=self.settings.llm_timeout,
        )


def brief(req: PlanRequest) -> str:
    parts = [
        f"event_type: {req.event_type}",
        f"event_date: {req.event_date.isoformat()}",
        f"budget: {req.budget} {req.currency}",
        f"guests: {req.guests}",
    ]
    if req.city:
        parts.append(f"city: {req.city}")
    if req.event_name:
        parts.append(f"event_name: {req.event_name}")
    if req.notes:
        parts.append(f"notes: {req.notes}")
    return "\n".join(parts)


def fallback_notice(agent: str, exc: Exception) -> str:
    return (
        f"{agent} could not reach its LLM ({type(exc).__name__}). "
        "Switched to the built-in rule engine for this step."
    )


__all__ = ["AgentContext", "EmitFn", "LLMError", "brief", "fallback_notice"]
