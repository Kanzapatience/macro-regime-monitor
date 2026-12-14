"""Backfill / refresh equity index & ETF prices from Yahoo Finance.

Usage:
    python -m src.ingest_equity               # full history, all tickers
    python -m src.ingest_equity --tickers SPY
"""
import argparse
import sys
from datetime import datetime, timezone

import pandas as pd
import yfinance as yf

from src import db
from src.config import EQUITY_TICKERS


def fetch(ticker: str) -> pd.DataFrame:
    df = yf.Ticker(ticker).history(period="max", auto_adjust=False, actions=False)
    if df.empty:
        raise RuntimeError("no data returned")
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    return df


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--tickers", nargs="*", default=EQUITY_TICKERS)
    args = p.parse_args(argv)

    conn = db.connect()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    failures = 0
    for t in args.tickers:
        try:
            df = fetch(t)
            rows = [
                (t, d.strftime("%Y-%m-%d"),
                 *(None if pd.isna(r[c]) else float(r[c])
                   for c in ("Open", "High", "Low", "Close", "Adj Close", "Volume")),
                 now)
                for d, r in df.iterrows()
            ]
            conn.executemany("INSERT OR REPLACE INTO equity_prices VALUES (?,?,?,?,?,?,?,?,?)", rows)
            db.log(conn, "yahoo", t, len(rows), "ok")
            conn.commit()
            print(f"  OK   {t:<10} {len(rows):>6} rows  {df.index.min():%Y-%m-%d} -> {df.index.max():%Y-%m-%d}")
        except Exception as e:  # yfinance raises a variety of types
            failures += 1
            db.log(conn, "yahoo", t, 0, "error", str(e)[:500])
            conn.commit()
            print(f"  FAIL {t:<10} {e}")
    conn.close()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
