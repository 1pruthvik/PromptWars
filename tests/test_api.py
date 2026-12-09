import json
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def sample_payload():
    return {
        "event_type": "Birthday Party",
        "event_date": (date.today() + timedelta(days=20)).isoformat(),
        "budget": 250000,
        "guests": 120,
        "currency": "INR",
        "city": "Pune",
        "event_name": "Test Birthday",
        "notes": "Kids and grandparents attending.",
    }


def test_health_and_config(offline_env):
    assert client.get("/api/health").json() == {"status": "ok", "service": "agent-trio"}
    config = client.get("/api/config").json()
    assert config["provider"] == "offline"
    assert set(config["models"]) == {"mastermind", "workhorse", "advocate"}
    assert client.get("/api/sample").status_code == 200


def test_sync_plan_endpoint(offline_env):
    response = client.post("/api/plan", json=sample_payload())
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["provider"] == "offline"
    assert data["approved"] is True
    assert data["final_score"] == 100
    assert len(data["drafts"]) == 2
    assert data["reviews"][0]["verdict"] == "revise"
    assert data["reviews"][-1]["verdict"] == "approve"
    assert data["final"]["allocated"] == 250000
    assert data["final"]["schedule"]
    assert data["final"]["checklist"]
    assert data["verified"] is True
    assert data["checks"] and all(check["passed"] for check in data["checks"])
    assert len(data["stress"]["scenarios"]) == 4
    assert 0 <= data["stress"]["resilience"] <= 100
    assert data["transcript"]


def test_validation_rejects_bad_input(offline_env):
    payload = sample_payload()
    payload["budget"] = -5
    assert client.post("/api/plan", json=payload).status_code == 422
    payload = sample_payload()
    del payload["event_date"]
    assert client.post("/api/plan", json=payload).status_code == 422


def test_sse_stream_emits_agent_events(offline_env):
    params = sample_payload()
    events = []
    with client.stream("GET", "/api/plan/stream", params=params) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))
    types = [event["type"] for event in events]
    assert types[0] == "run_start"
    assert "agent_start" in types
    assert "review" in types
    assert types[-1] == "final"
    final_event = events[-1]
    assert final_event["data"]["approved"] is True
    assert final_event["data"]["verified"] is True
    assert final_event["data"]["stress"]["resilience"] == 100
    assert final_event["data"]["final"]["allocated"] == params["budget"]