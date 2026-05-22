from __future__ import annotations
import os
import sys
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Header
from pydantic import BaseModel

from app.common import DecisionRequest, IdempotencyStore
from app.state_store_memory import MemoryStateStore
from app.service import DecisionEngine, RulePolicy

# sys.path shim so `monitoring/` is importable when launched from any cwd.
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from monitoring.observability import install_observability  # noqa: E402

app = FastAPI(title="coding_loop_base")
install_observability(app, service_name="investment-decision-engine")

state = MemoryStateStore()
idem = IdempotencyStore(_memo={})
engine = DecisionEngine(policy=RulePolicy(), state=state)

class DecideIn(BaseModel):
    request_id: str
    subject_id: str
    context: dict

class BudgetIn(BaseModel):
    subject_id: str
    budget: float

class DelayIn(BaseModel):
    delay_ms: int

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/seed/budget")
def seed_budget(inp: BudgetIn):
    state.put(
        f"budget:{inp.subject_id}",
        {"budget": inp.budget, "updated_at": datetime.utcnow().isoformat()},
    )
    return {"ok": True}

@app.post("/admin/state_delay")
def set_state_delay(inp: DelayIn):
    state.set_delay_ms(inp.delay_ms)
    return {"ok": True, "delay_ms": inp.delay_ms}

@app.get("/admin/decision_events")
def decision_events():
    return {"events": state.streams.get("decisions", [])}

@app.post("/decide")
def decide(inp: DecideIn, idempotency_key: str | None = Header(default=None)):
    key = idempotency_key or inp.request_id
    cached = idem.get(key)
    if cached:
        return {"cached": True, **cached}

    req = DecisionRequest(
        request_id=inp.request_id,
        subject_id=inp.subject_id,
        context=inp.context,
        ts=datetime.utcnow(),
    )
    res = engine.decide(req)
    out = {"decision_id": res.decision_id, "action": res.action, "score": res.score, "metadata": res.metadata}
    idem.set(key, out)
    return {"cached": False, **out}
