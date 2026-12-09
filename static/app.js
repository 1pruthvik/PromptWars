/* The Agent Trio — frontend controller (editorial edition) */
"use strict";

const state = {
  config: null,
  final: null,
  previousFinal: null,
  running: false,
  es: null,
  checks: {},
  replayTimers: [],
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

const AGENT_NAMES = {
  mastermind: "Mastermind",
  workhorse: "Workhorse",
  advocate: "Devil's Advocate",
};
const NEXT_AGENT = { workhorse: "mastermind", advocate: "workhorse" };
const SAVED_KEY = "agent-trio-saved-plans-v1";
const PALETTE = [
  "#2447ff", "#d7ff3f", "#d9422b", "#14734a", "#f0a51a", "#7c5ce7",
  "#12a5b0", "#e45b93", "#4d4d47", "#8fc7ff", "#f2b8a0", "#a6a69e", "#5266df",
];

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch])
  );
}

function formatMoney(amount, currency) {
  const value = Number(amount) || 0;
  try {
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: currency || "INR",
      maximumFractionDigits: 0,
    }).format(value);
  } catch (_) {
    return `${currency || ""} ${Math.round(value).toLocaleString()}`;
  }
}

function formatDate(iso) {
  const parsed = new Date(`${iso}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}

function formatDuration(minutes) {
  const mins = Number(minutes) || 0;
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (!h) return `${m}m`;
  return m ? `${h}h ${m}m` : `${h}h`;
}

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { el.hidden = true; }, 5200);
}

let flowTimer;
function setVisualAgent(agent, mode) {
  $$(`.pipeline-step[data-agent="${agent}"]`).forEach((step) => {
    step.classList.remove("active", "done", "revise");
    if (mode) step.classList.add(mode);
  });
}

function pulseVisual(from, to, kind = "forward") {
  const note = $("#flowNote");
  if (!note) return;
  clearTimeout(flowTimer);
  if (kind === "revise") {
    note.textContent = "Draft rejected → Workhorse is rebuilding the schedule, budget and checklist.";
  } else if (kind === "approve") {
    note.textContent = "Approved → deterministic checks complete. The plan is ready to use.";
  } else {
    note.textContent = `${AGENT_NAMES[to] || "Next agent"} is working on the current brief.`;
  }
  flowTimer = setTimeout(() => {
    if (!state.running) note.textContent = "Run complete. Reopen the transcript or replay the argument.";
  }, 3200);
}

function resetVisual() {
  $$(".pipeline-step").forEach((step) => step.classList.remove("active", "done", "revise"));
  const note = $("#flowNote");
  if (note) note.textContent = "Agents are working. Watch the handoffs and objections below.";
}

/* ----------------------------- provider ----------------------------- */

async function loadConfig() {
  try {
    const response = await fetch("/api/config");
    state.config = await response.json();
    updateProviderBadge();
    updateEngineHint();
    setAgentModels(state.config.models);
  } catch (_) {
    $("#providerBadge").textContent = "offline";
  }
}

function updateProviderBadge() {
  const badge = $("#providerBadge");
  if (!state.config) return;
  const { provider, engine } = state.config;
  const label = provider === "offline" ? "Offline rule engine" : `${provider} · ${engine}`;
  badge.className = `status-pill ${provider === "offline" ? "is-warning" : "is-ok"}`;
  badge.innerHTML = `<span class="status-dot"></span>${escapeHtml(label)}`;
}

function updateEngineHint() {
  if (!state.config) return;
  const { provider, models } = state.config;
  $("#engineHint").textContent = provider === "offline"
    ? "No API key found — running on the built-in rule engine. Add GITHUB_TOKEN or HF_TOKEN to use LLMs."
    : `Running on ${provider}: ${models.mastermind} · ${models.workhorse} · ${models.advocate}`;
  $("#footerEngine").textContent = provider === "offline" ? "rule engine" : `${provider} · LLMs`;
}

function setAgentModels(models) {
  if (!models) return;
  Object.keys(AGENT_NAMES).forEach((agent) => {
    const el = $(`#agent-${agent} .agent-model`);
    if (el) el.textContent = models[agent] || "—";
  });
}

/* ----------------------------- agent room ----------------------------- */

function setAgentState(agent, mode, label) {
  const el = $(`#agent-${agent}`);
  if (!el) return;
  el.classList.remove("active", "done", "revise");
  if (mode) el.classList.add(mode);
  const status = el.querySelector(".agent-status");
  status.textContent = label || (mode === "active" ? "working" : mode === "done" ? "done" : mode === "revise" ? "revise" : "idle");
  setVisualAgent(agent, mode);
}

function feedLine(agent, text, extraClass = "") {
  const feed = $("#feed");
  const empty = feed.querySelector(".feed-empty");
  if (empty) empty.remove();
  const line = document.createElement("p");
  line.className = `feed-line ${agent || ""} ${extraClass}`.trim();
  const who = agent ? `<span class="who">${AGENT_NAMES[agent] || agent}</span>` : "";
  line.innerHTML = `${who}${escapeHtml(text)}`;
  feed.appendChild(line);
  feed.scrollTop = feed.scrollHeight;
}

function clearReplay() {
  state.replayTimers.forEach((timer) => clearTimeout(timer));
  state.replayTimers = [];
}

function setLoading(loading) {
  state.running = loading;
  const btn = $("#runBtn");
  btn.disabled = loading;
  btn.querySelector(".btn-label").textContent = loading ? "Agents are working…" : "Generate my event plan";
  btn.querySelector(".btn-spinner").hidden = !loading;
  $("#liveDot").hidden = !loading;
}

function resetRun() {
  clearReplay();
  if (state.es) { state.es.close(); state.es = null; }
  $("#feed").innerHTML = '<p class="feed-empty">Agents are on it…</p>';
  Object.keys(AGENT_NAMES).forEach((agent) => setAgentState(agent, null, "idle"));
  resetVisual();
  $("#results").hidden = true;
  state.final = null;
  state.previousFinal = null;
  state.checks = {};
  if (state.config) setAgentModels(state.config.models);
}

function readForm() {
  const payload = {
    event_name: $("#event_name").value.trim(),
    event_type: $("#event_type").value,
    event_date: $("#event_date").value,
    guests: Number($("#guests").value),
    budget: Number($("#budget").value),
    currency: $("#currency").value,
    city: $("#city").value.trim(),
    notes: $("#notes").value.trim(),
  };
  if (!payload.event_date) throw new Error("Please pick an event date.");
  if (!payload.guests || payload.guests < 1) throw new Error("Guest count must be at least 1.");
  if (!payload.budget || payload.budget <= 0) throw new Error("Budget must be greater than zero.");
  return payload;
}

function startRun(payload) {
  resetRun();
  setLoading(true);
  const params = new URLSearchParams();
  Object.entries(payload).forEach(([key, value]) => params.set(key, String(value)));

  const es = new EventSource(`/api/plan/stream?${params.toString()}`);
  state.es = es;

  es.onmessage = (event) => {
    let data;
    try { data = JSON.parse(event.data); } catch (_) { return; }
    handleEvent(data);
  };

  es.onerror = () => {
    if (state.final || !state.running) return;
    es.close();
    syncFallback(payload);
  };
}

async function syncFallback(payload) {
  feedLine(null, "Live stream unavailable — switching to synchronous mode.");
  try {
    const response = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`Server returned ${response.status}`);
    const data = await response.json();
    (data.transcript || []).forEach((evt) => handleEvent(evt, true));
    if (!state.final) handleEvent({ type: "final", data });
  } catch (error) {
    toast(`Could not generate the plan: ${error.message}`);
    setLoading(false);
  }
}

function handleEvent(evt, replay = false) {
  switch (evt.type) {
    case "run_start":
      if (evt.data && evt.data.models) setAgentModels(evt.data.models);
      feedLine(null, `Run started on ${evt.data?.provider || "engine"} (${evt.data?.engine || "rules"}).`);
      break;
    case "agent_start":
      if (NEXT_AGENT[evt.agent]) {
        pulseVisual(NEXT_AGENT[evt.agent], evt.agent, "forward");
      }
      setAgentState(evt.agent, "active", "working");
      break;
    case "agent_log":
      feedLine(evt.agent, evt.text || "");
      break;
    case "agent_done":
      setAgentState(evt.agent, "done", "done");
      break;
    case "review": {
      const info = evt.data || {};
      const line = `Draft v${info.iteration} scored ${info.score}/100 — ${String(info.verdict || "").toUpperCase()}. ${evt.text || ""}`;
      feedLine("advocate", line, info.verdict === "approve" ? "good" : "review");
      if (info.verdict === "approve") {
        setAgentState("advocate", "done", "approved");
        pulseVisual("advocate", "workhorse", "approve");
      } else {
        setAgentState("advocate", "revise", "sent back");
        setAgentState("workhorse", "revise", "revising");
        pulseVisual("advocate", "workhorse", "revise");
      }
      break;
    }
    case "final":
      state.final = evt.data;
      setLoading(false);
      if (state.es) { state.es.close(); state.es = null; }
      Object.keys(AGENT_NAMES).forEach((agent) => setAgentState(agent, "done", "done"));
      renderResults(evt.data);
      if (!replay) $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
      break;
    case "error":
      toast(evt.text || "Something went wrong.");
      setLoading(false);
      if (state.es) { state.es.close(); state.es = null; }
      break;
    default:
      break;
  }
}

function replayRun() {
  const plan = state.final;
  if (!plan) return;
  clearReplay();
  resetRun();
  setLoading(true);
  const events = (plan.transcript || []).filter((evt) => evt.type !== "final");
  let index = 0;

  const step = () => {
    if (!state.running) return;
    if (index >= events.length) {
      handleEvent({ type: "final", data: plan });
      return;
    }
    const evt = events[index];
    index += 1;
    handleEvent(evt, true);
    const delay = evt.type === "agent_log" ? 230 : evt.type === "review" ? 800 : 160;
    state.replayTimers.push(setTimeout(step, delay));
  };
  step();
}

/* ----------------------------- rendering ----------------------------- */

function renderResults(plan) {
  const req = plan.request;
  const final = plan.final;
  const title = req.event_name || `${req.event_type} plan`;

  $("#resultTitle").textContent = title;
  $("#resultEyebrow").textContent = plan.verified
    ? "VERIFIED PLAN"
    : plan.approved
      ? "APPROVED WITH NOTES"
      : "PLAN WITH OPEN NOTES";
  $("#resultMeta").textContent = [
    formatDate(req.event_date),
    `${req.guests.toLocaleString()} guests`,
    formatMoney(req.budget, req.currency),
    req.city,
  ].filter(Boolean).join(" · ");

  const tiered = (classes, label) =>
    `<span class="pill ${classes}">${label}<span class="pill-tier" title="Badge tier 2">×2</span></span>`;

  const verifiedBadge = plan.verified
    ? tiered("pill-ok", "✓ Code verified")
    : plan.approved
      ? tiered("pill-warn", "Approved · verification pending")
      : tiered("pill-bad", "⚠ Needs work");

  const checksById = Object.fromEntries((plan.checks || []).map((check) => [check.id, check]));
  const passedChecks = (plan.checks || []).filter((check) => check.passed).length;
  const statusBadge = (id, passLabel, failLabel) => {
    const check = checksById[id];
    if (!check) return "";
    return `<span class="pill ${check.passed ? "pill-ok" : "pill-bad"}">${check.passed ? "✓" : "⚠"} ${check.passed ? passLabel : failLabel}</span>`;
  };
  const scenarios = plan.stress?.scenarios || [];
  const survived = scenarios.filter((scenario) => scenario.passed).length;

  $("#resultBadges").innerHTML = [
    verifiedBadge,
    tiered("pill-info", `${escapeHtml(plan.provider)} · ${escapeHtml(plan.engine)}`),
    tiered("", `${plan.drafts.length} draft${plan.drafts.length > 1 ? "s" : ""}`),
    tiered("", `${final.checklist.length} tasks`),
    plan.stress ? tiered("", `${plan.stress.resilience}% resilient`) : "",
    statusBadge("budget_total", "Budget balanced", "Budget needs work"),
    statusBadge("schedule", "Clash-free schedule", "Schedule needs work"),
    statusBadge("checklist", "Essentials covered", "Checklist needs work"),
    plan.checks?.length
      ? `<span class="pill pill-info">${passedChecks}/${plan.checks.length} code checks</span>`
      : "",
    scenarios.length
      ? `<span class="pill ${survived === scenarios.length ? "pill-ok" : "pill-warn"}">${survived}/${scenarios.length} shocks survived</span>`
      : "",
  ].join("");

  const ring = $("#scoreRing");
  ring.classList.toggle("is-low", plan.final_score < 80);
  $("#scoreValue").textContent = plan.final_score;

  renderOverview(plan);
  renderSchedule(plan);
  renderBudget(plan);
  renderChecklist(plan);
  renderResilience(plan);
  renderWhatIf(plan);
  $("#results").hidden = false;
}

function renderBadgeCase(plan) {
  const req = plan.request;
  const final = plan.final;
  const checks = plan.checks || [];
  const checksById = Object.fromEntries(checks.map((check) => [check.id, check]));
  const passedChecks = checks.filter((check) => check.passed).length;
  const scenarios = plan.stress?.scenarios || [];
  const survived = scenarios.filter((scenario) => scenario.passed).length;

  const badge = ({ icon, title, detail, earned = true, tier = 1 }) => `
    <article class="achievement ${earned ? "is-earned" : "is-locked"}">
      ${tier > 1 ? `<span class="achievement-tier" role="img" aria-label="Tier ${tier}">×${tier}</span>` : ""}
      <div class="achievement-medal"><svg class="icon" aria-hidden="true"><use href="#i-badge-${icon}"></use></svg></div>
      <strong>${title}</strong>
      <small>${detail}</small>
    </article>`;

  const badges = [
    badge({
      icon: "verified",
      title: "Code verified",
      detail: plan.verified ? "All checks + reviewer approval" : "Verification still open",
      earned: plan.verified,
      tier: 2,
    }),
    badge({
      icon: "engine",
      title: "Agent engine",
      detail: `${escapeHtml(plan.provider)} · ${escapeHtml(plan.engine)}`,
      tier: 2,
    }),
    badge({
      icon: "drafts",
      title: "Revision loop",
      detail: `${plan.drafts.length} draft${plan.drafts.length === 1 ? "" : "s"} reviewed`,
      earned: plan.drafts.length > 0,
      tier: 2,
    }),
    badge({
      icon: "tasks",
      title: "Task force",
      detail: `${final.checklist.length} actionable tasks`,
      earned: final.checklist.length > 0,
      tier: 2,
    }),
    badge({
      icon: "resilience",
      title: "Resilience",
      detail: plan.stress ? `${plan.stress.resilience}/100 readiness score` : "No stress run",
      earned: Boolean(plan.stress && plan.stress.resilience >= 75),
      tier: 2,
    }),
    badge({
      icon: "budget",
      title: "Budget balanced",
      detail: checksById.budget_total?.passed ? formatMoney(final.allocated, req.currency) : "Needs adjustment",
      earned: Boolean(checksById.budget_total?.passed),
    }),
    badge({
      icon: "schedule",
      title: "Clash-free schedule",
      detail: checksById.schedule?.passed ? `${final.schedule.length} timed blocks` : "Timing needs work",
      earned: Boolean(checksById.schedule?.passed),
    }),
    badge({
      icon: "essentials",
      title: "Essentials covered",
      detail: checksById.checklist?.passed ? "Critical tasks included" : "Tasks are missing",
      earned: Boolean(checksById.checklist?.passed),
    }),
    badge({
      icon: "code",
      title: "Check suite",
      detail: `${passedChecks}/${checks.length} checks passing`,
      earned: checks.length > 0 && passedChecks === checks.length,
    }),
    badge({
      icon: "stress",
      title: "Shock proof",
      detail: scenarios.length ? `${survived}/${scenarios.length} scenarios survived` : "No scenarios run",
      earned: scenarios.length > 0 && survived === scenarios.length,
    }),
  ];

  return `<div class="badge-case" aria-label="Plan achievement badges">${badges.join("")}</div>`;
}

function renderOverview(plan) {
  const req = plan.request;
  const final = plan.final;
  const totalMinutes = final.schedule.reduce((sum, item) => sum + item.duration_min, 0);
  const perGuest = req.budget / req.guests;

  const stats = [
    ["Total budget", formatMoney(req.budget, req.currency), `${formatMoney(perGuest, req.currency)} per guest`],
    ["Guests", req.guests.toLocaleString(), `${final.budget.length} budget categories`],
    ["Schedule", `${final.schedule.length} blocks`, `${formatDuration(totalMinutes)} programmed`],
    ["Checklist", `${final.checklist.length} tasks`, `${final.checklist.filter((c) => c.priority === "high").length} high priority`],
    ["Review loops", `${plan.reviews.length}`, plan.approved ? "final verdict: approve" : "open notes remain"],
  ];

  const checks = (plan.checks || []).map((check) => {
    const cls = check.passed ? (check.severity === "warning" ? "warn" : "pass") : "fail";
    const icon = check.passed ? "✓" : check.severity === "warning" ? "!" : "✕";
    return `<div class="check-card ${cls}">
      <div class="check-icon">${icon}</div>
      <div><strong>${escapeHtml(check.label)}</strong><p>${escapeHtml(check.detail)}</p></div>
    </div>`;
  }).join("");

  const reviews = plan.reviews.map((review, index) => {
    const issues = review.issues.length
      ? `<ul class="issue-list">${review.issues.map((issue) =>
          `<li><span class="tag ${issue.severity}">${issue.severity}</span> ${escapeHtml(issue.message)}${issue.fix ? ` <em>Fix: ${escapeHtml(issue.fix)}</em>` : ""}</li>`
        ).join("")}</ul>`
      : "<p>No issues raised.</p>";
    return `<div class="review-card ${review.verdict}">
      <div class="review-head">
        <strong>Review ${index + 1} · Draft v${index + 1}</strong>
        <span class="tag ${review.verdict === "approve" ? "pass" : "warning"}">${review.verdict}</span>
        <span class="pill">score ${review.score}/100</span>
      </div>
      <p>${escapeHtml(review.summary)}</p>
      ${issues}
    </div>`;
  }).join("");

  const models = Object.entries(plan.models).map(([agent, model]) =>
    `<div class="model-card"><strong>${AGENT_NAMES[agent] || agent}</strong><code>${escapeHtml(model)}</code></div>`
  ).join("");

  $("#tab-overview").innerHTML = `
    <div id="overviewDiff"></div>
    <div class="stat-grid">${stats.map(([label, value, sub]) =>
      `<div class="stat"><div class="label">${escapeHtml(label)}</div><div class="value">${escapeHtml(value)}</div><div class="sub">${escapeHtml(sub)}</div></div>`
    ).join("")}</div>
    <h3 class="section-title">Achievement badges · earned from this plan</h3>
    ${renderBadgeCase(plan)}
    <h3 class="section-title">Code verification · earned, not claimed</h3>
    <div class="check-grid">${checks}</div>
    <h3 class="section-title">Agent review history</h3>
    ${reviews}
    <h3 class="section-title">Assumptions baked into the plan</h3>
    <ul class="assumptions">${final.assumptions.map((a) => `<li>${escapeHtml(a)}</li>`).join("")}</ul>
    <h3 class="section-title">Models used</h3>
    <div class="model-grid">${models}</div>
  `;

  if (state.previousFinal) renderDiffCard(state.previousFinal, plan, "#overviewDiff");
}

function renderSchedule(plan) {
  const items = [...plan.final.schedule].sort((a, b) => a.time.localeCompare(b.time));
  $("#tab-schedule").innerHTML = `<div class="timeline">${items.map((item) => `
    <div class="timeline-item">
      <div class="timeline-time">${escapeHtml(item.time)} · ${formatDuration(item.duration_min)}</div>
      <div class="timeline-activity">${escapeHtml(item.activity)}</div>
      <div class="timeline-details">${escapeHtml(item.details)}</div>
      ${item.owner ? `<div class="timeline-owner">↳ ${escapeHtml(item.owner)}</div>` : ""}
    </div>`).join("")}</div>`;
}

function renderBudget(plan) {
  const req = plan.request;
  const items = plan.final.budget;
  const total = items.reduce((sum, item) => sum + item.amount, 0);
  let cursor = 0;
  const segments = items.map((item, index) => {
    const share = total > 0 ? (item.amount / total) * 100 : 0;
    const start = cursor;
    cursor += share;
    return { color: PALETTE[index % PALETTE.length], start, end: cursor, item };
  });
  const gradient = segments.length
    ? `conic-gradient(${segments.map((s) => `${s.color} ${s.start}% ${s.end}%`).join(", ")})`
    : "rgba(255,255,255,.08)";

  const legend = segments.map((s) => `
    <div class="legend-row">
      <span class="legend-dot" style="background:${s.color}"></span>
      <span>${escapeHtml(s.item.category)}</span>
      <span>${formatMoney(s.item.amount, req.currency)}</span>
    </div>`).join("");

  const rows = items.map((item) => `
    <tr>
      <td><strong>${escapeHtml(item.category)}</strong><div class="rationale">${escapeHtml(item.rationale)}</div></td>
      <td class="pct">${Number(item.percent).toFixed(1)}%</td>
      <td class="amount">${formatMoney(item.amount, req.currency)}</td>
    </tr>`).join("");

  $("#tab-budget").innerHTML = `
    <div class="budget-layout">
      <div>
        <div class="donut" style="background:${gradient}">
          <div class="donut-center"><strong>${formatMoney(total, req.currency)}</strong><span>allocated</span></div>
        </div>
        <div class="legend">${legend}</div>
      </div>
      <div style="overflow-x:auto">
        <table class="budget-table">
          <thead><tr><th>Category</th><th style="text-align:right">Share</th><th style="text-align:right">Amount</th></tr></thead>
          <tbody>${rows}</tbody>
          <tfoot><tr><td>Total</td><td class="pct">100%</td><td class="amount">${formatMoney(total, req.currency)}</td></tr></tfoot>
        </table>
      </div>
    </div>`;
}

function renderChecklist(plan) {
  const key = `agent-trio-checks-${plan.generated_at}`;
  try { state.checks = JSON.parse(localStorage.getItem(key) || "{}"); } catch (_) { state.checks = {}; }

  const groups = {};
  plan.final.checklist.forEach((item, index) => {
    (groups[item.category] = groups[item.category] || []).push({ item, index });
  });

  const html = Object.entries(groups).map(([category, entries]) => `
    <div class="check-group">
      <h4>${escapeHtml(category)}</h4>
      ${entries.map(({ item, index }) => `
        <div class="check-item ${state.checks[index] ? "done" : ""}" data-index="${index}">
          <input type="checkbox" id="chk-${index}" data-index="${index}" ${state.checks[index] ? "checked" : ""} />
          <label for="chk-${index}">${escapeHtml(item.task)}${item.priority === "high" ? '<span class="priority-high">HIGH</span>' : ""}</label>
          <span class="check-due">${escapeHtml(item.due)}</span>
        </div>`).join("")}
    </div>`).join("");

  $("#tab-checklist").innerHTML = `
    <div class="check-progress">
      <div class="progress-track"><div class="progress-fill" id="checkProgress"></div></div>
      <span class="pill" id="checkCount">0 / ${plan.final.checklist.length}</span>
    </div>
    ${html}`;

  $$("#tab-checklist input[type=checkbox]").forEach((box) => {
    box.addEventListener("change", () => {
      const index = box.dataset.index;
      state.checks[index] = box.checked;
      box.closest(".check-item").classList.toggle("done", box.checked);
      try { localStorage.setItem(key, JSON.stringify(state.checks)); } catch (_) {}
      updateCheckProgress(plan.final.checklist.length);
    });
  });
  updateCheckProgress(plan.final.checklist.length);
}

function updateCheckProgress(total) {
  const done = Object.values(state.checks).filter(Boolean).length;
  const fill = $("#checkProgress");
  const count = $("#checkCount");
  if (fill) fill.style.width = `${total ? (done / total) * 100 : 0}%`;
  if (count) count.textContent = `${done} / ${total}`;
}

function renderResilience(plan) {
  const stress = plan.stress;
  if (!stress) {
    $("#tab-resilience").innerHTML = '<p class="feed-empty">No stress report for this plan.</p>';
    return;
  }
  const label = stress.resilience >= 75 ? "Resilient" : stress.resilience >= 50 ? "Moderate" : "Fragile";
  const scenarios = stress.scenarios.map((scenario) => `
    <div class="scenario ${scenario.passed ? "pass" : "fail"}">
      <div class="scenario-head">
        <span class="tag ${scenario.passed ? "pass" : "critical"}">${scenario.passed ? "survives" : "breaks"}</span>
        <strong>${escapeHtml(scenario.title)}</strong>
      </div>
      <p>${escapeHtml(scenario.detail)}</p>
      ${scenario.mitigation ? `<p class="mitigation">↳ ${escapeHtml(scenario.mitigation)}</p>` : ""}
    </div>`).join("");

  $("#tab-resilience").innerHTML = `
    <div class="resilience-hero">
      <div class="resilience-score">${stress.resilience}<small>/100</small></div>
      <div>
        <h3 style="margin:0 0 4px">${label}</h3>
        <p style="margin:0;color:var(--muted);font-size:13px">Four real-world shocks, tested in code against your reserve, catering, checklist and timeline.</p>
      </div>
    </div>
    <div class="scenario-grid">${scenarios}</div>`;
}

function renderWhatIf(plan) {
  const req = plan.request;
  $("#tab-whatif").innerHTML = `
    <div class="whatif-grid">
      <div class="whatif-control">
        <label for="budgetPct">Budget change <output id="budgetPctOut"></output></label>
        <input id="budgetPct" type="range" min="-30" max="30" step="5" value="0" />
      </div>
      <div class="whatif-control">
        <label for="guestPct">Guest change <output id="guestPctOut"></output></label>
        <input id="guestPct" type="range" min="-30" max="50" step="5" value="0" />
      </div>
    </div>
    <p class="whatif-preview" id="whatIfPreview"></p>
    <button class="button button-primary button-small" id="replanBtn" type="button">Re-plan with the trio</button>
    <span style="margin-left:10px;font-size:11.5px;color:var(--muted)">All three agents run again on the new numbers, then you see exactly what changed.</span>
    <div id="whatIfDiff"></div>`;

  const update = () => {
    const budgetPct = Number($("#budgetPct").value);
    const guestPct = Number($("#guestPct").value);
    const step = req.currency === "INR" ? 1000 : 100;
    const newBudget = Math.max(step, Math.round((req.budget * (1 + budgetPct / 100)) / step) * step);
    const newGuests = Math.max(1, Math.round(req.guests * (1 + guestPct / 100)));
    $("#budgetPctOut").textContent = `${budgetPct > 0 ? "+" : ""}${budgetPct}% → ${formatMoney(newBudget, req.currency)}`;
    $("#guestPctOut").textContent = `${guestPct > 0 ? "+" : ""}${guestPct}% → ${newGuests.toLocaleString()}`;
    $("#whatIfPreview").textContent = `New brief: ${formatMoney(newBudget, req.currency)} · ${newGuests.toLocaleString()} guests · ${req.event_type} on ${formatDate(req.event_date)}`;
  };

  $("#budgetPct").addEventListener("input", update);
  $("#guestPct").addEventListener("input", update);
  update();

  $("#replanBtn").addEventListener("click", async () => {
    const budgetPct = Number($("#budgetPct").value);
    const guestPct = Number($("#guestPct").value);
    const step = req.currency === "INR" ? 1000 : 100;
    const budget = Math.max(step, Math.round((req.budget * (1 + budgetPct / 100)) / step) * step);
    const guests = Math.max(1, Math.round(req.guests * (1 + guestPct / 100)));
    const button = $("#replanBtn");
    button.disabled = true;
    button.textContent = "Re-planning…";
    try {
      const response = await fetch("/api/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...req, budget, guests }),
      });
      if (!response.ok) throw new Error(`Server returned ${response.status}`);
      const newPlan = await response.json();
      const oldPlan = state.final;
      state.previousFinal = oldPlan;
      state.final = newPlan;
      renderResults(newPlan);
      renderDiffCard(oldPlan, newPlan, "#whatIfDiff");
      toast("Re-plan complete — the diff is below.");
    } catch (error) {
      toast(`Could not re-plan: ${error.message}`);
      button.disabled = false;
      button.textContent = "Re-plan with the trio";
    }
  });
}

function renderDiffCard(before, after, target) {
  const el = $(target);
  if (!el || !before || !after) return;
  const currency = after.request.currency;
  const beforeMap = new Map(before.final.budget.map((b) => [b.category, b.amount]));
  const afterMap = new Map(after.final.budget.map((b) => [b.category, b.amount]));
  const categories = Array.from(new Set([...beforeMap.keys(), ...afterMap.keys()]));
  const changes = categories
    .map((category) => ({
      category,
      before: beforeMap.get(category) || 0,
      after: afterMap.get(category) || 0,
    }))
    .filter((line) => Math.abs(line.after - line.before) >= 1)
    .sort((a, b) => Math.abs(b.after - b.before) - Math.abs(a.after - a.before))
    .slice(0, 7);

  const beforeTasks = new Set(before.final.checklist.map((c) => c.task));
  const afterTasks = new Set(after.final.checklist.map((c) => c.task));
  const added = [...afterTasks].filter((task) => !beforeTasks.has(task)).length;
  const removed = [...beforeTasks].filter((task) => !afterTasks.has(task)).length;

  const lines = changes.length
    ? changes.map((line) => {
        const delta = line.after - line.before;
        const cls = delta > 0 ? "diff-up" : "diff-down";
        return `<li>${escapeHtml(line.category)}: ${formatMoney(line.before, currency)} → ${formatMoney(line.after, currency)} <span class="${cls}">(${delta > 0 ? "+" : "−"}${formatMoney(Math.abs(delta), currency)})</span></li>`;
      }).join("")
    : "<li>No budget line changes.</li>";

  el.innerHTML = `<div class="diff-card">
    <h4>Re-planned: budget ${formatMoney(before.request.budget, currency)} → ${formatMoney(after.request.budget, currency)} · guests ${before.request.guests} → ${after.request.guests} · score ${before.final_score} → ${after.final_score}</h4>
    <ul class="diff-list">${lines}<li>Checklist: +${added} / −${removed} tasks</li></ul>
  </div>`;
}

/* ----------------------------- saved plans ----------------------------- */

function getSaved() {
  try {
    const value = JSON.parse(localStorage.getItem(SAVED_KEY) || "[]");
    return Array.isArray(value) ? value : [];
  } catch (_) {
    return [];
  }
}

function persistSaved(plans) {
  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify(plans));
    return true;
  } catch (_) {
    toast("Browser storage is full — delete an old saved plan first.");
    return false;
  }
}

function updateSavedCount() {
  $("#savedCount").textContent = getSaved().length;
}

function saveCurrentPlan() {
  if (!state.final) return;
  const plans = getSaved();
  const id = state.final.generated_at;
  const entry = {
    id,
    title: state.final.request.event_name || `${state.final.request.event_type} plan`,
    savedAt: new Date().toISOString(),
    plan: state.final,
  };
  const existing = plans.findIndex((item) => item.id === id);
  if (existing >= 0) plans[existing] = entry;
  else plans.unshift(entry);
  if (persistSaved(plans.slice(0, 15))) {
    updateSavedCount();
    renderSavedList();
    toast("Plan saved in this browser.");
  }
}

function renderSavedList() {
  const plans = getSaved();
  const list = $("#savedList");
  if (!plans.length) {
    list.innerHTML = '<p class="saved-empty">No saved plans yet. Generate one and hit “Save plan”.</p>';
    return;
  }
  list.innerHTML = plans.map((entry) => {
    const req = entry.plan.request;
    return `<div class="saved-item">
      <div class="saved-meta">
        <strong>${escapeHtml(entry.title)}</strong>
        <small>${escapeHtml(formatDate(req.event_date))} · ${escapeHtml(req.guests)} guests · ${escapeHtml(formatMoney(req.budget, req.currency))} · score ${escapeHtml(entry.plan.final_score)}</small>
      </div>
      <div class="saved-actions">
        <button class="button button-outline button-small" data-open="${escapeHtml(entry.id)}" type="button">Open</button>
        <button class="button button-outline button-small" data-delete="${escapeHtml(entry.id)}" type="button">Delete</button>
      </div>
    </div>`;
  }).join("");

  list.querySelectorAll("[data-open]").forEach((button) => {
    button.addEventListener("click", () => {
      const entry = getSaved().find((item) => item.id === button.dataset.open);
      if (!entry) return;
      state.previousFinal = null;
      state.final = entry.plan;
      renderResults(entry.plan);
      $("#savedDialog").close();
      $("#results").scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
  list.querySelectorAll("[data-delete]").forEach((button) => {
    button.addEventListener("click", () => {
      const remaining = getSaved().filter((item) => item.id !== button.dataset.delete);
      persistSaved(remaining);
      updateSavedCount();
      renderSavedList();
    });
  });
}

/* ----------------------------- exports ----------------------------- */

function download(filename, content, type = "text/plain") {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function slug(text) {
  return (text || "event-plan").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 48);
}

function toMarkdown(plan) {
  const req = plan.request;
  const final = plan.final;
  const lines = [];
  lines.push(`# ${req.event_name || req.event_type + " plan"}`);
  lines.push("");
  lines.push(`**Date:** ${req.event_date}  `);
  lines.push(`**Guests:** ${req.guests}  `);
  lines.push(`**Budget:** ${req.budget} ${req.currency}  `);
  if (req.city) lines.push(`**City:** ${req.city}  `);
  lines.push(`**Readiness score:** ${plan.final_score}/100 (${plan.verified ? "code verified" : plan.approved ? "approved" : "open notes"})  `);
  lines.push(`**Generated by:** The Agent Trio on ${plan.provider} (${plan.engine})`);
  lines.push("");
  lines.push("## Verification");
  lines.push("");
  (plan.checks || []).forEach((check) => {
    lines.push(`- [${check.passed ? "x" : " "}] ${check.label} — ${check.detail}`);
  });
  lines.push("");
  if (plan.stress) {
    lines.push(`## Resilience: ${plan.stress.resilience}/100`);
    lines.push("");
    plan.stress.scenarios.forEach((scenario) => {
      lines.push(`- [${scenario.passed ? "x" : " "}] ${scenario.title} — ${scenario.detail}${scenario.mitigation ? ` Mitigation: ${scenario.mitigation}` : ""}`);
    });
    lines.push("");
  }
  lines.push("## Schedule");
  lines.push("");
  lines.push("| Time | Duration | Activity | Owner |");
  lines.push("|---|---|---|---|");
  final.schedule.forEach((item) => {
    lines.push(`| ${item.time} | ${item.duration_min}m | ${item.activity} | ${item.owner || "-"} |`);
  });
  lines.push("");
  lines.push("## Budget");
  lines.push("");
  lines.push("| Category | Share | Amount |");
  lines.push("|---|---|---|");
  final.budget.forEach((item) => {
    lines.push(`| ${item.category} | ${item.percent}% | ${item.amount} ${req.currency} |`);
  });
  lines.push("");
  lines.push("## Checklist");
  lines.push("");
  const groups = {};
  final.checklist.forEach((item) => { (groups[item.category] = groups[item.category] || []).push(item); });
  Object.entries(groups).forEach(([category, items]) => {
    lines.push(`### ${category}`);
    items.forEach((item) => lines.push(`- [ ] ${item.task} _(${item.due}, ${item.priority})_`));
    lines.push("");
  });
  lines.push("## Review history");
  lines.push("");
  plan.reviews.forEach((review, index) => {
    lines.push(`**Review ${index + 1}:** ${review.verdict} · ${review.score}/100 — ${review.summary}`);
    review.issues.forEach((issue) => lines.push(`- [${issue.severity}] ${issue.message} Fix: ${issue.fix}`));
    lines.push("");
  });
  lines.push("## Assumptions");
  lines.push("");
  final.assumptions.forEach((a) => lines.push(`- ${a}`));
  lines.push("");
  lines.push("---");
  lines.push("Generated by The Agent Trio · PromptWars × Syntax Squad");
  return lines.join("\n");
}

async function loadDemo(autoRun = false) {
  try {
    const response = await fetch("/api/sample");
    const sample = await response.json();
    Object.entries(sample).forEach(([key, value]) => {
      const el = $(`#${key}`);
      if (el) el.value = value;
    });
    if (autoRun) startRun(readForm());
  } catch (_) {
    toast("Could not load the demo brief.");
  }
}

function activateTab(tab, moveFocus = false) {
  $$(".tab").forEach((candidate) => {
    const active = candidate === tab;
    candidate.classList.toggle("active", active);
    candidate.setAttribute("aria-selected", String(active));
    candidate.tabIndex = active ? 0 : -1;
  });
  $$(".tab-panel").forEach((panel) => {
    const active = panel.id === `tab-${tab.dataset.tab}`;
    panel.classList.toggle("active", active);
    panel.setAttribute("aria-hidden", String(!active));
  });
  if (moveFocus) tab.focus();
}

/* ----------------------------- init ----------------------------- */

function init() {
  const today = new Date();
  const isoToday = today.toISOString().split("T")[0];
  $("#event_date").min = isoToday;
  $("#event_date").value = new Date(today.getTime() + 30 * 86400000).toISOString().split("T")[0];

  loadConfig();
  updateSavedCount();
  renderSavedList();

  $("#planForm").addEventListener("submit", (event) => {
    event.preventDefault();
    try {
      startRun(readForm());
      $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      toast(error.message);
    }
  });

  $("#demoBtn").addEventListener("click", () => loadDemo(false));
  $("#startBtn").addEventListener("click", () => {
    $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  $("#demoRunBtn").addEventListener("click", () => {
    loadDemo(true);
    $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  $("#savedBtn").addEventListener("click", () => {
    renderSavedList();
    $("#savedDialog").showModal();
  });
  $("#closeSaved").addEventListener("click", () => $("#savedDialog").close());
  $("#savedDialog").addEventListener("click", (event) => {
    if (event.target === $("#savedDialog")) $("#savedDialog").close();
  });

  $("#savePlanBtn").addEventListener("click", saveCurrentPlan);
  $("#replayBtn").addEventListener("click", replayRun);

  $$(".tab").forEach((tab) => {
    tab.addEventListener("click", () => activateTab(tab));
    tab.addEventListener("keydown", (event) => {
      const tabs = $$(".tab");
      const current = tabs.indexOf(tab);
      let next = null;
      if (event.key === "ArrowRight") next = (current + 1) % tabs.length;
      if (event.key === "ArrowLeft") next = (current - 1 + tabs.length) % tabs.length;
      if (event.key === "Home") next = 0;
      if (event.key === "End") next = tabs.length - 1;
      if (next !== null) {
        event.preventDefault();
        activateTab(tabs[next], true);
      }
    });
  });

  $("#exportMd").addEventListener("click", () => {
    if (!state.final) return;
    download(`${slug(state.final.request.event_name || state.final.request.event_type)}.md`, toMarkdown(state.final), "text/markdown");
  });
  $("#exportJson").addEventListener("click", () => {
    if (!state.final) return;
    download(`${slug(state.final.request.event_name || state.final.request.event_type)}.json`, JSON.stringify(state.final, null, 2), "application/json");
  });
  $("#printBtn").addEventListener("click", () => window.print());

  window.addEventListener("scroll", () => {
    $("#nav").classList.toggle("scrolled", window.scrollY > 24);
  }, { passive: true });
}

document.addEventListener("DOMContentLoaded", init);