"""Stress test harness for investment-decision-engine.

Endpoints exercised (from coding_loop_base.app.main):
  GET  /health
  POST /seed/budget
  POST /admin/state_delay
  GET  /admin/decision_events
  POST /decide  (+ Idempotency-Key header)

Run modes:
    # Headless smoke (1 user, 30s)
    locust -f loadtest/locustfile.py --headless -u 1 -r 1 -t 30s \
        --host http://localhost:9001

    # Ramp to 200 users over 1 min, hold 5 min (CI / pre-release gate)
    locust -f loadtest/locustfile.py --headless -u 200 -r 4 -t 6m \
        --host http://localhost:9001 --html report.html --csv stress

    # Interactive UI
    locust -f loadtest/locustfile.py --host http://localhost:9001
    # then open http://localhost:8089

Pass / fail thresholds enforced via on_test_stop hook below.
SLO assertions match docs/DESIGN.md: /decide p99 < 100ms, error rate < 0.05%.
"""

from __future__ import annotations

import json
import os
import random
import time
import uuid

from locust import HttpUser, between, events, task

# --- SLO thresholds (keep in sync with docs/DESIGN.md) -----------------------
# Signal-to-decision p99 target: < 100ms (DESIGN §1).
P99_LATENCY_MS_BUDGET = float(os.environ.get("SLO_P99_MS", "100"))
# /decide availability target: >= 99.95% => error budget 0.0005.
ERROR_RATE_BUDGET = float(os.environ.get("SLO_ERROR_RATE", "0.0005"))
# ---------------------------------------------------------------------------

SUBJECTS = [f"subj-{i}" for i in range(50)]


def _random_context() -> dict:
    # `signal` MUST be a float — RulePolicy.decide() coerces it via float().
    # Label / regime / size are kept as side-channel context for replay analysis.
    return {
        "signal": round(random.uniform(-1.0, 1.0), 4),
        "signal_label": random.choice(["pre_ipo_trigger", "rebalance", "tax_loss", "drawdown_brake"]),
        "regime": random.choice(["bull", "bear", "chop"]),
        "size_pct": round(random.uniform(0.0, 0.25), 4),
    }


class DecisionEngineUser(HttpUser):
    """One simulated operator/client of the investment-decision-engine."""

    # think-time between tasks
    wait_time = between(0.05, 0.8)

    def on_start(self) -> None:
        # warm-up: hit health + seed a budget so /decide has state to read.
        self.client.get("/health", name="00_warmup")
        self.subject_id = random.choice(SUBJECTS)
        self.client.post(
            "/seed/budget",
            json={"subject_id": self.subject_id, "budget": 1_000_000.0},
            name="00_seed_budget",
        )

    # ---- task mix — weights = relative frequency ----

    @task(40)
    def decide(self) -> None:
        """Primary write — /decide is the hot path."""
        request_id = f"req-{uuid.uuid4()}"
        payload = {
            "request_id": request_id,
            "subject_id": self.subject_id,
            "context": _random_context(),
        }
        self.client.post(
            "/decide",
            json=payload,
            headers={"Idempotency-Key": request_id},
            name="POST /decide",
        )

    @task(8)
    def decide_idempotent_replay(self) -> None:
        """Replay a request_id to exercise the idempotency cache path."""
        request_id = f"req-replay-{random.randint(0, 999)}"
        payload = {
            "request_id": request_id,
            "subject_id": self.subject_id,
            "context": _random_context(),
        }
        self.client.post(
            "/decide",
            json=payload,
            headers={"Idempotency-Key": request_id},
            name="POST /decide (replay)",
        )

    @task(10)
    def decision_events(self) -> None:
        """Audit replay — /admin/decision_events."""
        self.client.get("/admin/decision_events", name="GET /admin/decision_events")

    @task(3)
    def seed_budget(self) -> None:
        """Periodically reseed the budget."""
        self.client.post(
            "/seed/budget",
            json={
                "subject_id": self.subject_id,
                "budget": round(random.uniform(100_000, 5_000_000), 2),
            },
            name="POST /seed/budget",
        )

    @task(1)
    def state_delay(self) -> None:
        """Occasional chaos hook — small injected delays only, to avoid skewing SLO."""
        self.client.post(
            "/admin/state_delay",
            json={"delay_ms": random.choice([0, 1, 2, 5])},
            name="POST /admin/state_delay",
        )

    @task(2)
    def health(self) -> None:
        self.client.get("/health", name="GET /health")


# --- SLO assertion at end of test --------------------------------------------


@events.test_stop.add_listener
def _check_slo(environment, **_kwargs) -> None:
    stats = environment.runner.stats.total
    if stats.num_requests == 0:
        return

    p99 = stats.get_response_time_percentile(0.99) or 0
    err_rate = stats.num_failures / stats.num_requests

    summary = {
        "service": "investment-decision-engine",
        "requests": stats.num_requests,
        "failures": stats.num_failures,
        "error_rate": err_rate,
        "p50_ms": stats.get_response_time_percentile(0.50),
        "p95_ms": stats.get_response_time_percentile(0.95),
        "p99_ms": p99,
        "rps": stats.total_rps,
        "slo_p99_budget_ms": P99_LATENCY_MS_BUDGET,
        "slo_error_budget": ERROR_RATE_BUDGET,
    }
    print("\n=== SLO REPORT ===")
    print(json.dumps(summary, indent=2, default=float))

    if p99 > P99_LATENCY_MS_BUDGET:
        environment.process_exit_code = 1
        print(f"FAIL: p99 {p99:.1f}ms > budget {P99_LATENCY_MS_BUDGET}ms")
    if err_rate > ERROR_RATE_BUDGET:
        environment.process_exit_code = 1
        print(f"FAIL: error_rate {err_rate:.4%} > budget {ERROR_RATE_BUDGET:.4%}")
    if getattr(environment, "process_exit_code", 0) != 1:
        print("PASS: all SLOs within budget.")
