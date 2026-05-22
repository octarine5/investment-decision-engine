# SDLC — Investment Decision Engine

This document defines how code, models, and strategies move from a laptop to
production capital decisions. Every gate below is automated; manual overrides
require a named approver and are logged to the decision_events stream.

---

## 1. Branching model

Trunk-based with short-lived branches.

| Branch | Purpose | Lifetime | Protected? |
|---|---|---|---|
| `main` | Always-deployable. Backtest-passing, invariant-clean. | Permanent | Yes — no direct push, PR + 2 reviewers + green CI. |
| `feat/<ticket>` | Single feature or signal. | < 5 days | No |
| `fix/<ticket>` | Bug or invariant-regression fix. | < 2 days | No |
| `strategy/<name>` | New strategy or policy under evaluation. Allowed to fail backtest gate while gated behind a feature flag. | Until promoted or killed | No |
| `release/<yyyy.mm.dd>` | Cut for a calendar release; only cherry-picks. | ~3 days | Yes |
| `hotfix/<ticket>` | Production incident. Branches from current release tag. | < 24h | Yes |

Naming: `<type>/<jira-id>-<slug>`, e.g. `feat/IDE-142-pre-ipo-trigger`.

---

## 2. CI/CD pipeline

Each PR runs the pipeline below. **Backtest gate** and **invariant test gate**
are release-blocking; the other stages are advisory unless they fail hard.

```
┌───────────┐   ┌───────────┐   ┌──────────────┐   ┌──────────────┐   ┌──────────────┐   ┌─────────┐
│ lint+type │ → │ unit+prop │ → │ INVARIANT    │ → │ BACKTEST     │ → │ load (locust)│ → │ deploy  │
│ (ruff,mypy)│   │ (pytest)  │   │ GATE (block) │   │ GATE (block) │   │ p99 < 100ms  │   │  (canary)│
└───────────┘   └───────────┘   └──────────────┘   └──────────────┘   └──────────────┘   └─────────┘
```

### 2.1 Invariant test gate
Runs the full invariant suite over `failure_injection_harness` scenarios:
- Idempotency: same request_id ⇒ identical decision_id.
- Budget guardrail: no decision exceeds the seeded budget.
- Drawdown brake: synthetic 25% drawdown forces action == HOLD.
- State-store delay (chaos): up to 200ms injected delay, no invariant
  violation, no duplicate decision.
Pass criterion: **0 violations across 100k synthetic requests.**

### 2.2 Backtest gate
Runs the candidate policy against the canary backtest set (2018–2024 daily
bars across the default universe).
Pass criteria:
- Sharpe (1y rolling, end of window) ≥ 1.0
- Max drawdown ≤ 20%
- No more than 5% degradation vs `main` on either metric.
- Calmar ≥ 0.6.
Fail ⇒ PR blocked; only override is `strategy/*` branches behind a flag.

### 2.3 Load gate
`locust -u 200 -t 6m` against the candidate build. SLO: p99 `/decide` < 100ms,
error rate < 0.05%.

---

## 3. Release flow

1. **Cut**: from green `main`, create `release/<date>`. Tag candidates as
   `vYYYY.MM.DD-rc<n>`.
2. **Canary**: deploy to canary fleet (5% traffic shadow + 1% live) for ≥ 24h.
   Monitor live Sharpe (paper portfolio), p99 latency, invariant counter.
3. **Promote**: if canary KPIs hold (Sharpe within 1σ of expected, 0 invariant
   violations), promote to 100%. Tag `vYYYY.MM.DD`.
4. **Hold-back**: previous tag stays warm for 7 days for instant rollback.
5. **Rollback trigger**: any of — invariant violation in prod, /decide error
   rate > 0.05% for 10 min, drawdown brake fires unexpectedly, budget
   overrun event. Rollback is one command; no approval needed.

---

## 4. Runbook

### 4.1 Signal drift
**Symptom**: `decision_gym` hit-rate drops > 5pp over 7 rolling days, or
prediction distribution KS-stat vs training > 0.2.
1. Page on-call quant.
2. Freeze affected signal — flip feature flag `signal.<name>.enabled=false`.
3. Re-run backtest with last 30 days appended; compare to release backtest.
4. If degradation confirmed, roll the affected policy back to previous tag.
5. Open `strategy/<name>-retrain` branch; do not unfreeze until invariant
   + backtest gates pass on fresh data.

### 4.2 Model decay
**Symptom**: rolling 30d Sharpe > 2σ below trailing 1y mean **or** Calmar
drops below 0.5.
1. Auto-alert fires (`model_decay` Prometheus rule).
2. Reduce position size globally via `wealth_empire_planner` risk-scalar
   to 0.5x while investigating.
3. Run feature-importance diff vs training snapshot. If top-3 features
   shifted, treat as drift (4.1).
4. If features stable but performance degraded → regime change. Escalate
   to portfolio manager, consider policy swap.

### 4.3 Budget overrun
**Symptom**: invariant counter `budget_overrun_total` > 0 (must be 0).
1. **Immediate**: kill-switch via `POST /admin/state_delay {delay_ms: 0}`
   then disable `/decide` at the gateway. This is P0.
2. Pull the offending `decision_id` from `/admin/decision_events`.
3. Replay against current `main` to confirm reproducibility — if it
   reproduces, the invariant has a hole; ship a hotfix.
4. Audit all decisions in the same 5-min window for similar overrun.
5. Notify compliance; file post-mortem within 48h.
6. Add a regression test to the invariant suite **before** re-enabling.
