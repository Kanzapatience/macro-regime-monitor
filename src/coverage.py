"""Data coverage / quality report for everything in the database.

Usage:
    python -m src.coverage      # prints and writes reports/data_coverage.md
"""
import sys
from datetime import datetime

import pandas as pd

from src import db
from src.config import REPORTS_DIR

# Gaps longer than this (calendar days) are flagged, by frequency
MAX_GAP = {"D": 7, "W": 10, "M": 35}


def _freq_code(freq: str) -> str:
    f = (freq or "").lower()
    return "D" if f.startswith("daily") else "W" if f.startswith("weekly") else "M" if f.startswith("monthly") else "?"


def fred_coverage(conn) -> pd.DataFrame:
    obs = pd.read_sql("SELECT series_id, date, value FROM observations", conn, parse_dates=["date"])
    meta = pd.read_sql("SELECT series_id, title, frequency, last_updated FROM series_meta", conn).set_index("series_id")
    rows = []
    for sid, g in obs.groupby("series_id"):
        g = g.sort_values("date")
        freq = _freq_code(meta.at[sid, "frequency"]) if sid in meta.index else "?"
        gaps = g["date"].diff().dt.days
        big = gaps[gaps > MAX_GAP.get(freq, 10_000)]
        rows.append({
            "series": sid,
            "freq": freq,
            "first": g["date"].min().date(),
            "last": g["date"].max().date(),
            "n_obs": len(g),
            "max_gap_days": int(gaps.max()) if len(g) > 1 else 0,
            "n_flagged_gaps": len(big),
            "last_value": round(g["value"].iloc[-1], 3),
            "title": meta.at[sid, "title"][:60] if sid in meta.index else "",
        })
    return pd.DataFrame(rows)


def first_release_coverage(conn) -> pd.DataFrame:
    fr = pd.read_sql("SELECT series_id, date, realtime_start FROM first_release", conn,
                     parse_dates=["date", "realtime_start"])
    if fr.empty:
        return fr
    fr["lag_days"] = (fr["realtime_start"] - fr["date"]).dt.days
    rows = []
    for sid, g in fr.groupby("series_id"):
        # A huge lag means no real vintage exists (pre-ALFRED); realtime_start is just the earliest archive date.
        true_vintage = g[g["lag_days"] < 120]
        rows.append({
            "series": sid,
            "n_obs": len(g),
            "first_true_vintage_obs": true_vintage["date"].min().date() if len(true_vintage) else None,
            "median_release_lag_days": int(true_vintage["lag_days"].median()) if len(true_vintage) else None,
            "share_with_true_vintage": round(len(true_vintage) / len(g), 3),
        })
    return pd.DataFrame(rows)


def equity_coverage(conn) -> pd.DataFrame:
    eq = pd.read_sql("SELECT ticker, date, close, adj_close FROM equity_prices", conn, parse_dates=["date"])
    rows = []
    for t, g in eq.groupby("ticker"):
        g = g.sort_values("date")
        ret = g["adj_close"].pct_change()
        rows.append({
            "ticker": t,
            "first": g["date"].min().date(),
            "last": g["date"].max().date(),
            "n_obs": len(g),
            "max_gap_days": int(g["date"].diff().dt.days.max()),
            "n_abs_ret_gt_15pct": int((ret.abs() > 0.15).sum()),  # sanity check for bad prints
            "last_close": round(g["close"].iloc[-1], 2),
        })
    return pd.DataFrame(rows)


def main():
    conn = db.connect()
    sections = [
        ("FRED series (latest vintage)", fred_coverage(conn)),
        ("ALFRED first-release (point-in-time)", first_release_coverage(conn)),
        ("Equity prices (Yahoo Finance)", equity_coverage(conn)),
        ("Recent ingest errors", pd.read_sql(
            "SELECT ts, source, item, message FROM ingest_log WHERE status='error' ORDER BY id DESC LIMIT 20", conn)),
    ]
    conn.close()

    md = [f"# Data coverage report\n\nGenerated {datetime.now():%Y-%m-%d %H:%M}\n"]
    for title, df in sections:
        print(f"\n=== {title} ===")
        print(df.to_string(index=False) if not df.empty else "(none)")
        md.append(f"\n## {title}\n\n" + (df.to_markdown(index=False) if not df.empty else "_none_") + "\n")

    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "data_coverage.md"
    out.write_text("".join(md), encoding="utf-8")
    print(f"\nWrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
