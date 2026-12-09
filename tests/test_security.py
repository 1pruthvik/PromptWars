"""Security-focused API regression tests."""
from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def sample_payload():
    return {
        "event_type": "Wedding",
        "event_date": (date.today() + timedelta(days=30)).isoformat(),
        "budget": 500000,
        "guests": 200,
        "currency": "INR",
        "city": "Bengaluru",
        "event_name": "Security test",
        "notes": "Indoor event.",
    }


def test_browser_security_headers():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "camera=()" in response.headers["permissions-policy"]
    csp = response.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "object-src 'none'" in csp


def test_api_docs_are_exempt_from_frontend_csp():
    response = client.get("/docs")
    assert response.status_code == 200
    assert "content-security-policy" not in response.headers


def test_cors_is_limited_to_used_methods():
    response = client.options(
        "/api/plan",
        headers={
            "Origin": "https://example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_public_config_does_not_expose_credentials(offline_env):
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.text.lower()
    assert "token" not in body
    assert "api_key" not in body
    assert "authorization" not in body


def test_request_bounds_are_enforced(offline_env):
    invalid_payloads = []

    payload = sample_payload()
    payload["budget"] = 1_000_000_001
    invalid_payloads.append(payload)

    payload = sample_payload()
    payload["guests"] = 100_001
    invalid_payloads.append(payload)

    payload = sample_payload()
    payload["notes"] = "x" * 601
    invalid_payloads.append(payload)

    payload = sample_payload()
    payload["event_name"] = "x" * 81
    invalid_payloads.append(payload)

    payload = sample_payload()
    payload["city"] = "x" * 81
    invalid_payloads.append(payload)

    payload = sample_payload()
    payload["currency"] = "TOOLONG99"
    invalid_payloads.append(payload)

    for payload in invalid_payloads:
        assert client.post("/api/plan", json=payload).status_code == 422