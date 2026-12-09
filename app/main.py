"""FastAPI entrypoint: REST + SSE API, static frontend, health checks."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, timedelta
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .agents.orchestrator import run_pipeline
from .config import get_settings
from .models import PlanRequest

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"
logger = logging.getLogger("agent_trio")

app = FastAPI(
    title="The Agent Trio — AI Event Planner",
    description=(
        "Three AI agents (Mastermind, Workhorse, Devil's Advocate) turn an event brief "
        "into a checked schedule, budget split and checklist."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Accept", "Content-Type"],
)


@app.middleware("http")
async def fresh_frontend_assets(request: Request, call_next):
    """Set safe browser headers and avoid stale frontend asset mixes."""
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.endswith((".js", ".css", ".html")):
        response.headers["Cache-Control"] = "no-cache, must-revalidate"

    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    # Swagger UI uses its own inline/CDN assets, so leave /docs unrestricted.
    if path not in {"/docs", "/redoc", "/openapi.json"}:
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'",
        )
    return response


def sample_request() -> dict:
    demo_date = date.today() + timedelta(days=45)
    return {
        "event_type": "Wedding",
        "event_date": demo_date.isoformat(),
        "budget": 1500000,
        "guests": 350,
        "currency": "INR",
        "city": "Bengaluru",
        "event_name": "Aarav & Diya's Wedding",
        "notes": "Evening outdoor wedding, vegetarian-friendly menu, grandparents need seating near the stage.",
    }


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "service": "agent-trio"}


@app.get("/api/config")
async def config() -> dict:
    return get_settings().public_config()


@app.get("/api/sample")
async def sample() -> dict:
    return sample_request()


@app.post("/api/plan")
async def create_plan(req: PlanRequest) -> JSONResponse:
    """Run the full agent pipeline synchronously and return the final plan."""

    async def _noop(_: dict) -> None:
        return None

    final = await run_pipeline(req, get_settings(), _noop)
    return JSONResponse(final.model_dump(mode="json"))


def _request_from_query(
    event_type: str,
    event_date: date,
    budget: float,
    guests: int,
    currency: str,
    city: str,
    event_name: str,
    notes: str,
) -> PlanRequest:
    return PlanRequest(
        event_type=event_type,
        event_date=event_date,
        budget=budget,
        guests=guests,
        currency=currency,
        city=city,
        event_name=event_name,
        notes=notes,
    )


@app.get("/api/plan/stream")
async def stream_plan(
    event_type: str = Query(default="Wedding"),
    event_date: date = Query(...),
    budget: float = Query(gt=0),
    guests: int = Query(ge=1, le=100_000),
    currency: str = Query(default="INR"),
    city: str = Query(default="", max_length=80),
    event_name: str = Query(default="", max_length=80),
    notes: str = Query(default="", max_length=600),
) -> StreamingResponse:
    """Server-Sent Events feed: watch the three agents think, review and revise live."""
    req = _request_from_query(event_type, event_date, budget, guests, currency, city, event_name, notes)
    settings = get_settings()

    async def event_stream():
        queue: asyncio.Queue = asyncio.Queue()

        async def emit(payload: dict) -> None:
            await queue.put(payload)

        async def runner() -> None:
            try:
                await run_pipeline(req, settings, emit)
            except Exception:  # noqa: BLE001
                logger.exception("Plan stream failed")
                await queue.put({
                    "type": "error",
                    "text": "Plan generation failed. Please retry or use offline mode.",
                })
            finally:
                await queue.put(None)

        task = asyncio.create_task(runner())
        try:
            yield "retry: 3000\n\n"
            while True:
                payload = await queue.get()
                if payload is None:
                    break
                yield f"data: {json.dumps(payload, default=str)}\n\n"
        finally:
            task.cancel()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.exception_handler(404)
async def not_found(_: Request, __) -> JSONResponse:
    return JSONResponse({"detail": "Not found. Try /api/health or the web app at /."}, status_code=404)


if STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")