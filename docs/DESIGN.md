# investment-decision-engine — Design Doc

Companion to `PROPOSAL.md`. Covers the four engineering anchors:
**(1) Financial KPIs (SLOs)** · **(2) Interface** · **(3) Module map** · **(4) Key design decisions**.

## 1. Financial KPIs (SLOs / SLIs)

Latency-only SLOs do not capture whether an investment decision engine is actually doing its job. The targets below are financial-first; latency is one input among several.

| Tier | Metric | Target | Measurement | Error budget | Alert at |
|---|---|---|---|---|---|
| Decision quality | Sharpe of routed decisions (walk-forward backtest) | ≥ 1.5 | `decision_sharpe{window="252d"}` over backtest replay of `decisions` event log | quarterly review | Sharpe < 1.0 for 30 days rolling |
| Decision quality | Max drawdown (decision-driven equity curve) | < 15% | `decision_drawdown_max` from replay of `/admin/decision_events` | hard cap | drawdown > 10% for 5 trading days |
| Decision latency | Signal-to-decision p99 | < 100 ms | `http_request_duration_seconds{path="/decide",quantile="0.99"}` | 0.1% of requests | p99 > 100 ms for 10 min |
| Backtest | Backtest p99 wall-clock | < 30 s | `backtest_duration_seconds{quantile="0.99"}` (decision_gym replay job) | nightly run | > 60 s for two consecutive nightly runs |
| Auditability | Decision-trace audit lag (commit → `/admin/decision_events`) | < 5 s | `max(now - decisions.last_appended_ts)` | 0.1% of decisions | > 30 s for 5 min |
| Reliability | Failure-injection coverage | ≥ 80% scenarios passed | `failure_harness_scenarios_passed / failure_harness_scenarios_total` from `run_harness.py` | weekly run | < 70% for 2 consecutive runs |
| Availability | `/decide` success rate | ≥ 99.95% | `1 - rate(http_requests_total{path="/decide",status=~"5.."}[5m]) / rate(http_requests_total{path="/decide"}[5m])` | 21 min / month | < 99.5% for 5 min |
| Saturation | CPU utilisation | < 80% sustained | `rate(process_cpu_seconds_total[1m])` | — | > 90% for 10 min |

**SLO derivation.**
- Sharpe ≥ 1.5 and max drawdown < 15% are the operator's personal risk-budget — anything below is worse than a passive 60/40 portfolio after fees.
- p99 signal-to-decision 100 ms keeps the engine off the critical path for any human-supervised trade and well inside an interactive `/decide` loop.
- Backtest p99 < 30 s is what makes "tighten the rule, re-run, commit" a viable inner loop in the coding-loop drill.
- Audit lag < 5 s makes the `decisions` stream usable as a live tape, not a postmortem artifact.
- 99.95% availability is two-9s above the noise floor of a single-node deployment with k8s rolling restarts.

## 2. Interface

### 2.1 REST API (live, from `coding_loop_base.app.main`)

| Method | Path | Purpose | Request | Response | Errors |
|---|---|---|---|---|---|
| GET  | `/health`                | Liveness                                  | —                                                   | `{"ok": true}`                                                    | 5xx on crash |
| POST | `/seed/budget`           | Seed per-subject budget into state store | `{"subject_id": str, "budget": float}`              | `{"ok": true}`                                                    | 422 validation |
| POST | `/admin/state_delay`     | Inject artificial state-store latency (chaos hook) | `{"delay_ms": int}`                       | `{"ok": true, "delay_ms": int}`                                   | 422 |
| GET  | `/admin/decision_events` | Replay/audit decision stream             | —                                                   | `{"events": [...]}`                                               | — |
| POST | `/decide`                | Primary decision endpoint (idempotent)   | `{"request_id": str, "subject_id": str, "context": dict}` + `Idempotency-Key` header | `{"cached": bool, "decision_id": str, "action": str, "score": float, "metadata": dict}` | 422 validation, 5xx policy crash |
| GET  | `/metrics`               | Prometheus exposition (added by observability.py) | —                                          | text/plain                                                        | — |
| GET  | `/ready`                 | Readiness (added by observability.py)    | —                                                   | `{"ready": true, "deps": {}}`                                     | 503 |

Full schema: served by FastAPI at `GET /openapi.json` and `GET /docs` (Swagger UI), port 9001.

### 2.2 CLI / Make interface

The Makefile is the operator surface for non-HTTP workflows. Targets:

| Target | Purpose |
|---|---|
| `make venv`        | Create `.venv` and install `requirements.txt` |
| `make run-api`     | `uvicorn coding_loop_base.app.main:app --reload --port 9001` |
| `make run-harness` | `python failure_injection_harness/run_harness.py --base-url http://localhost:9001` |
| `make docker-build`| Build the production container image |
| `make up` / `make down` | Local docker-compose stack (api + Prometheus + Grafana) |
| `make load`        | Run locust SLO gate against a running API |
| `make sim`         | Run Poisson + diurnal traffic simulator |
| `make k8s-up`      | Apply `deploy/k8s/deployment.yaml` to current kubectl context |
| `make dash`        | Open Grafana dashboard URL |
| `make smoke`       | Single end-to-end `curl` smoke test against `/health` and `/decide` |

### 2.3 Event interface

| Topic / Stream | Direction | Schema | Partition key | Retention |
|---|---|---|---|---|
| `decisions` | out (in-process append, exposed via `/admin/decision_events`) | `{decision_id, subject_id, action, score, metadata, ts}` | `subject_id` | in-memory in v1; pluggable durable store in v2 |

### 2.4 Backwards-compatibility policy

- Additive only within a major version (new optional fields OK on `DecideIn.context`).
- Deprecation window: 1 release / 90 days for any field on `/decide` request or response.
- Breaking changes go via `/v2/` prefix.

## 3. Module map

The whole engine is one project; the top-level layout is five sub-modules with a strict dependency direction:

```
investment_decision_engine/
├── coding_loop_base/            # FastAPI app — invariant-first decision loop (port 9001)
│   └── app/
│       ├── main.py              # FastAPI wiring (live endpoints in §2.1)
│       ├── service.py           # DecisionEngine + RulePolicy
│       ├── state_store_memory.py# In-memory state store (chaos-injectable delay)
│       └── common.py            # DecisionRequest / IdempotencyStore
├── decision_gym/                # Judgment reps — graded scenarios + replay
├── failure_injection_harness/   # Reality reps — chaos scenarios against /decide
├── pre_IPO_move_trigger/        # Rule-based signal aggregation for concentrated single-name risk
├── wealth_empire_planner/       # Long-horizon allocation planner
├── monitoring/                  # observability.py, prometheus.yml, grafana/
├── loadtest/                    # locustfile.py, traffic_simulator.py
└── deploy/                      # Dockerfile, docker-compose.yml, k8s/deployment.yaml
```

| Module | Responsibility | Stable contract | Notes |
|---|---|---|---|
| `coding_loop_base`           | The decision loop. FastAPI app, `DecisionEngine`, idempotency, state store. | HTTP surface in §2.1; `DecisionRequest` / `DecisionResult` shapes. | The only module that exposes a network port. |
| `decision_gym`               | Replayable scenarios with graded judgments; backtest harness over the decision event log. | `Scenario` schema, replay CLI. | Imports `coding_loop_base` to reuse the live engine. |
| `failure_injection_harness`  | Catalogue of failure scenarios run against a running API (chaos drills). | `--base-url` CLI, scenario JSON shape. | Drives `/admin/state_delay` and observes invariant violations. |
| `pre_IPO_move_trigger`       | Aggregates lockup, vesting, tax, and market-regime signals into a single rule-based trigger for pre-IPO equity decisions. | Trigger function signature + signal schema. | Consumes `/decide` as a client; does not host an endpoint in v1. |
| `wealth_empire_planner`      | Long-horizon allocation planner; emits proposed allocations as decision contexts. | Planner output shape. | Calls `/decide` for each proposed allocation. |
| `monitoring/observability.py`| Prometheus metrics + OTel tracing wiring. | Metric names + labels. | Installed by `coding_loop_base/app/main.py` via `install_observability(app, service_name="investment-decision-engine")`. |

Dependency direction: `wealth_empire_planner`, `pre_IPO_move_trigger`, `decision_gym`, `failure_injection_harness` → `coding_loop_base` (via HTTP). No back-edges. `monitoring` is leaf-only.

## 4. Key design decisions (ADR-lite)

### ADR-001 — Invariant-first coding loop

- **Context.** Investment-decision code dies from silent invariant drift (position-size rule "forgotten" after a refactor, idempotency lost when a retry path is added). Test-after-the-fact catches almost none of these.
- **Options considered.**
  1. Pure TDD with mocked policy.
  2. Property-based testing on `DecisionEngine.decide`.
  3. Invariant-first coding loop: write the invariant ("score is bounded", "same `request_id` → same decision", "budget never goes negative") *before* the implementation, run it as both a unit assertion and a runtime check on every `/decide` call.
- **Decision.** Option 3. Invariants live next to the code that must satisfy them and run in production behind a feature flag.
- **Trade-off accepted.** ~5–10% latency overhead in production from runtime invariant checks; flag-gated for the hottest paths.
- **Reversal cost.** Low — invariants are pure functions; flipping them off is a config change.

### ADR-002 — Failure injection over passive monitoring

- **Context.** Passive monitoring tells you the engine broke *after* a real decision was lost. For a personal capital allocator, that is too late.
- **Options considered.**
  1. Passive Prometheus alerts only.
  2. Synthetic probes hitting `/decide` with canned contexts.
  3. Active failure-injection harness that exercises `/admin/state_delay`, drops responses, and replays adverse scenarios against a running API.
- **Decision.** Option 3 (with option 1 retained as a backstop).
- **Trade-off accepted.** Maintaining a scenario library; risk of harness false positives if scenarios drift from reality.
- **Reversal cost.** Low — harness is out-of-process and runs on a cron.

### ADR-003 — Decision gym with judgment reps

- **Context.** A working engine still produces bad decisions if the rules encode bad judgment. We need a way to grade the *policy*, not just the *plumbing*.
- **Options considered.**
  1. Backtest-only validation.
  2. Manual paper-trading journal.
  3. `decision_gym`: a corpus of historical scenarios with known good/bad outcomes, replayed against the live `DecisionEngine` and graded.
- **Decision.** Option 3. Backtest stays as the quantitative gate; gym is the qualitative gate.
- **Trade-off accepted.** Curating the scenario corpus is ongoing work; risk of scenario over-fitting.
- **Reversal cost.** Medium — scenario corpus is the moat; throwing it away resets the calibration.

### ADR-004 — Pre-IPO trigger via rule-based signal aggregation

- **Context.** Pre-IPO decisions (exercise / sell / hold concentrated equity) are rare, irreversible, and heavily path-dependent on lockup, tax bracket, and macro regime. Black-box ML on n≈5 personal decisions is malpractice.
- **Options considered.**
  1. ML model over public pre-IPO outcomes.
  2. Pure operator judgment (status quo).
  3. Rule-based signal aggregation: each signal (lockup status, vesting cliff, tax-year boundary, market regime, sector beta) is a transparent rule that emits a score; aggregated score feeds `/decide`.
- **Decision.** Option 3.
- **Trade-off accepted.** Rule weights are hand-tuned and need periodic recalibration; no learning from new outcomes without operator intervention.
- **Reversal cost.** Low — each signal is independently swappable; replacing one with an ML scorer is a localised change.

## 5. Failure modes & mitigations

| Failure | Detection | Mitigation | Owner |
|---|---|---|---|
| State-store latency spike (cold cache, GC pause) | `http_request_duration_seconds{path="/decide"}` p99 alert | `/admin/state_delay`-tested fallback path; circuit-breaker around state reads | service |
| Idempotency drift (same `request_id` → different decision) | Runtime invariant assertion in `DecisionEngine.decide` | Hard fail + log; `IdempotencyStore` is the single source of truth | service |
| Policy crash (uncaught exception in `RulePolicy`) | 5xx rate on `/decide` | Wrap policy call, emit `action="abstain"` with `metadata={"error": ...}` | service |
| Decision stream loss (in-memory store lost on restart) | Gap detector comparing `/admin/decision_events` to upstream log | v2: durable append-only store; v1: scheduled snapshot every 60s | platform |
| Regime shift invalidating rules | Sharpe drop in walk-forward gym replay | Page on Sharpe < 1.0 / 30d; trigger gym recalibration | ML / operator |
| Failure-injection harness false negative | Coverage metric stagnates | Quarterly scenario-library review; require new scenario for every new outage | service |

## 6. Open questions

- Durable decision log: SQLite vs append-only file vs Kafka? Driven by retention + replay-speed targets.
- Multi-account / multi-portfolio segmentation: model as separate `subject_id`s or as a tenancy axis on the engine?
- How to keep `decision_gym` scenario corpus from drifting toward operator's blind spots — adversarial scenario generation?

---
*Last updated: 2026-05-21. Owner: di.wang2020@gmail.com.*
