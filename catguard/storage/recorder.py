"""Record both nodes' state into SQLite on Node A, and serve it back for the trend view.

Every ``sample_every_s`` the recorder takes a snapshot of the shared NodeState and writes one
row per online node to ``samples``. Environment readings go to ``environment`` once a minute,
dashboard events go to ``events`` as they happen, and each node's rest samples are grouped
into sleep bouts (``bouts``). This is the raw material for the per-cat baseline, so recording
should run from now on, every day.
"""
import logging
import statistics
import threading
import time

from catguard.analysis.sleep_bouts import BoutTracker
from catguard.storage.db import connect

log = logging.getLogger("catguard.recorder")

ENV_KEYS = ("temp_c", "rh", "pressure_hpa", "lux", "noise_db", "aqi")


class Recorder:
    def __init__(self, path: str, state, sample_every_s: float = 10, env_every_s: float = 60,
                 min_rest_s: int = 120, gap_s: int = 60):
        self.path = path
        self.state = state
        self.sample_every_s = sample_every_s
        self.env_every_s = env_every_s
        self.min_rest_s, self.gap_s = min_rest_s, gap_s
        self.db = connect(path)
        self._lock = threading.Lock()
        self._bouts: dict[str, BoutTracker] = {}
        self._last_env: dict[str, float] = {}
        state.listen(self.log_event)
        log.info("Recording to %s every %ss", path, sample_every_s)

    # -- writing -------------------------------------------------------------
    def tick(self) -> None:
        snap = self.state.snapshot()       # take the state lock first, never inside the db lock
        now = snap["ts"]
        finished = []
        with self._lock:
            for node_id, node in snap["nodes"].items():
                v = node.get("vision") or {}
                tracker = self._bouts.setdefault(node_id, BoutTracker(self.min_rest_s, self.gap_s))
                if not node.get("online") or not v:
                    bout = tracker.update(now, "offline", None)
                else:
                    self._insert_sample(node_id, now, v)
                    activity = v.get("activity") if v.get("cat_present") else "absent"
                    bout = tracker.update(now, activity, v.get("breathing_bpm"), v.get("breathing_quality"))
                    env = node.get("environment") or {}
                    if env and now - self._last_env.get(node_id, 0) >= self.env_every_s:
                        self._insert_env(node_id, now, env, v.get("people"))
                        self._last_env[node_id] = now
                if bout:
                    self._insert_bout(node_id, bout)
                    finished.append((node_id, bout))
            self.db.commit()
        for node_id, bout in finished:     # add_event takes the state lock: outside the db lock
            bpm = f", breathing {bout['median_bpm']:g}/min" if bout["median_bpm"] else ""
            self.state.add_event(node_id, f"Sleep bout ended: {_dur(bout['duration_s'])}{bpm}")

    def log_event(self, event: dict) -> None:
        with self._lock:
            self.db.execute("INSERT INTO events (node, ts, kind, note) VALUES (?, ?, ?, ?)",
                            (event["node"], event["ts"], "event", event["text"]))
            self.db.commit()

    def close(self) -> None:
        with self._lock:
            for node_id, tracker in self._bouts.items():
                bout = tracker.close()
                if bout:
                    self._insert_bout(node_id, bout)
            self.db.commit()
            self.db.close()

    def _insert_sample(self, node_id, ts, v) -> None:
        aim = v.get("aim") or {}
        self.db.execute(
            "INSERT INTO samples (node, ts, cat_present, activity, resting_for_s, motion, breathing_bpm,"
            " breathing_quality, people, brightness, ir_duty, pan, tilt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (node_id, ts, int(bool(v.get("cat_present"))), v.get("activity"), v.get("resting_for_s"),
             v.get("motion"), v.get("breathing_bpm"), v.get("breathing_quality"), v.get("people"),
             v.get("brightness"), v.get("ir_duty"), aim.get("pan"), aim.get("tilt")))

    def _insert_env(self, node_id, ts, env, people) -> None:
        self.db.execute(
            "INSERT INTO environment (node, ts, temp_c, rh, pressure_hpa, lux, noise_db, aqi, people)"
            " VALUES (?,?,?,?,?,?,?,?,?)", (node_id, ts, *[env.get(k) for k in ENV_KEYS], people))

    def _insert_bout(self, node_id, bout) -> None:
        self.db.execute("INSERT INTO bouts (node, start_ts, end_ts, median_bpm, coverage) VALUES (?,?,?,?,?)",
                        (node_id, bout["start_ts"], bout["end_ts"], bout["median_bpm"], bout["coverage"]))

    # -- reading -------------------------------------------------------------
    def history(self, hours: float = 24, bin_s: int | None = None) -> dict:
        """Binned timeline per node, breathing readings, bouts and a summary for the trend view."""
        end = time.time()
        start = end - hours * 3600
        bin_s = bin_s or max(60, int(hours * 3600 / 720))   # at most ~720 bins per node
        with self._lock:
            rows = self.db.execute(
                "SELECT node, CAST(ts / ? AS INTEGER) AS b, AVG(activity = 'resting' AND cat_present),"
                " MAX(cat_present), AVG(breathing_bpm) FROM samples WHERE ts >= ? GROUP BY node, b ORDER BY b",
                (bin_s, start)).fetchall()
            bout_rows = self.db.execute(
                "SELECT node, start_ts, end_ts, median_bpm, coverage FROM bouts WHERE end_ts >= ? ORDER BY start_ts",
                (start,)).fetchall()
            open_bouts = [(n, t.current(end)) for n, t in self._bouts.items()]

        nodes: dict[str, dict] = {}
        breathing = []
        for node, b, rest_frac, present, bpm in rows:
            n = nodes.setdefault(node, {"t": [], "state": []})
            n["t"].append(b * bin_s)
            # 2 = resting for most of the bin, 1 = in view and awake, 0 = not in view
            n["state"].append(2 if rest_frac and rest_frac >= 0.5 else 1 if present else 0)
            if bpm is not None:
                breathing.append([b * bin_s, round(bpm, 1), node])
        bouts = [{"node": n, "start_ts": s, "end_ts": e, "duration_s": round(e - s), "median_bpm": m,
                  "coverage": c, "open": False} for n, s, e, m, c in bout_rows]
        bouts += [{"node": n, **b} for n, b in open_bouts if b]
        bouts.sort(key=lambda b: b["start_ts"])
        return {"start": start, "end": end, "bin_s": bin_s, "nodes": nodes, "breathing": breathing,
                "bouts": bouts, "summary": _summary(bouts, start)}


def _summary(bouts: list[dict], start: float) -> dict:
    rest_s = sum(min(b["duration_s"], b["end_ts"] - start) for b in bouts)
    bpms = [b["median_bpm"] for b in bouts if b["median_bpm"]]
    per_node: dict[str, float] = {}
    for b in bouts:
        per_node[b["node"]] = per_node.get(b["node"], 0) + b["duration_s"]
    return {"rest_s": round(rest_s), "bouts": len(bouts),
            "median_bpm": round(statistics.median(bpms), 1) if bpms else None,
            "rest_s_by_node": {k: round(v) for k, v in per_node.items()}}


def _dur(s: float) -> str:
    s = int(s)
    return f"{s // 3600}h {s % 3600 // 60}m" if s >= 3600 else f"{s // 60}m {s % 60}s"
