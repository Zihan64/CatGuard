"""SQLite schema and helpers. One database on Node A holds both nodes' history."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    id INTEGER PRIMARY KEY, node TEXT, ts REAL, cat_present INTEGER, activity TEXT,
    resting_for_s INTEGER, motion REAL, breathing_bpm REAL, breathing_quality REAL,
    people INTEGER, brightness INTEGER, ir_duty REAL, pan REAL, tilt REAL
);
CREATE INDEX IF NOT EXISTS samples_ts ON samples (ts);
CREATE TABLE IF NOT EXISTS bouts (
    id INTEGER PRIMARY KEY, node TEXT, start_ts REAL, end_ts REAL,
    median_bpm REAL, coverage REAL, clip_path TEXT
);
CREATE INDEX IF NOT EXISTS bouts_start ON bouts (start_ts);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, node TEXT, ts REAL, kind TEXT, value REAL, note TEXT
);
CREATE TABLE IF NOT EXISTS environment (
    id INTEGER PRIMARY KEY, node TEXT, ts REAL,
    temp_c REAL, rh REAL, pressure_hpa REAL, lux REAL, noise_db REAL, aqi REAL, people INTEGER
);
CREATE INDEX IF NOT EXISTS environment_ts ON environment (ts);
CREATE TABLE IF NOT EXISTS daily (
    day TEXT PRIMARY KEY, features TEXT, scores TEXT, anomaly TEXT, context TEXT, alerted INTEGER
);
"""


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")      # readers (dashboard, export) never block the writer
    conn.executescript(SCHEMA)
    return conn
