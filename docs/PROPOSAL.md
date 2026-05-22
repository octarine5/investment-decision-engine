# investment-decision-engine — Proposal

> One-pager that answers: who needs this, how big is the prize, what infra leverage does the design unlock.

## 1. Business use case

**Problem.** Discretionary and quant-leaning investors today stitch decisions together from spreadsheets, Jupyter notebooks, broker UIs, and ad-hoc Python. The result is slow turnaround, no audit trail, brittle invariants ("did I really apply my position-sizing rule?"), and reality-blind backtests that ignore the failure modes that actually destroy returns (data outages, broker hiccups, regime shifts). When the market moves, the operator is the bottleneck and the system has no memory of how the last 100 similar decisions played out.

**Primary users / consumers.** Solo quant operators, family-office decision desks, pre-IPO employees managing concentrated single-name risk, and small fund PMs who want a reproducible decision pipeline without standing up a full OMS/EMS stack. Internally: anyone running the three decision drills (judgment reps, invariant-first coding reps, failure-injection reps).

**Existing alternatives.**
- Spreadsheets + manual rebalancing — no invariants, no replay, no audit.
- Backtrader / Zipline / QuantConnect — strong backtest, but no opinionated decision-loop primitives, no failure-injection harness, no judgment-gym.
- Bloomberg PORT / Aladdin — enterprise priced, opaque, not programmable by the operator.
- Bespoke notebooks — works for one trade, dies under operational load.

**Success criteria (12-month).**
- 100% of personal/desk decisions routed through `/decide` with idempotent decision IDs and a replayable audit log.
- Backtest cycle time cut from ~1 day to <15 min for a 5-year, daily-bar universe of 500 names.
- Failure-injection coverage ≥80% of catalogued failure scenarios passing without breaking invariants.
- Decision-Sharpe of routed signals ≥ 1.5 in walk-forward backtest.

## 2. Opportunity sizing

| Layer | Definition | Value | Source / Assumption |
|---|---|---|---|
| **TAM** | Quant-trading & decision-tooling software market | $15B by 2028 | Quant infra + algo-trading platforms CAGR ~12% (Mordor / MarketsandMarkets blended estimate, internal extrapolation from 2024 ~$9B base). |
| **SAM** | Portfolio decision-platform segment (programmable, audit-grade, single-operator to small-fund) | $3B | ~20% of TAM, filtered to teams of 1–25 that won't buy Aladdin and have outgrown spreadsheets. |
| **SOM** | Realistically capturable in 3 years | $30M | ~1% of SAM at GTM via dev-forward distribution (GitHub, technical writeups, niche communities), ARPU ~$1.5k/yr × 20k seats. |
| **Internal value** | Decision quality + operator-hours saved | $0.4M/yr (single-operator) | 6 hrs/week reclaimed @ blended $250/hr + tail-risk avoided via invariants and injected-failure drills. |

**Demand signal.** Three internal drills (Decision Gym, Coding Loop, Failure Injection) already in continuous use; pre-IPO trigger module derived from real concentrated-stock decisions; wealth-empire planner reused across multiple personal portfolios.

## 3. Infra performance boost (quantified)

Baseline = spreadsheet / notebook / manual workflow. Target = what this engine unlocks.

| Metric | Baseline | Target (this service) | Δ | How |
|---|---|---|---|---|
| Decision throughput (decisions / operator-day) | ~15 (manual) | ~300 | +20× | `/decide` endpoint with idempotency, rule-policy engine, and decision-trace store. |
| Backtest cycle (5y × 500 names) | ~1 day (spreadsheet) | <15 min | -98% | Vectorised decision replay over event log, parallel scenario sweep in decision_gym. |
| Signal-to-trade lag (p99) | ~500 ms (manual) → minutes | <100 ms | -80% | In-process `RulePolicy.decide`, memory state store, no broker round-trip in decision path. |
| Backtest p99 wall-clock | hours (spreadsheet) | <30 s | -99% | Pre-indexed event store + invariant-first coding loop avoids rerunning entire pipeline. |
| Decision-trace audit lag | end-of-day (CSV) | <5 s | -99% | Stream-append `decisions` event log served from `/admin/decision_events`. |
| Failure-coverage (scenarios passed) | 0% (untested) | ≥80% | + | failure_injection_harness runs catalogued chaos scenarios against `/decide`. |
| Availability | n/a (manual) | 99.95% | + | Stateless FastAPI + idempotent writes + k8s rolling deploy + readiness gates. |

**Why these numbers are achievable.**
- The decision path is a pure function of `(policy, state, context)` — invariant-first coding loop forces the slow paths (I/O, broker) out of the hot path.
- Backtest replay reuses the same `DecisionEngine` as live, so 1 ms/decision × 500 names × 1260 days ≈ 10 min, well inside the 15-min budget.
- Failure-injection harness already exists (`failure_injection_harness/run_harness.py`) — coverage scales linearly with the scenario library, not with new code.

## 4. Risk & non-goals

- **Non-goals.** No order execution / broker integration in v1 — engine emits decisions, an external adapter places trades. No options/derivatives Greeks engine in v1. No multi-tenant SaaS — single-operator deployment only.
- **Top risks.** Data-feed quality (garbage in → garbage decisions); regime shift invalidating the rule policy faster than the failure-injection harness flags it; over-fitting decision_gym judgment reps to historical regimes.
- **Migration cost.** Operator needs to encode their existing rules as `RulePolicy` entries (~1 day) and seed budget state — backwards-compatible with manual overrides via `/decide` context payload.

## 5. Decision asks

- [ ] Headcount: 1 eng (owner) for 3 months to close the production-readiness gaps catalogued in `docs/DESIGN.md`.
- [ ] Budget: ~$1.5k / yr for infra (single k8s node + Prometheus + Grafana + market-data feed pass-through).
- [ ] Cross-team dependency: market-data adapter (out of scope for this repo; consumer of `/decide`).

---
*Last updated: 2026-05-21. Owner: di.wang2020@gmail.com.*
