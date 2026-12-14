"""Backfill / incremental ingestion of FRED (and ALFRED first-release) data.

Usage:
    python -m src.ingest_fred                     # full backfill, all series
    python -m src.ingest_fred --series DGS10 UNRATE
    python -m src.ingest_fred --start 2026-01-01  # incremental refresh
    python -m src.ingest_fred --skip-first-release
"""
import argparse
import os
import sys
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

from src import db
from src.config import FRED_SERIES, ROOT

BASE_URL = "https://api.stlouisfed.org/fred"
PAGE_LIMIT = 100_000  # FRED max for series/observations


class FredError(RuntimeError):
    pass


def _api_key() -> str:
    load_dotenv(ROOT / ".env")
    key = os.getenv("FRED_API_KEY", "").strip()
    if not key or key == "your_key_here":
        sys.exit("FRED_API_KEY not set. Copy .env.example to .env and add your key.")
    return key


def fred_get(session: requests.Session, key: str, endpoint: str, params: dict, retries: int = 5) -> dict:
    """GET with retry/backoff. Never logs the URL (it contains the API key)."""
    full = {**params, "api_key": key, "file_type": "json"}
    for attempt in range(retries):
        try:
            r = session.get(f"{BASE_URL}/{endpoint}", params=full, timeout=60)
        except requests.RequestException as e:
            err = f"network error: {type(e).__name__}"
        else:
            if r.status_code == 200:
                return r.json()
            try:
                msg = r.json().get("error_message", "")
            except ValueError:
                msg = r.text[:200]
            err = f"HTTP {r.status_code}: {msg}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break  # not retryable (bad series id, bad key, ...)
        time.sleep(2 ** attempt)
    raise FredError(f"{endpoint} [{params.get('series_id')}] failed: {err}")


def fetch_observations(session, key, series_id, **extra) -> list[dict]:
    """All observations for a series, following pagination."""
    out, offset = [], 0
    while True:
        data = fred_get(session, key, "series/observations",
                        {"series_id": series_id, "limit": PAGE_LIMIT, "offset": offset, **extra})
        obs = data.get("observations", [])
        out.extend(obs)
        if len(obs) < PAGE_LIMIT:
            return out
        offset += PAGE_LIMIT


def _to_float(v: str):
    return None if v in (".", "", None) else float(v)


def ingest_series(conn, session, key, spec: dict, start: str | None, first_release: bool) -> str:
    sid = spec["id"]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # 1) metadata
    meta = fred_get(session, key, "series", {"series_id": sid})["seriess"][0]
    conn.execute(
        """INSERT OR REPLACE INTO series_meta VALUES (?,?,?,?,?,?,?,?,?)""",
        (sid, meta["title"], meta["frequency"], meta["units"], meta["seasonal_adjustment"],
         meta["observation_start"], meta["observation_end"], meta["last_updated"], now),
    )

    # 2) latest-vintage observations ("." = missing, e.g. market holidays -> skipped)
    extra = {"observation_start": start} if start else {}
    obs = fetch_observations(session, key, sid, **extra)
    rows = [(sid, o["date"], _to_float(o["value"]), now) for o in obs if _to_float(o["value"]) is not None]
    conn.executemany("INSERT OR REPLACE INTO observations VALUES (?,?,?,?)", rows)
    msg = f"{len(rows):>6} obs"

    # 3) first-release values (output_type=4) with their publication date
    if first_release:
        fr = fetch_observations(session, key, sid, realtime_start="1776-07-04",
                                realtime_end="9999-12-31", output_type=4, **extra)
        fr_rows = [(sid, o["date"], _to_float(o["value"]), o["realtime_start"], now)
                   for o in fr if _to_float(o["value"]) is not None]
        conn.executemany("INSERT OR REPLACE INTO first_release VALUES (?,?,?,?,?)", fr_rows)
        msg += f", {len(fr_rows):>6} first-release"

    db.log(conn, "fred", sid, len(rows), "ok", msg)
    conn.commit()
    return msg


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--series", nargs="*", help="subset of series ids (default: all in config)")
    p.add_argument("--start", help="observation_start (yyyy-mm-dd) for incremental refresh")
    p.add_argument("--skip-first-release", action="store_true")
    args = p.parse_args(argv)

    specs = FRED_SERIES
    if args.series:
        wanted = {s.upper() for s in args.series}
        specs = [s for s in FRED_SERIES if s["id"] in wanted]
        specs += [{"id": s, "group": "adhoc", "first_release": False}
                  for s in wanted - {x["id"] for x in specs}]

    key = _api_key()
    conn = db.connect()
    failures = 0
    with requests.Session() as session:
        for spec in specs:
            try:
                msg = ingest_series(conn, session, key, spec, args.start,
                                    spec["first_release"] and not args.skip_first_release)
                print(f"  OK   {spec['id']:<14} {msg}")
            except FredError as e:
                failures += 1
                db.log(conn, "fred", spec["id"], 0, "error", str(e))
                conn.commit()
                print(f"  FAIL {spec['id']:<14} {e}")
            time.sleep(0.6)  # stay well under FRED's 120 req/min limit
    conn.close()
    print(f"\nDone: {len(specs) - failures} ok, {failures} failed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
