# PRODUCT — Investment Decision Engine

## Vision
An invariant-first decision-support engine that turns market signals, personal
budgets, and structured judgement into auditable financial actions. It is built
for humans who already make money decisions today but lack a deterministic
substrate to test, replay, and stress those decisions before capital moves.

The engine is opinionated: every decision must be **idempotent**, **replayable
from event log**, **bounded by a budget**, and **explainable via metadata**.
Returns are not the only KPI — invariant-violation count is treated as a
release-blocking defect.

---

## Personas

### 1. Retail trader / individual investor (Riya)
- Mix of brokerage + 401k + crypto, 3–10 trades/week.
- Pain: no kill-switch when conviction collides with drawdown; cannot replay
  "what would I have done last March?" on her own playbook.
- Wins with: `coding_loop_base` (idempotent /decide), `decision_gym`
  (judgement reps with feedback), `failure_injection_harness`
  (drawdown-brake drills before real losses).

### 2. Portfolio manager (Marcus, $200M AUM, multi-asset)
- Runs a team; needs audit trail for LP letters and compliance.
- Pain: decisions live in Slack threads and Bloomberg chats; no signal-to-fill
  attribution; model-decay invisible until quarter-end review.
- Wins with: `pre_IPO_move_trigger` (codified trigger ladders),
  observability stack (Prometheus + decision_events stream),
  release gates (backtest + invariant tests block bad pushes).

### 3. Quant strategist (Jin)
- Owns signals; needs to ship a new strategy without breaking three older ones.
- Pain: no shared invariant suite, every strategy reimplements risk caps,
  failure modes only surface in production.
- Wins with: invariant-first contract, `failure_injection_harness` for
  chaos-style regime tests, `wealth_empire_planner` for multi-horizon
  policy composition.

---

## Feature pillars

| Pillar | What it is | Primary persona |
|---|---|---|
| `coding_loop_base` | Idempotent `/decide` engine with rule policy, budget state, event stream. The substrate everything else binds to. | All |
| `decision_gym` | Replay-driven judgement trainer: feed historical contexts, score the user's hypothetical decision vs the engine. | Riya, Jin |
| `failure_injection_harness` | Chaos harness — injects state-store latency, budget exhaustion, partial outages — to prove invariants hold under stress. | Marcus, Jin |
| `pre_IPO_move_trigger` | Pre-defined trigger ladders for illiquid / event-driven moves (lockup expiry, S-1 filing, secondary windows). | Marcus, Riya |
| `wealth_empire_planner` | Long-horizon goal planner — composes per-decision outputs into household-level allocations and tax-aware glidepaths. | Riya, Marcus |

---

## Financial KPIs

These are the metrics every release is measured against. **HTTP-layer KPIs
are measured live** by the load test; **portfolio KPIs are projected from
backtest runs** (see PERFORMANCE.md for the split).

### Return / risk
- **Sharpe ratio** (rolling 90d & 1y) — target ≥ 1.2 on the default
  multi-asset policy; release-blocking if rolling 90d Sharpe drops > 30%
  vs prior release on the canary backtest.
- **Max drawdown** — target ≤ 15% on default policy; > 20% in backtest
  trips the drawdown-brake invariant and blocks release.
- **Calmar (return / max drawdown)** — secondary, target ≥ 0.8.
- **Hit rate** — % of /decide actions that match the labelled
  "good action" in the gym replay set; target ≥ 55%.

### Operational
- `/decide` p99 latency: < 100ms (live HTTP measurement).
- `/decide` availability: ≥ 99.95% (error budget 0.05%).
- Invariant violations per 10k decisions: **0** is the only acceptable value.
- Idempotency replay correctness: 100% — identical request_id ⇒ identical
  decision_id and action.

### Cost
- Budget overrun rate (decisions that exceed the budget guardrail): 0.
- Model decay alert: triggered when 30d Sharpe drops > 2σ below trailing
  1y mean.
