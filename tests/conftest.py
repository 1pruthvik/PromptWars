import os

os.environ.setdefault("PROVIDER", "offline")

import pytest


@pytest.fixture
def offline_env(monkeypatch):
    monkeypatch.setenv("PROVIDER", "offline")
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    yield