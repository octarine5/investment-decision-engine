# decision-engine-drills-kit

Downloadable starter artifacts for the **3 core drills**:

1) Decision Gym (judgment reps)
2) Coding Loop (invariant-first implementation reps)
3) Failure Injection (reality reps)

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Run the Coding Loop base API:
```bash
uvicorn coding_loop_base.app.main:app --reload --port 9001
```

Run Failure Injection harness:
```bash
python failure_injection_harness/run_harness.py --base-url http://localhost:9001
```

---

## Source control & CI

This repo is part of the [project-archiving-logistics](https://github.com/octarine5/project-archiving-logistics) portfolio sweep. It ships with:

- **One-command local boot**: `make up` (docker-compose: service + Prometheus + Grafana)
- **GitHub Actions CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) — lint + tests + Docker image build to GHCR
- **Nightly load test** ([`.github/workflows/loadtest.yml`](.github/workflows/loadtest.yml)) — locust → artifact CSVs (08:23 UTC daily)
- **Daily local sync** — uncommitted work gets auto-committed and pushed each morning by a launchd job in the archiving hub

## Sample artifacts

Sample request/response pairs (or evaluation outputs, for training projects) live in [`artifacts/samples/`](artifacts/samples/) — small, committed, illustrative.
