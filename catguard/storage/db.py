"""SQLite schema and helpers. One database on Node A; Node B keeps a small local buffer."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS bouts (
    id INTEGER PRIMARY KEY, node TEXT, start_ts REAL, end_ts REAL,
    median_bpm REAL, coverage REAL, clip_path TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, node TEXT, ts REAL, kind TEXT, value REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS environment (
    id INTEGER PRIMARY KEY, node TEXT, ts REAL,
    temp_c REAL, rh REAL, pressure_hpa REAL, lux REAL, noise_db REAL, aqi REAL, people INTEGER
);
CREATE TABLE IF NOT EXISTS daily (
    day TEXT PRIMARY KEY, features TEXT, scores TEXT, anomaly TEXT, context TEXT, alerted INTEGER
);
"""


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.executescript(SCHEMA)
    return conn
