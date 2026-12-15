#!/usr/bin/env python3
"""Merge the live CSVs (both nodes) with what only the SQLite DB holds into one dataset folder.

    .venv/bin/python scripts/merge_dataset.py            # -> data/dataset/

Node B's temperature / humidity / pressure only reached A over MQTT and were stored in
collect.db's `environment` table, never in the live CSVs. This fills them into every
samples row (nearest DB reading of the same node within --tol seconds) and also exports the
DB tables whole. Output per day: <day>_samples.csv (all parts incl. _v1, both nodes),
<day>_events.csv, <day>_snaps.csv, <day>_bouts.csv, <day>_hourly.csv; plus db_*.csv and snaps/.
Read-only on the sources; pure stdlib.
"""
import argparse
import bisect
import csv
import shutil
import sqlite3
import time
from collections import defaultdict
from pathlib import Path

ENV = ["temp_c", "rh", "pressure_hpa", "lux", "aqi"]


def local(ts):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))


def read_csv(fp):
    with open(fp, newline="") as f:
        r = csv.DictReader(line.replace("\0", "") for line in f)   # power-off can leave NUL padding
        rows = []
        for row in r:
            try:
                float(row.get("ts") or "")
            except ValueError:
                continue                                           # truncated / blank line
            rows.append(row)
        return list(r.fieldnames or []), rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", default="data/live")
    ap.add_argument("--db", default="data/collect.db")
    ap.add_argument("--out", default="data/dataset")
    ap.add_argument("--tol", type=float, default=90.0, help="max seconds to the nearest env reading")
    a = ap.parse_args()
    live, out = Path(a.live), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    # --- DB tables, whole, with local time ---
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    env = defaultdict(list)                       # node -> [(ts, {env})]
    for table, tcol in (("environment", "ts"), ("samples", "ts"), ("events", "ts"), ("bouts", "start_ts")):
        cur = con.execute(f"SELECT * FROM {table} ORDER BY {tcol}")
        cols = [c[0] for c in cur.description]
        with open(out / f"db_{table}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["time_local"] + cols)
            n = 0
            for row in cur:
                d = dict(zip(cols, row))
                w.writerow([local(d[tcol])] + list(row))
                n += 1
                if table == "environment" and any(d[k] is not None for k in ("temp_c", "rh", "pressure_hpa")):
                    env[d["node"]].append((d["ts"], {k: d.get(k) for k in ENV}))
        print(f"db_{table}.csv: {n} rows")
    env_ts = {n: [t for t, _ in v] for n, v in env.items()}

    def nearest(node, ts):
        xs = env_ts.get(node)
        if not xs:
            return None
        i = bisect.bisect_left(xs, ts)
        best = min((j for j in (i - 1, i) if 0 <= j < len(xs)), key=lambda j: abs(xs[j] - ts))
        return env[node][best][1] if abs(xs[best] - ts) <= a.tol else None

    # --- per-day live CSVs ---
    days = sorted({p.name[:10] for p in live.glob("20??-??-??_*.csv")})
    for day in days:
        parts = sorted(live.glob(f"{day}_samples_v*.csv")) + [live / f"{day}_samples.csv"]
        cols, rows = [], []
        for fp in parts:
            if fp.exists():
                c, r = read_csv(fp)
                cols += [x for x in c if x not in cols]
                rows += r
        if rows:
            for k in reversed(ENV):              # put env columns just before noise_db
                if k not in cols:
                    cols.insert(cols.index("noise_db") if "noise_db" in cols else len(cols), k)
            filled = 0
            for r in rows:
                if all(r.get(k) in (None, "") for k in ENV):
                    e = nearest(r["node"], float(r["ts"]))
                    if e:
                        r.update({k: "" if v is None else v for k, v in e.items()})
                        filled += 1
            rows.sort(key=lambda r: (float(r["ts"]), r["node"]))
            with open(out / f"{day}_samples.csv", "w", newline="") as f:
                w = csv.DictWriter(f, cols, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
            per = defaultdict(int)
            for r in rows:
                per[r["node"]] += 1
            print(f"{day}_samples.csv: {len(rows)} rows {dict(per)}, env filled {filled}")
        for kind in ("events", "snaps", "bouts", "hourly"):
            fp = live / f"{day}_{kind}.csv"
            if fp.exists():
                shutil.copy2(fp, out / fp.name)

    if (live / "snaps").exists():
        shutil.copytree(live / "snaps", out / "snaps", dirs_exist_ok=True)
    print(f"done -> {out}")


if __name__ == "__main__":
    main()
