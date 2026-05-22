# Coding Loop Base

Run:
```bash
uvicorn coding_loop_base.app.main:app --reload --port 9001
```

Seed state:
```bash
curl -s -X POST localhost:9001/seed/budget -H "Content-Type: application/json" -d '{"subject_id":"u1","budget":100}'
```

Decide:
```bash
curl -s -X POST localhost:9001/decide -H "Content-Type: application/json" -d '{"request_id":"r1","subject_id":"u1","context":{"signal":0.8}}'
```

Daily rep: edit `coding_loop_base/app/service.py`.
