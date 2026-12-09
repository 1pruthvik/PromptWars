# The Agent Trio — AI Event Planner

**Three AI agents. One practical, checked, ready-to-use event plan.**

Built for **[PromptWars × Syntax Squad](https://hack2skill.com/event/promptwars-x-synatxsquad)** — a solo, online, prompt-driven hackathon. The surprise problem statement was *"The Agent Trio (AI Event Planner)"*: take an event type, date, budget and guest count, then let three agents collaborate on a schedule, budget split and checklist, with a built-in critic that sends mistakes back for repair.

> A single AI can draft a plan quickly, but it may not catch its own mistakes.
> The Agent Trio fixes that with an explicit **build → review → revise** loop.

---

## Challenge fit

- **Chosen vertical:** practical event planning / AI productivity.
- **Primary user:** a solo organiser who needs a usable first plan without coordinating several spreadsheets and vendor notes.
- **Approach:** separate planning, execution and criticism into three explicit roles, then verify the result with deterministic code rather than trusting a model's self-assessment.
- **Why this is agentic:** the Advocate can reject a draft, return structured issues to the Workhorse, and trigger a bounded revision loop. The agents do not merely produce three independent answers.
- **Real-world output:** a timed schedule, an exactly allocated budget, a dated checklist, four resilience scenarios, and exportable artifacts that a human can review and edit.

The repository is public at **https://github.com/1pruthvik/PromptWars** and contains the complete application, prompts, tests, container configuration and this README.

---

## What it does

You enter:

- **Event type** (wedding, engagement, birthday, baby shower, corporate, conference, party, or custom)
- **Date**, **budget + currency**, **guest count**
- Optional: event name, city, notes

Three agents then work as a team:

| Agent | Role | Default LLM (GitHub Models) |
|---|---|---|
| 🧠 **Mastermind** | Breaks the brief into steps, derives budget-per-guest, assigns work, sets risk focus | `openai/gpt-4o` |
| 🛠️ **Workhorse** | Builds the run-of-show, budget split and checklist; revises on feedback | `meta/Llama-3.3-70B-Instruct` |
| 😈 **Devil's Advocate** | Hunts for budget overruns, timing clashes, missing tasks, unrealistic assumptions; sends work back | `mistral-ai/Mistral-large-2411` |

The loop runs until the plan is approved (or the revision budget is exhausted, in which case the open notes are shown honestly).

### Output

- **Schedule** — timed run-of-show with owners, buffers and no overlaps
- **Budget** — category split that sums exactly to your budget, an 8% contingency reserve and per-guest realism checks
- **Checklist** — 15–25 tasks grouped by area, with priority and due dates
- **Verified ✓ badge** — earned only when 7 deterministic code checks pass and the review loop approves
- **Resilience report** — four real-world shocks tested in code: vendor cancellation, +20% guests, rain, 45-minute late start
- **What-if re-planning** — change budget/guest sliders, run the trio again, and see a before → after diff
- **Saved plans + instant replay** — keep plans in the browser, reopen them, or replay the agent run with zero API calls
- **Exports** — Markdown, JSON, print; interactive checklist saved in `localStorage`

### The editorial frontend

The UI is an original, dependency-free **Swiss editorial interface**: warm paper, ink-black rules, cobalt blue, and a signal-yellow accent. There is no canvas, WebGL, CDN, web font, or runtime library.

- a product-led hero that shows a real rejected draft becoming an approved plan;
- oversized typography, visible grid lines, square controls, and hard offset shadows instead of generic glass cards and gradient orbs;
- a live agent room with a three-step pipeline, explicit revision/approval handoffs, and an SSE transcript;
- dense, readable schedule, budget, verification, stress, and what-if views designed as working documents;
- responsive layouts, keyboard focus states, reduced-motion support, and content that remains visible if JavaScript fails.

#### Frontend references

The redesign studies patterns from high-quality websites and open-source projects; it does not copy their code or assets:

- [Linear](https://linear.app/) — put the real product in the hero and keep the surrounding copy restrained.
- [Stripe](https://stripe.com/) — dense information with a clear, repeatable section rhythm.
- [Untitled UI React](https://github.com/untitleduico/react) — semantic component states, consistent tokens, and accessibility discipline.
- [Dub](https://github.com/dubinc/dub) — a polished product UI with an in-house design language built on accessible primitives.
- [Editorial UI](https://github.com/Liftof/editorial-ui) — hairline rules, editorial hierarchy, and monospaced data labels.
- [Awwwards](https://www.awwwards.com/) — art direction and directed motion: the static frame must work before animation is added.

---

## Architecture

```
Browser (vanilla JS, SSE)                FastAPI (app/main.py)
  │  GET /api/plan/stream?brief...          │
  └───────────────────────────────────────▶│
                                            ▼
                                  app/agents/orchestrator.py
                                            │
                 ┌──────────────────────────┼───────────────────────────┐
                 ▼                          ▼                           ▼
          Mastermind  ───────────────▶  Workhorse  ───────────────▶  Devil's Advocate
          plan + tasks                draft v1                       verdict + issues
                                          ▲                                │
                                          └────────── revise ──────────────┘
                                                 (max N loops)
                                            │
                              ┌─────────────┴─────────────┐
                              ▼                           ▼
                      LLM providers                  Rule engine
                  (GitHub / HF / OpenAI)          (app/rules.py)
                                            │
                              ┌─────────────┴─────────────┐
                              ▼                           ▼
                        app/checks.py                app/stress.py
                        7 code checks              4 shock scenarios
```

**Zero-key demo mode:** if no API token is configured, all three agents run on a built-in deterministic rule engine. It is not a canned screenshot — it generates schedules, budgets and checklists from event templates, and the Devil's Advocate genuinely detects the first draft's over-budget allocation, timing clash and missing compliance tasks. That makes the project demo-able anywhere, including in a judging room with no internet.

If a configured LLM fails mid-run, that agent silently falls back to the rule engine and the UI says so. The app never dies on stage.

## Ideas borrowed from the community

Before building, I searched GitHub for other PromptWars / AI event-planner projects and studied the strongest ones:

- **[tharunkumardeveloper/amberox](https://github.com/tharunkumardeveloper/amberox)** — the best implementation of this exact problem statement. Borrowed in spirit: deterministic "Verified" checks, the resilience/stress report, what-if re-planning with diffs, saved-plan replay, and the 8% contingency target.
- **[Dipti-4428/promptwars-2026](https://github.com/Dipti-4428/promptwars-2026)** — EventPilot AI. Borrowed the saved-events dashboard idea and the clean separation between agent logic and UI.

All implementation here is original Python/JS written for this repo; the ideas above are credited because good engineering means learning from prior art.

---

## Assumptions and limitations

- The user supplies the event date, guest count and total budget; the application treats them as planning constraints, not verified vendor quotes.
- Dates are interpreted as a single event day in the user's local context. The app does not query venue availability, weather, maps, travel time, tax rules or local regulations.
- Budget figures are estimates in the selected currency. They are not bookings, payments or financial advice; vendor prices and availability must be confirmed by a human.
- Generated schedules assume the activities can happen at the stated venue or within the supplied notes. Permits, accessibility needs, insurance and safety decisions remain human responsibilities.
- LLM responses are treated as untrusted drafts. Strict schemas plus deterministic checks decide whether the UI can show **Verified**; a model cannot award that badge itself.
- Without API credentials, the app uses its deterministic offline engine. If an LLM is enabled, the event brief is sent to the selected third-party provider and that provider's terms apply.
- Saved plans and checklist ticks stay in the current browser's `localStorage`. There is no account system, server-side database or cross-device sync.
- The revision loop is intentionally bounded (`MAX_REVISIONS`, default 2). If issues remain, the UI shows them instead of pretending the plan is perfect.

---

## Quickstart (local)

```bash
git clone https://github.com/1pruthvik/PromptWars.git
cd PromptWars

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# optional: configure LLM providers
cp .env.example .env

uvicorn app.main:app --host 0.0.0.0 --port 7860
```

Open **http://localhost:7860**. Click **Load demo** then **Generate my event plan**.

### Run tests

```bash
pip install -r requirements-dev.txt
PROVIDER=offline pytest -q
```

30 tests cover budget math, schedule overlap repair, checklist essentials, all event templates, the 7 code checks, stress scenarios, validation, security headers, CORS, input bounds, frontend accessibility, SVG badge integrity, the sync API and the SSE stream.

### Security and privacy notes

- `.env` is git-ignored; only the empty `.env.example` template is tracked. Provider keys are read from environment variables and used only server-side.
- Request bodies and query parameters are validated and bounded with Pydantic/FastAPI. Model names select provider payloads, but users cannot supply an arbitrary provider URL.
- Dynamic text is escaped before insertion into the DOM, and saved-plan data is parsed defensively. Links, API output and LLM output are not trusted as executable code.
- The public API has no accounts, payments or private records. Browser storage can be cleared at any time; no analytics or tracking scripts are included.
- LLM output is never executed. Budget totals, schedule order and verification badges are recomputed by local code.

---

## Model providers (GitHub Models / Hugging Face / OpenAI / offline)

Provider auto-detection order: `GITHUB_TOKEN` → `HF_TOKEN` → `OPENAI_API_KEY` → offline. Force one with `PROVIDER=github|huggingface|openai|offline`.

| Env var | Purpose |
|---|---|
| `PROVIDER` | `auto` (default), `github`, `huggingface`, `openai`, `offline` |
| `GITHUB_TOKEN` | GitHub PAT with Models access — uses `https://models.github.ai/inference` |
| `HF_TOKEN` | Hugging Face token — uses `https://router.huggingface.co/v1` |
| `OPENAI_API_KEY` | Optional OpenAI fallback |
| `MASTERMIND_MODEL` / `WORKHORSE_MODEL` / `ADVOCATE_MODEL` | Override any agent's model |
| `MAX_REVISIONS` | Review→revise loops (default `2`) |
| `LLM_TIMEOUT` | Per-call timeout in seconds (default `75`) |
| `PORT` | Server port (default `7860`) |

Different agents intentionally use **different models** so the critic is not the same brain that wrote the plan. Defaults:

| Agent | GitHub Models | Hugging Face |
|---|---|---|
| Mastermind | `openai/gpt-4o` | `meta-llama/Llama-3.3-70B-Instruct` |
| Workhorse | `meta/Llama-3.3-70B-Instruct` | `Qwen/Qwen2.5-72B-Instruct` |
| Devil's Advocate | `mistral-ai/Mistral-large-2411` | `mistralai/Mistral-Nemo-Instruct-2407` |

No vendor SDK is required: `app/llm.py` is a small OpenAI-compatible client with JSON repair, retries and per-agent fallback.

---

## API

| Endpoint | Description |
|---|---|
| `GET /api/health` | Health check |
| `GET /api/config` | Active provider and per-agent models |
| `GET /api/sample` | Demo event brief |
| `POST /api/plan` | Run the pipeline synchronously; returns the full `FinalPlan` |
| `GET /api/plan/stream` | Server-Sent Events feed of agent activity, reviews and the final plan |

Example:

```bash
curl -X POST http://localhost:7860/api/plan \
  -H 'Content-Type: application/json' \
  -d '{
    "event_type": "Wedding",
    "event_date": "2026-12-20",
    "budget": 1500000,
    "guests": 350,
    "currency": "INR",
    "city": "Bengaluru"
  }'
```

Interactive API docs: **http://localhost:7860/docs**.

---

## Deployment

### Option 1 — Render (free tier)

1. Push this repo to GitHub.
2. In Render: **New → Blueprint**, select the repo. `render.yaml` is picked up automatically.
3. Add `GITHUB_TOKEN` and/or `HF_TOKEN` as secret env vars (or leave empty for offline mode).
4. Deploy. Health check: `/api/health`.

### Option 2 — Hugging Face Spaces (Docker)

1. Create a new **Space → Docker**.
2. Push this repo to the Space. The included `Dockerfile` listens on port **7860**, which Spaces expects.
3. Add `GITHUB_TOKEN` / `HF_TOKEN` under **Settings → Variables and secrets**.

### Option 3 — Any Docker host (Railway, Fly.io, Cloud Run, VPS)

```bash
docker build -t agent-trio .
docker run -p 7860:7860 -e GITHUB_TOKEN=github_pat_xxx agent-trio
```

Cloud Run note: the container respects `$PORT` automatically.

---

## Project structure

```
app/
  main.py               FastAPI routes, SSE stream, static hosting
  config.py             provider detection + per-agent model defaults
  llm.py                OpenAI-compatible client, JSON extraction, retries
  models.py             Pydantic schemas (brief, draft, review, checks, stress)
  rules.py              deterministic planning engine + review logic
  checks.py             7 deterministic verification checks (Verified badge)
  stress.py             4 real-world shock scenarios + resilience score
  prompts/              the exact system prompts used by the three agents
    mastermind.md
    workhorse.md
    advocate.md
  agents/
    orchestrator.py     build → review → revise loop
    mastermind.py
    workhorse.py
    advocate.py
static/                 dependency-free editorial frontend (no build step)
  index.html           product-led hero, planner, agent room, results
  styles.css           Swiss design tokens, responsive UI, directed motion
  app.js               SSE agent state, saved plans, replay, diffs, exports
tests/                  30 tests
Dockerfile              production container
render.yaml             one-click Render blueprint
```

---

## Prompts used

The full, unabridged system prompts are versioned in [`app/prompts/`](app/prompts/). Summary:

- **Mastermind** — "You are the planning lead. Do not write the full plan. Break the work into schedule, budget and checklist assignments, and tell the Devil's Advocate where to look for risk."
- **Workhorse** — "Build the run-of-show, a budget split that sums exactly to the total with ≥5% contingency, and a 14–26 task checklist. If given a previous draft and review issues, fix every issue."
- **Devil's Advocate** — "You are not here to be nice. Reject the plan if there is any critical or warning issue: over-budget allocations, missing contingency, unrealistic catering per guest, overlapping blocks, late finishes, missing permits/weather/headcount tasks, past dates."

All agents are forced to return strict JSON so the pipeline is machine-checkable; `app/llm.py` repairs fenced/prose-wrapped JSON and retries with lower temperature.

---

## Demo script for judges (60 seconds)

1. Click **Load demo** → a ₹15,00,000 Bengaluru wedding for 350 guests.
2. Click **Generate my event plan**. Watch the live transcript:
   - Mastermind derives ₹4,286 per guest and assigns three workstreams.
   - Workhorse drafts 9 schedule blocks, 11 budget lines and 20 checklist tasks.
   - Devil's Advocate scores it **42/100** and sends it back: ₹1,50,000 over budget, a dinner/cocktails clash, missing weather + headcount tasks.
   - Workhorse revises; second review scores **100/100 — approved**.
3. Open **Budget**: donut chart, per-guest rationale, exact total, 8% reserve.
4. Open **Resilience**: the plan survives all four shocks → **100/100 resilient**.
5. Open **What if…?**: cut the budget 20%, re-plan, and see exactly which lines moved.
6. Open **Checklist**: tick a task, refresh — it persists. Hit **Save plan** and **Replay run**.
7. **Export Markdown** and paste it into the submission form.

---

## LinkedIn post draft (submission requirement)

> Just shipped **The Agent Trio — AI Event Planner** at PromptWars × Syntax Squad! 🧠🛠️😈
> One brief in → a checked schedule, budget and checklist out. The Mastermind plans, the Workhorse builds, and the Devil's Advocate sends mistakes back until the plan is actually usable. Built with FastAPI + vanilla JS, runs on GitHub Models / Hugging Face / a zero-key rule engine, and deploys with one Docker command.
> #PromptWars #SyntaxSquad #Hack2Skill #AI #VibeCoding

---

## Submission rule checklist

- **Public repository:** https://github.com/1pruthvik/PromptWars (visibility: public).
- **Size:** the tracked application is well below the 10 MB limit; no datasets, media bundles, dependencies or build output are committed.
- **Branching:** `main` is the single long-lived branch. Short-lived work is merged by pull request and its remote branch is deleted.
- **Attempts:** at most two official submissions are made through the event portal; this repository does not automate or bypass the submission process.
- **Required documentation:** the chosen vertical, approach, architecture, operation, assumptions and limitations are documented above.
- **Verification:** CI runs the offline test suite on every push and pull request.

---

## License

MIT — see [LICENSE](LICENSE).
