from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, Optional
import uuid
import time

@dataclass
class MemoryStateStore:
    kv: Dict[str, Dict[str, Any]]
    streams: Dict[str, list]
    artificial_delay_ms: int

    def __init__(self) -> None:
        self.kv = {}
        self.streams = {}
        self.artificial_delay_ms = 0

    def set_delay_ms(self, ms: int) -> None:
        self.artificial_delay_ms = max(0, int(ms))

    def _delay(self) -> None:
        if self.artificial_delay_ms > 0:
            time.sleep(self.artificial_delay_ms / 1000.0)

    def get(self, key: str) -> Optional[Dict[str, Any]]:
        self._delay()
        return self.kv.get(key)

    def put(self, key: str, value: Dict[str, Any], *, version: Optional[str]=None) -> str:
        self._delay()
        v = version or str(uuid.uuid4())
        self.kv[key] = {"version": v, "value": value}
        return v

    def append_event(self, stream: str, event: Dict[str, Any]) -> None:
        self._delay()
        self.streams.setdefault(stream, []).append(event)
