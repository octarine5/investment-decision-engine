from __future__ import annotations
from dataclasses import asdict
from datetime import datetime
from app.common import DecisionRequest, DecisionResult, StateStore, audit, new_id

# ==========================
# DAILY REP: Edit invariants
# ==========================
STALENESS_S = 30

class RulePolicy:
    name = "rule_policy"
    version = "v1"

    def decide(self, req: DecisionRequest, state: StateStore) -> DecisionResult:
        signal = float(req.context.get("signal", 0.0))
        budget_key = f"budget:{req.subject_id}"
        budget_rec = state.get(budget_key)

        if not budget_rec:
            return DecisionResult(
                decision_id=new_id(),
                action="route:safe_default",
                score=signal,
                metadata={"policy": self.name, "version": self.version, "reason": "missing_budget"},
                ts=datetime.utcnow(),
            )

        budget = float(budget_rec["value"].get("budget", 0.0))
        last_updated = datetime.fromisoformat(budget_rec["value"].get("updated_at"))
        staleness = (datetime.utcnow() - last_updated).total_seconds()

        if staleness > STALENESS_S:
            return DecisionResult(
                decision_id=new_id(),
                action="route:safe_default",
                score=signal,
                metadata={"policy": self.name, "version": self.version, "reason": f"stale_state:{staleness:.1f}s"},
                ts=datetime.utcnow(),
            )

        action = "route:A" if signal >= 0.5 and budget > 0 else "route:B"
        return DecisionResult(
            decision_id=new_id(),
            action=action,
            score=signal,
            metadata={"policy": self.name, "version": self.version, "budget": budget, "staleness_s": staleness},
            ts=datetime.utcnow(),
        )

class DecisionEngine:
    def __init__(self, policy: RulePolicy, state: StateStore) -> None:
        self.policy = policy
        self.state = state

    def decide(self, req: DecisionRequest) -> DecisionResult:
        audit("decision_request", {"request_id": req.request_id, "subject_id": req.subject_id})
        res = self.policy.decide(req, self.state)
        audit("decision_result", {"decision_id": res.decision_id, "action": res.action, "score": res.score, "meta": res.metadata})
        self.state.append_event("decisions", {"req": asdict(req), "res": asdict(res)})
        return res
