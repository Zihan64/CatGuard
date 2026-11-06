"""Export recorded history to CSV for analysis and the report.

    python scripts/export_history.py                    # last 7 days -> data/export/
    python scripts/export_history.py --days 14 --db data/catguard.db --out data/export

Writes samples.csv, bouts.csv, environment.csv and events.csv (times in local time and as
Unix seconds), and prints a per-day summary of sleep time and breathing.
"""
import argparse
import csv
import sqlite3
import statistics
import time
from collections import defaultdict
from pathlib import Path

TABLES = {
    "samples": "SELECT * FROM samples WHERE ts >= ? ORDER BY ts",
    "bouts": "SELECT * FROM bouts WHERE end_ts >= ? ORDER BY start_ts",
    "environment": "SELECT * FROM environment WHERE ts >= ? ORDER BY ts",
    "events": "SELECT * FROM events WHERE ts >= ? ORDER BY ts",
}


def local(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)) if ts else ""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="data/catguard.db")
    p.add_argument("--days", type=float, default=7)
    p.add_argument("--out", default="data/export")
    a = p.parse_args()

    conn = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)   # read-only: safe while the node runs
    since = time.time() - a.days * 86400
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, sql in TABLES.items():
        cur = conn.execute(sql, (since,))
        cols = [c[0] for c in cur.description]
        ts_cols = [c for c in cols if c == "ts" or c.endswith("_ts")]
        rows = cur.fetchall()
        with open(out / f"{name}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols + [f"{c}_local" for c in ts_cols])
            for r in rows:
                d = dict(zip(cols, r))
                w.writerow(list(r) + [local(d[c]) for c in ts_cols])
        print(f"{name:12s} {len(rows):7d} rows -> {out / (name + '.csv')}")

    days: dict[str, dict] = defaultdict(lambda: {"sleep_s": 0, "bouts": 0, "bpm": []})
    for start, end, bpm in conn.execute("SELECT start_ts, end_ts, median_bpm FROM bouts WHERE end_ts >= ?", (since,)):
        d = days[time.strftime("%Y-%m-%d", time.localtime(start))]
        d["sleep_s"] += end - start
        d["bouts"] += 1
        if bpm:
            d["bpm"].append(bpm)
    if days:
        print("\nday          sleep    bouts  median breathing")
        for day in sorted(days):
            d = days[day]
            bpm = f"{statistics.median(d['bpm']):.1f} /min" if d["bpm"] else "-"
            print(f"{day}   {d['sleep_s'] / 3600:5.1f} h  {d['bouts']:5d}  {bpm}")


if __name__ == "__main__":
    main()
