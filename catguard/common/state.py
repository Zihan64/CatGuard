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
        self._listeners: list = []

    def listen(self, fn) -> None:
        """Call ``fn(event)`` for every new event (the recorder stores them)."""
        self._listeners.append(fn)

    def update(self, node_id: str, kind: str, payload: dict) -> None:
        new: list = []
        with self._lock:
            node = self._nodes.setdefault(node_id, {})
            if kind == "vision":
                new = self._note_presence_change(node_id, node.get("vision"), payload)
            node[kind] = dict(payload)
            node["last_seen"] = time.time()
        self._notify(new)

    def add_event(self, node_id: str, text: str, ts: float | None = None) -> None:
        ev = {"ts": ts or time.time(), "node": node_id, "text": text}
        with self._lock:
            self._events.appendleft(ev)
        self._notify([ev])

    def _notify(self, events: list) -> None:   # outside the lock: listeners may take their own
        for ev in events:
            for fn in self._listeners:
                try:
                    fn(ev)
                except Exception:
                    pass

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

    # Called with the lock held; returns the new events so they can be announced after release.
    def _note_presence_change(self, node_id: str, before: dict | None, after: dict) -> list:
        texts = []
        was = bool(before and before.get("cat_present"))
        now = bool(after.get("cat_present"))
        if now and not was:
            texts.append(f"Cat detected (score {after.get('cat_score', 0):.2f})")
        elif was and not now:
            texts.append("Cat left the view")
        if (before or {}).get("activity") != "resting" and after.get("activity") == "resting":
            texts.append("Cat settled (resting)")
        events = [{"ts": time.time(), "node": node_id, "text": t} for t in texts]
        for ev in events:
            self._events.appendleft(ev)
        return events
