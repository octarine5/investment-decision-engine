# Failure Injection Harness

Start API:
```bash
uvicorn coding_loop_base.app.main:app --reload --port 9001
```

Run:
```bash
python failure_injection_harness/run_harness.py --base-url http://localhost:9001
```
