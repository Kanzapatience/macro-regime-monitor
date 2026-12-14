"""SQLite storage layer. Long/tidy format so new series need no schema change."""
import sqlite3
from pathlib import Path

from src.config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS series_meta (
    series_id           TEXT PRIMARY KEY,
    title               TEXT,
    frequency           TEXT,
    units               TEXT,
    seasonal_adjustment TEXT,
    observation_start   TEXT,
    observation_end     TEXT,
    last_updated        TEXT,
    fetched_at          TEXT
);

-- Latest (revised) values as currently published by FRED
CREATE TABLE IF NOT EXISTS observations (
    series_id  TEXT NOT NULL,
    date       TEXT NOT NULL,          -- ISO yyyy-mm-dd
    value      REAL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (series_id, date)
);

-- ALFRED first-release values: what was actually known, and when
CREATE TABLE IF NOT EXISTS first_release (
    series_id     TEXT NOT NULL,
    date          TEXT NOT NULL,       -- observation period
    value         REAL,
    realtime_start TEXT NOT NULL,      -- date this value was first published (or earliest vintage available)
    fetched_at    TEXT NOT NULL,
    PRIMARY KEY (series_id, date)
);

CREATE TABLE IF NOT EXISTS equity_prices (
    ticker     TEXT NOT NULL,
    date       TEXT NOT NULL,
    open       REAL,
    high       REAL,
    low        REAL,
    close      REAL,
    adj_close  REAL,
    volume     REAL,
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (ticker, date)
);

-- Phase 6 monitoring: current on/off status of each alert rule (alerts fire on transitions only)
CREATE TABLE IF NOT EXISTS alert_state (
    rule    TEXT PRIMARY KEY,
    active  INTEGER,
    value   TEXT,
    since   TEXT,
    updated TEXT
);

CREATE TABLE IF NOT EXISTS alert_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT NOT NULL,
    data_date TEXT,
    rule      TEXT NOT NULL,
    direction TEXT,
    severity  TEXT,
    title     TEXT,
    message   TEXT
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ts        TEXT NOT NULL,
    source    TEXT NOT NULL,
    item      TEXT NOT NULL,
    rows      INTEGER,
    status    TEXT NOT NULL,
    message   TEXT
);
"""


def connect(path: Path = DB_PATH) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.executescript(SCHEMA)
    return conn


def log(conn, source, item, rows, status, message=None, ts=None):
    from datetime import datetime, timezone
    ts = ts or datetime.now(timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO ingest_log (ts, source, item, rows, status, message) VALUES (?,?,?,?,?,?)",
        (ts, source, item, rows, status, message),
    )
