"""Automatic Telegram messages from Node A: alerts when something is wrong, scheduled reports
so the owner can see Telegram (and CatGuard) is still working when nothing is wrong.

Alerts (each sent once when it starts and once when it clears, never repeated while it lasts):
  node_offline    a node that was reporting has been silent for ``offline_after_s``
  camera          a node reports that its camera is not detected
  pi_health       CPU over ``pi_temp_c`` or the Pi is being throttled right now
  breathing       resting breathing rate above ``high_resting_bpm`` for ``high_bpm_for_s``
  cat_unseen      no node has seen the cat for ``cat_unseen_h`` hours

The breathing and unseen rules are fixed thresholds, a stopgap until the per-cat baseline and
anomaly score exist. They flag something to look at; they do not diagnose.

Reports go out at each time in ``report_times`` (local "HH:MM"): nodes, alerts still open, and
the last 24 h of rest from the recorder. Every send, good or failed, lands in the event log.
"""
import logging
import time
from datetime import datetime

log = logging.getLogger("catguard.monitor")


class AlertMonitor:
    def __init__(self, telegram, state, node_id: str = "node_a", cat_name: str = "", recorder=None,
                 report_times=("09:00", "21:00"), offline_after_s: float = 120, pi_temp_c: float = 80,
                 high_resting_bpm: float = 40, high_bpm_for_s: float = 300, cat_unseen_h: float = 12,
                 clock=time.time):
        self.telegram, self.state, self.node_id, self.recorder = telegram, state, node_id, recorder
        self.cat = cat_name or "your cat"
        self.report_times = sorted({str(t) for t in (report_times or [])})
        self.offline_after_s, self.pi_temp_c = offline_after_s, pi_temp_c
        self.high_resting_bpm, self.high_bpm_for_s = high_resting_bpm, high_bpm_for_s
        self.cat_unseen_h = cat_unseen_h
        self.clock = clock
        self.active: dict[str, str] = {}          # alert key -> text, while it lasts
        self._started = clock()
        self._last_cat = clock()                  # count "unseen" from start-up
        self._high_bpm_since: dict[str, tuple] = {}   # node -> (since, last high bpm)
        self._last_report_slot = self._slot(clock())   # no report for a time already passed today

    # -- called every few seconds by Node A ------------------------------------
    def check(self) -> None:
        now = self.clock()
        snap = self.state.snapshot()
        found: dict[str, str] = {}
        for nid, node in snap["nodes"].items():
            name = _name(nid)
            age = now - node.get("last_seen", now)
            if age >= self.offline_after_s:
                found[f"offline:{nid}"] = f"{name} stopped reporting {_ago(age)} ago (power, network or the CatGuard program)."
                continue
            v, st = node.get("vision") or {}, node.get("status") or {}
            if v.get("camera_error"):
                found[f"camera:{nid}"] = f"{name}: camera not detected. Check the ribbon cable and power-cycle the Pi."
            temp = st.get("cpu_temp_c")
            flags = [f for f in st.get("throttle_flags") or [] if f.endswith("now")]
            if (temp is not None and temp >= self.pi_temp_c) or flags:
                why = ", ".join(([f"CPU {temp} °C"] if temp is not None and temp >= self.pi_temp_c else []) + flags)
                found[f"pi:{nid}"] = f"{name} Pi is overheating or throttled ({why})."
            if v.get("cat_present"):
                self._last_cat = now
            bpm = v.get("breathing_bpm")
            resting = v.get("cat_present") and v.get("activity") == "resting"
            if resting and bpm and bpm > self.high_resting_bpm:
                since, _ = self._high_bpm_since.get(nid, (now, bpm))
                self._high_bpm_since[nid] = (since, bpm)
            elif not resting or bpm:          # a missing reading alone neither starts nor ends it
                self._high_bpm_since.pop(nid, None)
            if nid in self._high_bpm_since:
                since, last = self._high_bpm_since[nid]
                if now - since >= self.high_bpm_for_s:
                    found[f"breathing:{nid}"] = (
                        f"{self.cat} is breathing {last:g}/min while resting at {name} "
                        f"(above {self.high_resting_bpm:g} since {datetime.fromtimestamp(since):%H:%M}). "
                        "Count the breaths yourself; if it stays high, call the vet.")
        if self.cat_unseen_h and now - self._last_cat >= self.cat_unseen_h * 3600:
            found["cat_unseen"] = f"No camera has seen {self.cat} for {_ago(now - self._last_cat)}."

        for key, text in found.items():
            if key not in self.active:
                self._send(f"⚠️ CatGuard alert\n{text}", f"Alert: {text}")
        for key, text in list(self.active.items()):
            if key not in found:
                self._send(f"✅ CatGuard: resolved\n{text}", f"Resolved: {text}")
        self.active = found

        slot = self._slot(now)
        if slot != self._last_report_slot:
            self._last_report_slot = slot
            if slot is not None:
                self.send_report("Scheduled report")

    # -- messages ----------------------------------------------------------------
    def send_report(self, title: str = "Status report") -> bool:
        return self._send(self.report_text(title), f"Telegram: {title.lower()}")

    def report_text(self, title: str) -> str:
        now = self.clock()
        snap = self.state.snapshot()
        lines = [f"📋 CatGuard {title.lower()} · {datetime.fromtimestamp(now):%a %d %b %H:%M}"]
        for nid, node in sorted(snap["nodes"].items()):
            age = now - node.get("last_seen", now)
            v, e, st = node.get("vision") or {}, node.get("environment") or {}, node.get("status") or {}
            if age >= self.offline_after_s:
                lines.append(f"• {_name(nid)}: offline ({_ago(age)})")
                continue
            if v.get("camera_error"):
                seen = "camera not detected"
            elif v.get("cat_present"):
                seen = f"cat {v.get('activity', 'in view')}"
                if v.get("activity") == "resting" and v.get("resting_for_s"):
                    seen += f" for {_ago(v['resting_for_s'])}"
                if v.get("breathing_bpm"):
                    seen += f", breathing {v['breathing_bpm']:g}/min"
            else:
                seen = "no cat in view"
            extra = [f"{e['temp_c']} °C room" if "temp_c" in e else "",
                     f"Pi {st['cpu_temp_c']} °C" if st.get("cpu_temp_c") is not None else ""]
            lines.append(f"• {_name(nid)}: online, {seen}" + "".join(f", {x}" for x in extra if x))
        if not snap["nodes"]:
            lines.append("• no node has reported yet")
        if self.recorder is not None:
            try:
                s = self.recorder.history(24)["summary"]
                bpm = f", median breathing {s['median_bpm']:g}/min" if s.get("median_bpm") else ""
                lines.append(f"Last 24 h: rested {_ago(s['rest_s'])} in {s['bouts']} bouts{bpm}")
            except Exception as exc:
                log.warning("Report history failed: %s", exc)
        lines.append(f"Cat last seen: {'now' if now - self._last_cat < 60 else _ago(now - self._last_cat) + ' ago'}")
        lines.append("Open alerts: " + ("; ".join(self.active.values()) if self.active else "none"))
        lines.append(f"Node A up {_ago(now - self._started)}")
        return "\n".join(lines)

    def _send(self, text: str, event: str) -> bool:
        if not self.telegram.enabled:
            self.state.add_event(self.node_id, f"{event} (Telegram not configured)")
            return False
        ok = self.telegram.send(text)
        self.state.add_event(self.node_id, event if ok else f"{event} — Telegram send FAILED")
        return ok

    def _slot(self, now: float) -> str | None:
        """The latest report time that has passed today, as "YYYY-MM-DD HH:MM", or None."""
        dt = datetime.fromtimestamp(now)
        passed = [t for t in self.report_times if t <= f"{dt:%H:%M}"]
        return f"{dt:%Y-%m-%d} {passed[-1]}" if passed else None


def _name(node_id: str) -> str:
    return {"node_a": "Node A", "node_b": "Node B"}.get(node_id, node_id)


def _ago(s: float) -> str:
    s = int(s)
    if s >= 86400:
        return f"{s // 86400}d {s % 86400 // 3600}h"
    if s >= 3600:
        return f"{s // 3600}h {s % 3600 // 60}m"
    return f"{s // 60}m" if s >= 60 else f"{s}s"
