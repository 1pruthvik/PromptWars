"""Runtime configuration.

The app is deliberately zero-config: with no API keys it runs on the built-in
rule engine. Add a GitHub or Hugging Face token to put the three agents on
real, *different* LLMs.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(*names: str, default: str = "") -> str:
    for name in names:
        value = os.environ.get(name)
        if value and value.strip():
            return value.strip()
    return default


# Sensible defaults per provider. Every model can be overridden per agent.
PROVIDER_DEFAULTS = {
    "github": {
        "base_url": "https://models.github.ai/inference",
        "models": {
            "mastermind": "openai/gpt-4o",
            "workhorse": "meta/Llama-3.3-70B-Instruct",
            "advocate": "mistral-ai/Mistral-large-2411",
        },
    },
    "huggingface": {
        "base_url": "https://router.huggingface.co/v1",
        "models": {
            "mastermind": "meta-llama/Llama-3.3-70B-Instruct",
            "workhorse": "Qwen/Qwen2.5-72B-Instruct",
            "advocate": "mistralai/Mistral-Nemo-Instruct-2407",
        },
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "models": {
            "mastermind": "gpt-4o",
            "workhorse": "gpt-4o-mini",
            "advocate": "gpt-4o",
        },
    },
}


@dataclass
class Settings:
    provider: str = field(default_factory=lambda: _env("PROVIDER", default="auto").lower())
    github_token: str = field(default_factory=lambda: _env("GITHUB_TOKEN", "GH_TOKEN"))
    hf_token: str = field(
        default_factory=lambda: _env("HF_TOKEN", "HUGGINGFACE_API_KEY", "HUGGING_FACE_HUB_TOKEN")
    )
    openai_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    llm_timeout: float = field(default_factory=lambda: float(_env("LLM_TIMEOUT", default="75")))
    max_revisions: int = field(default_factory=lambda: int(_env("MAX_REVISIONS", default="2")))
    model_overrides: dict = field(
        default_factory=lambda: {
            "mastermind": _env("MASTERMIND_MODEL"),
            "workhorse": _env("WORKHORSE_MODEL"),
            "advocate": _env("ADVOCATE_MODEL"),
        }
    )

    def resolve_provider(self) -> str:
        """Return the provider actually in use (never raises)."""
        if self.provider in PROVIDER_DEFAULTS:
            return self.provider
        if self.provider == "offline":
            return "offline"
        # auto-detect, in order of preference
        if self.github_token:
            return "github"
        if self.hf_token:
            return "huggingface"
        if self.openai_key:
            return "openai"
        return "offline"

    def credentials(self, provider: str) -> tuple[str, str]:
        if provider == "github":
            return PROVIDER_DEFAULTS["github"]["base_url"], self.github_token
        if provider == "huggingface":
            return PROVIDER_DEFAULTS["huggingface"]["base_url"], self.hf_token
        if provider == "openai":
            return PROVIDER_DEFAULTS["openai"]["base_url"], self.openai_key
        return "", ""

    def model_for(self, agent: str) -> str:
        provider = self.resolve_provider()
        if provider == "offline":
            return "rule-engine-v1"
        override = self.model_overrides.get(agent)
        if override:
            return override
        return PROVIDER_DEFAULTS[provider]["models"][agent]

    def public_config(self) -> dict:
        provider = self.resolve_provider()
        return {
            "provider": provider,
            "engine": "llm" if provider != "offline" else "rules",
            "models": {a: self.model_for(a) for a in ("mastermind", "workhorse", "advocate")},
            "max_revisions": self.max_revisions,
        }


def get_settings() -> Settings:
    return Settings()