"""Thread-safe store of the latest readings from every node, plus a short event log.

Node A keeps one of these. Its own vision/sensor threads write into it directly; Node B's
messages arrive over MQTT and are written in the same way. The dashboard reads snapshots.
"""
import threading
import time
from collections import deque

ONLINE_TIMEOUT_S = 15


class NodeState:
    def __init__(self, max_events: int = 50):
        self._lock = threading.Lock()
        self._nodes: dict[str, dict] = {}
        self._events: deque = deque(maxlen=max_events)

    def update(self, node_id: str, kind: str, payload: dict) -> None:
        with self._lock:
            node = self._nodes.setdefault(node_id, {})
            if kind == "vision":
                self._note_presence_change(node_id, node.get("vision"), payload)
            node[kind] = dict(payload)
            node["last_seen"] = time.time()

    def add_event(self, node_id: str, text: str) -> None:
        with self._lock:
            self._events.appendleft({"ts": time.time(), "node": node_id, "text": text})

    def snapshot(self) -> dict:
        now = time.time()
        with self._lock:
            nodes = {}
            for node_id, node in self._nodes.items():
                copy = {k: (dict(v) if isinstance(v, dict) else v) for k, v in node.items()}
                age = now - node.get("last_seen", 0)
                copy["online"] = age < ONLINE_TIMEOUT_S
                copy["age_s"] = round(age, 1)
                nodes[node_id] = copy
            return {"ts": now, "nodes": nodes, "events": list(self._events)}

    # Called with the lock held.
    def _note_presence_change(self, node_id: str, before: dict | None, after: dict) -> None:
        was = bool(before and before.get("cat_present"))
        now = bool(after.get("cat_present"))
        if now and not was:
            self._events.appendleft({"ts": time.time(), "node": node_id,
                                     "text": f"Cat detected (score {after.get('cat_score', 0):.2f})"})
        elif was and not now:
            self._events.appendleft({"ts": time.time(), "node": node_id, "text": "Cat left the view"})
        if (before or {}).get("activity") != "resting" and after.get("activity") == "resting":
            self._events.appendleft({"ts": time.time(), "node": node_id, "text": "Cat settled (resting)"})
