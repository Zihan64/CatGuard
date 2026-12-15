"""Log the live state of every node to CSV while they run (one row per node every --every seconds).

    .venv/bin/python scripts/live_csv.py --node-b http://192.168.1.137:8081
    .venv/bin/python scripts/live_csv.py --every 1 --url http://localhost:8080

Polls Node A's /api/state (which holds every node that reports over MQTT). If a --node-b URL is
given and node_b is missing or stale there (e.g. its MQTT link is down), node_b's own /health is
polled directly instead, so both nodes are logged on Node A's clock either way.

Files (a new set each day, rows flushed immediately):
  <day>_samples.csv  vision (cat present, activity, motion, breathing, pan/tilt) + microphone per row
  <day>_events.csv   dashboard event log, plus "Cat detected"/"Cat left" for directly-polled nodes
  snaps/<day>/<node>/<HHMMSS>.jpg  a stream frame every --snap-every s while that node sees a cat
  <day>_snaps.csv    each snapshot labelled by coat colour (scripts/cat_id.py: Captain vs Kiwi);
                     sample rows get cat = majority label of the current visit on that node
If an existing day file has an older header, it is renamed <day>_samples_v1.csv and a new file starts.
"""
import argparse
import csv
import json
import queue
import signal
import threading
import sys
import time
import urllib.request
from pathlib import Path

VISION = ["cat_present", "cat_score", "activity", "resting_for_s", "motion", "breathing_bpm",
          "breathing_quality", "people", "brightness", "gain", "fps", "detect_ms"]
ENV = ["temp_c", "rh", "pressure_hpa", "lux", "aqi", "noise_db", "noise_peak_db", "noise_floor_db"]
STATUS = ["cpu_temp_c", "throttled"]
AIM = ["pan", "tilt", "aim_mode"]
SAMPLE_COLS = ["time_local", "ts", "node", "cat", "online"] + VISION + ENV + STATUS + AIM + ["source", "snap"]
EVENT_COLS = ["time_local", "ts", "node", "text"]
STALE_S = 10.0


def local(ts: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) + f".{int(ts % 1 * 10)}"


class DailyCsv:
    def __init__(self, out: Path, suffix: str, cols: list[str]):
        self.out, self.suffix, self.cols = out, suffix, cols
        self.day, self.f, self.w = None, None, None

    def write(self, ts: float, row: dict) -> None:
        day = time.strftime("%Y-%m-%d", time.localtime(ts))
        if day != self.day:
            self.close()
            path = self.out / f"{day}_{self.suffix}.csv"
            if path.exists() and path.stat().st_size > 0:
                with open(path, newline="") as f:
                    header = next(csv.reader(f), [])
                if header != self.cols:
                    n = 1
                    while (old := self.out / f"{day}_{self.suffix}_v{n}.csv").exists():
                        n += 1
                    path.rename(old)
                    print(f"header changed: {path.name} -> {old.name}", flush=True)
            new = not path.exists() or path.stat().st_size == 0
            self.f = open(path, "a", newline="")
            self.w = csv.DictWriter(self.f, self.cols, extrasaction="ignore")
            if new:
                self.w.writeheader()
            self.day = day
        self.w.writerow(row)
        self.f.flush()

    def close(self) -> None:
        if self.f:
            self.f.close()
            self.f = None


def get_json(url: str, timeout: float = 3):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def grab_frame(stream_url: str, path: Path) -> bool:
    """Save the first complete JPEG of an MJPEG stream."""
    try:
        with urllib.request.urlopen(stream_url, timeout=5) as r:
            buf = b""
            while len(buf) < 4_000_000:
                chunk = r.read(16384)
                if not chunk:
                    return
                buf += chunk
                i = buf.find(b"\xff\xd8")
                j = buf.find(b"\xff\xd9", i + 2) if i >= 0 else -1
                if j > 0:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(buf[i:j + 2])
                    return True
    except Exception as exc:
        print(f"{local(time.time())} snapshot failed {stream_url}: {exc}", flush=True)
    return False


class SnapWorker:
    """One background thread: save a frame, label the cat by coat colour (scripts/cat_id.py),
    append to <day>_snaps.csv and remember the latest label per node for the sample rows."""

    def __init__(self, out: Path):
        self.out, self.q, self.labels = out, queue.Queue(maxsize=20), {}
        self.csv = None
        try:
            import cat_id
            self.cat_id = cat_id
            self.csv = DailyCsv(out, "snaps", cat_id.SNAP_COLS)
        except Exception as exc:                      # still save frames without labels
            print(f"cat_id unavailable ({exc}); snapshots will not be labelled", flush=True)
            self.cat_id = None
        threading.Thread(target=self._run, daemon=True).start()

    def submit(self, nid, ts, stream_url, rel):
        try:
            self.q.put_nowait((nid, ts, stream_url, rel))
        except queue.Full:
            pass

    def _run(self):
        while True:
            nid, ts, url, rel = self.q.get()
            if not grab_frame(url, self.out / rel) or self.cat_id is None:
                continue
            try:
                r = self.cat_id.classify_file(self.out / rel)
            except Exception as exc:
                print(f"{local(time.time())} cat_id failed on {rel}: {exc}", flush=True)
                continue
            self.labels.setdefault(nid, []).append(r["label"])
            self.csv.write(ts, {"time_local": local(ts), "ts": round(ts, 2), "node": nid,
                                "snap": str(rel), **r})

    def current(self, nid) -> str:
        """Majority label of this node's snapshots since the cat appeared ('' if none known yet)."""
        votes = [x for x in self.labels.get(nid, []) if x != "unknown"]
        return max(set(votes), key=votes.count) if votes else ""

    def reset(self, nid):
        self.labels.pop(nid, None)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8080")
    p.add_argument("--node-b", default="", help="Node B base URL (port 8081), polled directly if not on MQTT")
    p.add_argument("--every", type=float, default=2.0, help="seconds between rows")
    p.add_argument("--snap-every", type=float, default=10.0, help="seconds between cat snapshots per node; 0 = off")
    p.add_argument("--out", default="data/live")
    p.add_argument("--cat", default="", help="cat name written in every sample row (leave empty with 2 cats)")
    p.add_argument("--node-cat", action="append", default=[], metavar="NODE=NAME",
                   help="fixed cat for one node, e.g. node_b='Kiwi 猫咪' (overrides the colour label)")
    a = p.parse_args()
    node_cat = dict(x.split("=", 1) for x in a.node_cat)

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    samples = DailyCsv(out, "samples", SAMPLE_COLS)
    events = DailyCsv(out, "events", EVENT_COLS)
    streams = {"node_a": f"{a.url}/stream.mjpg"}
    if a.node_b:
        streams["node_b"] = f"{a.node_b.rstrip('/')}/stream.mjpg"
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    worker = SnapWorker(out) if a.snap_every > 0 else None
    seen_events: set[tuple] = set()
    last_snap: dict[str, float] = {}
    direct_present: dict[str, bool] = {}
    running = True

    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    print(f"logging {a.url}/api/state" + (f" + {a.node_b}/health" if a.node_b else "")
          + f" every {a.every}s -> {out}/", flush=True)
    rows, errors, b_errors = 0, 0, 0
    next_t = time.time()
    while running:
        now = time.time()
        try:
            st = get_json(f"{a.url}/api/state")
            errors = 0
        except Exception as exc:
            errors += 1
            if errors in (1, 10) or errors % 300 == 0:
                print(f"{local(now)} Node A not reachable ({exc}); retrying", flush=True)
            st = None

        nodes = {}
        if st:
            now = st.get("ts", now)
            for nid, node in st.get("nodes", {}).items():
                nodes[nid] = (node, "mqtt")
        b = nodes.get("node_b", (None, None))[0]
        if a.node_b and (b is None or not b.get("online") or (b.get("age_s") or 0) > STALE_S):
            try:
                h = get_json(f"{a.node_b.rstrip('/')}/health")
                nodes["node_b"] = ({"online": bool(h.get("ok", True)), "vision": h}, "direct")
                b_errors = 0
            except Exception as exc:
                b_errors += 1
                if b_errors in (1, 10) or b_errors % 300 == 0:
                    print(f"{local(now)} Node B not reachable ({exc})", flush=True)
                nodes["node_b"] = ({"online": False}, "direct")

        for nid, (node, source) in sorted(nodes.items()):
            row = {"time_local": local(now), "ts": round(now, 2), "node": nid, "cat": a.cat,
                   "online": int(bool(node.get("online"))), "source": source}
            v = node.get("vision") or {}
            row.update({k: v.get(k) for k in VISION})
            present = bool(v.get("cat_present"))
            if "cat_present" in v:
                row["cat_present"] = int(present)
            aim = v.get("aim") or {}
            row.update({"pan": aim.get("pan"), "tilt": aim.get("tilt"), "aim_mode": aim.get("mode")})
            row.update({k: (node.get("environment") or {}).get(k) for k in ENV})
            row.update({k: (node.get("status") or {}).get(k) for k in STATUS})
            if worker and present and nid in streams and now - last_snap.get(nid, 0) >= a.snap_every:
                last_snap[nid] = now
                day = time.strftime("%Y-%m-%d", time.localtime(now))
                snap = Path("snaps") / day / nid / (time.strftime("%H%M%S", time.localtime(now)) + ".jpg")
                row["snap"] = str(snap)
                worker.submit(nid, now, streams[nid], snap)
            if present and nid in node_cat:
                row["cat"] = node_cat[nid]
            elif worker and present and not a.cat:
                row["cat"] = worker.current(nid)
            if worker and "cat_present" in v and not present and last_snap.get(nid, 0) and now - last_snap[nid] > 60:
                worker.reset(nid)              # cat gone for a minute: next visit may be the other cat
            if source == "direct" and "cat_present" in v and present != direct_present.get(nid, present):
                events.write(now, {"time_local": local(now), "ts": round(now, 2), "node": nid,
                                   "text": "Cat detected" if present else "Cat left the view"})
            if "cat_present" in v:
                direct_present[nid] = present
            samples.write(now, row)
            rows += 1

        if st:
            for ev in sorted(st.get("events", []), key=lambda e: e["ts"]):
                key = (ev["node"], round(ev["ts"], 3), ev["text"])
                if key not in seen_events:
                    seen_events.add(key)
                    events.write(ev["ts"], {"time_local": local(ev["ts"]), "ts": round(ev["ts"], 2),
                                            "node": ev["node"], "text": ev["text"]})
        if rows and rows % 300 < len(nodes):
            print(f"{local(now)} {rows} rows written", flush=True)

        next_t += a.every
        time.sleep(max(0.0, next_t - time.time()))
        if time.time() - next_t > 5 * a.every:      # fell far behind (e.g. suspend): resync
            next_t = time.time()
    samples.close()
    events.close()
    print("stopped", flush=True)


if __name__ == "__main__":
    main()
