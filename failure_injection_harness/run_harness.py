from __future__ import annotations
import argparse
import random
import time
import statistics
import requests

def post(url: str, json_payload: dict):
    t0 = time.time()
    r = requests.post(url, json=json_payload, timeout=5)
    dt = (time.time() - t0) * 1000
    return r, dt

def main(base_url: str):
    # Seed baseline state
    requests.post(f"{base_url}/seed/budget", json={"subject_id": "u1", "budget": 100.0})
    requests.post(f"{base_url}/seed/budget", json={"subject_id": "u2", "budget": 0.0})

    scenarios = [
        ("baseline", 0),
        ("state_delay_50ms", 50),
        ("state_delay_120ms", 120),
        ("state_delay_300ms", 300),
    ]

    for name, delay_ms in scenarios:
        requests.post(f"{base_url}/admin/state_delay", json={"delay_ms": delay_ms})
        latencies = []
        actions = {}
        errors = 0
        cached_hits = 0

        # inject duplicates in each scenario
        for i in range(50):
            subject = "u1" if random.random() < 0.7 else "u2"
            signal = random.random()
            request_id = f"{name}-r{i}"

            # 20% chance duplicate send (tests idempotency)
            dup = random.random() < 0.2
            for _ in range(2 if dup else 1):
                r, dt = post(f"{base_url}/decide", {"request_id": request_id, "subject_id": subject, "context": {"signal": signal}})
                latencies.append(dt)
                if r.status_code != 200:
                    errors += 1
                    continue
                body = r.json()
                if body.get("cached"):
                    cached_hits += 1
                action = body.get("action", "unknown")
                actions[action] = actions.get(action, 0) + 1

        p50 = statistics.median(latencies) if latencies else 0.0
        p95 = statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 20 else max(latencies) if latencies else 0.0
        p99 = statistics.quantiles(latencies, n=100)[98] if len(latencies) >= 100 else max(latencies) if latencies else 0.0

        print(f"\n=== Scenario: {name} delay_ms={delay_ms} ===")
        print(f"requests={len(latencies)} errors={errors} cached_hits={cached_hits}")
        print(f"latency_ms p50={p50:.1f} p95={p95:.1f} p99={p99:.1f} max={max(latencies):.1f}")
        print("actions:", actions)

        if p99 > 200:
            print("!! WARNING: p99 latency > 200ms")
        if errors > 0:
            print("!! WARNING: errors detected")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    args = ap.parse_args()
    main(args.base_url)
