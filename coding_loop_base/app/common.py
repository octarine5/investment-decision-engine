from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Protocol
import json
import uuid

def audit(event_type: str, payload: Dict[str, Any]) -> None:
    rec = {"ts": datetime.utcnow().isoformat(), "type": event_type, "payload": payload}
    print(json.dumps(rec, ensure_ascii=False))

@dataclass
class IdempotencyStore:
    _memo: Dict[str, dict]

    def get(self, key: str) -> Optional[dict]:
        return self._memo.get(key)

    def set(self, key: str, value: dict) -> None:
        self._memo[key] = value

@dataclass(frozen=True)
class DecisionRequest:
    request_id: str
    subject_id: str
    context: Dict[str, Any]
    ts: datetime

@dataclass(frozen=True)
class DecisionResult:
    decision_id: str
    action: str
    score: float
    metadata: Dict[str, Any]
    ts: datetime

class StateStore(Protocol):
    def get(self, key: str) -> Optional[Dict[str, Any]]: ...
    def put(self, key: str, value: Dict[str, Any], *, version: Optional[str]=None) -> str: ...
    def append_event(self, stream: str, event: Dict[str, Any]) -> None: ...

def new_id() -> str:
    return str(uuid.uuid4())
