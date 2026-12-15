#!/usr/bin/env python3
"""Summarize one day of live CSV samples into <day>_bouts.csv and <day>_hourly.csv.

Usage: python3 scripts/summarize_day.py 2026-11-25 [--dir data/live]

A rest bout = consecutive rows with activity == "resting"; gaps up to
--merge-gap seconds are bridged, bouts shorter than --min-bout minutes dropped.
Pure stdlib so it runs without the venv.
"""
import argparse
import csv
import statistics as st
from collections import defaultdict
from pathlib import Path


def med(xs):
    return round(st.median(xs), 2) if xs else ""


def fnum(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("day")
    ap.add_argument("--dir", default="data/live")
    ap.add_argument("--merge-gap", type=float, default=90.0)
    ap.add_argument("--min-bout", type=float, default=3.0)
    ap.add_argument("--dark", type=float, default=10.0, help="brightness median below this = camera unusable")
    a = ap.parse_args()
    d = Path(a.dir)
    files = sorted(d.glob(f"{a.day}_samples_v*.csv")) + [d / f"{a.day}_samples.csv"]
    rows = []
    for fp in files:
        if fp.exists():
            rows += [{**r, "node": r.get("node") or "node_a"} for r in csv.DictReader(open(fp, encoding="utf-8"))]
    rows.sort(key=lambda r: float(r["ts"]))
    nodes = sorted({r["node"] for r in rows})

    # ---- bouts
    bouts = []
    for node in nodes:
        cur = None
        for r in (r for r in rows if r["node"] == node):
            ts = float(r["ts"])
            if r["activity"] == "resting":
                if cur and ts - cur["last_ts"] <= a.merge_gap:
                    cur["rows"].append(r)
                    cur["last_ts"] = ts
                else:
                    if cur:
                        bouts.append(cur)
                    cur = {"rows": [r], "last_ts": ts}
        if cur:
            bouts.append(cur)
    bouts.sort(key=lambda b: float(b["rows"][0]["ts"]))

    with open(d / f"{a.day}_bouts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["node", "cat", "start_local", "end_local", "duration_min", "breathing_bpm_median",
                    "breathing_bpm_min", "breathing_bpm_max", "breathing_readings",
                    "quality_median", "noise_db_median"])
        n_bouts = 0
        for b in bouts:
            rs = b["rows"]
            dur = (float(rs[-1]["ts"]) - float(rs[0]["ts"])) / 60
            if dur < a.min_bout:
                continue
            br = [x for x in (fnum(r["breathing_bpm"]) for r in rs) if x is not None]
            q = [x for x in (fnum(r["breathing_quality"]) for r in rs) if x is not None]
            nz = [x for x in (fnum(r["noise_db"]) for r in rs) if x is not None]
            w.writerow([rs[0]["node"], rs[0]["cat"], rs[0]["time_local"][:19], rs[-1]["time_local"][:19],
                        round(dur, 1), med(br), min(br) if br else "", max(br) if br else "",
                        len(br), med(q), med(nz)])
            n_bouts += 1

    # ---- hourly
    H = defaultdict(list)
    for r in rows:
        H[(r["time_local"][:13], r["node"])].append(r)
    with open(d / f"{a.day}_hourly.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["hour", "node", "rows", "cat_present_pct", "resting_pct", "people_pct",
                    "brightness_median", "camera_usable", "breathing_bpm_median",
                    "breathing_n", "noise_db_median", "noise_missing_pct"])
        for h in sorted(H):
            rs = H[h]
            n = len(rs)
            pct = lambda c: round(100 * sum(1 for r in rs if c(r)) / n, 1)
            bright = [x for x in (fnum(r["brightness"]) for r in rs) if x is not None]
            bm = med(bright)
            br = [x for x in (fnum(r["breathing_bpm"]) for r in rs) if x is not None]
            nz = [x for x in (fnum(r["noise_db"]) for r in rs) if x is not None]
            usable = "yes" if bm != "" and bm >= a.dark else "no (dark, no IR)"
            w.writerow([h[0] + ":00", h[1], n,
                        pct(lambda r: r["cat_present"] in ("1", "True", "true")),
                        pct(lambda r: r["activity"] == "resting"),
                        pct(lambda r: (fnum(r["people"]) or 0) > 0),
                        bm, usable, med(br), len(br), med(nz),
                        pct(lambda r: not r["noise_db"])])
    print(f"{a.day}: {len(rows)} rows, {n_bouts} bouts, {len(H)} hour-node rows, nodes {nodes} -> {d}")


if __name__ == "__main__":
    main()
