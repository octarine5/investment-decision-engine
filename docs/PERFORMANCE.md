# PERFORMANCE — Investment Decision Engine

Two-layer report. The HTTP layer is **measured** by `loadtest/locustfile.py`
against a live `coding_loop_base` instance. The portfolio / financial KPIs
(Sharpe, drawdown, hit-rate) are **projected** — they require a backtest
harness run that is not yet wired up. They are clearly marked below.

---

## 1. HTTP layer (measured, real)

### 1.1 Run configuration
- Host: `uvicorn app.main:app --host 127.0.0.1 --port 9001`
- Build: observability wired via `monitoring.observability.install_observability`
  (Prometheus `/metrics` + `/ready` endpoints active)
- Locust: `-u 20 -r 5 -t 30s --headless`
- Task mix (locustfile.py): /decide 40, /decide replay 8, /admin/decision_events
  10, /seed/budget 3, /admin/state_delay 1, /health 2
- Date of run: 2026-05-21

### 1.2 SLO targets (from DESIGN.md)
| Metric | Target | Result | Verdict |
|---|---|---|---|
| `/decide` p99 latency | < 100 ms | **77 ms** | PASS |
| `/decide` error rate | < 0.05% | **0.00%** | PASS |
| Aggregate availability | ≥ 99.95% | 100.00% | PASS |

### 1.3 Aggregate results
| Endpoint | Reqs | Fail% | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|
| POST /decide | 776 | 0.00 | 10 | 52 | **77** | 103 |
| POST /decide (replay) | 166 | 0.00 | 10 | 57 | 79 | 98 |
| GET /admin/decision_events | 210 | 0.00 | 27 | 60 | 77 | 85 |
| POST /seed/budget | 58 | 0.00 | 6 | 40 | 47 | 46 |
| POST /admin/state_delay | 22 | 0.00 | 3 | 17 | 18 | 17 |
| GET /health | 40 | 0.00 | 2 | 24 | 28 | 27 |
| **Aggregated** | **1312** | **0.00** | **11** | **52** | **77** | **103** |

Throughput: 44.2 rps aggregate, 26.1 rps on the `/decide` hot path,
sustained for the full 30 s window.

### 1.4 Observations
- `/decide` p99 grew from 16 ms (initial run before payload fix) to 77 ms
  once we removed the 500-error fast path. The 500-on-string-`signal` was a
  pre-existing schema mismatch between the load test (sent string labels)
  and `RulePolicy.decide()` (calls `float()` on `signal`); fixed by sending
  a numeric `signal` with the categorical label moved to `signal_label`.
- `/admin/decision_events` is the second-hottest endpoint and grows
  linearly with event log size — payload reached ~188 KB by end of run.
  Replace the in-memory list with a paginated, capped buffer before
  any sustained-traffic deployment.
- Idempotency-replay path is statistically indistinguishable from cold
  path (10 ms vs 10 ms median), suggesting the cache hit returns through
  the same JSON serialisation cost — fine for now.
- Observability overhead is invisible at this load (single-digit ms p50).

### 1.5 Reproduction
```bash
cd coding_loop_base
uvicorn app.main:app --host 127.0.0.1 --port 9001 &
cd ../loadtest
locust -f locustfile.py --headless -u 20 -r 5 -t 30s \
       --host http://127.0.0.1:9001 --csv /tmp/ide_perf
```

---

## 2. Financial KPIs (projected, needs backtest run)

The metrics below come from the **release-gate targets in SDLC §2.2** and
PRODUCT.md. They cannot be measured by the HTTP load test — they require
running the policy over a labelled price-series backtest set
(2018–2024 daily bars). That harness is **not yet wired up** in this
repository; the numbers here are targets, not observations.

| Metric | Target | Status | How it will be measured |
|---|---|---|---|
| Sharpe (1y rolling) | ≥ 1.2 default policy | projected | Backtest harness over canary set |
| Max drawdown | ≤ 15% (block at 20%) | projected | Same |
| Calmar | ≥ 0.8 | projected | Derived: return / max drawdown |
| Hit rate vs gym labels | ≥ 55% | projected | `decision_gym` replay scoring |
| Budget overrun events | 0 | projected | Invariant test gate + prod counter |
| Model decay alert | none / quarter | projected | Prometheus rule on 30d vs 1y Sharpe |

### 2.1 Next steps to make the financial KPIs real
1. Land `decision_gym/backtest_runner.py` that drives `RulePolicy` over a
   parquet of `(ts, subject_id, context, label_action, label_return)`.
2. Emit a `backtest_report.json` with the six metrics above.
3. Wire that file into CI as the **Backtest Gate** (SDLC §2.2).
4. Re-issue this document with section 2 marked "measured".
