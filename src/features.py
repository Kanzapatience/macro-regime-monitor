"""Phase 2: point-in-time feature engineering.

Every feature on date t uses only information publicly available at the close of t:
  * market series (yields, spreads, VIX, prices) are known the same day;
  * macro series (UNRATE, CPI, claims, Sahm) become known on their release date, taken from
    ALFRED first-release vintages, or, before ALFRED coverage, the observation date plus an
    assumed (median observed) release lag.

Outputs SQLite tables features_daily, features_weekly, features_monthly.
Columns prefixed `label_` are NOT point-in-time (e.g. NBER recession dates) and must never be model inputs.

Usage:
    python -m src.features
"""
import sys

import numpy as np
import pandas as pd

from src import db

START = "1954-01-01"          # first date of the daily feature table
LAG_CUTOFF_DAYS = 120         # first-release rows with a longer lag are pre-ALFRED placeholders
ASSUMED_LAG_DAYS = {"UNRATE": 34, "CPIAUCSL": 46, "ICSA": 5, "SAHMREALTIME": 34}
Z_WINDOW = 756                # ~3 trading years for rolling z-scores
PCT_WINDOW = 252              # ~1 trading year for rolling percentiles


# ----------------------------------------------------------------------------- loading
def load_latest(conn) -> pd.DataFrame:
    obs = pd.read_sql("SELECT series_id, date, value FROM observations", conn, parse_dates=["date"])
    return obs.pivot(index="date", columns="series_id", values="value").sort_index()


def load_prices(conn, ticker: str) -> pd.Series:
    px = pd.read_sql("SELECT date, close FROM equity_prices WHERE ticker=? ORDER BY date",
                     conn, params=(ticker,), parse_dates=["date"])
    return px.set_index("date")["close"]


def load_pit(conn, sid: str, latest: pd.Series) -> pd.DataFrame:
    """Point-in-time history: columns date, value, known_from, source."""
    fr = pd.read_sql("SELECT date, value, realtime_start FROM first_release WHERE series_id=?",
                     conn, params=(sid,), parse_dates=["date", "realtime_start"])
    fr = fr.rename(columns={"realtime_start": "known_from"})
    fr = fr[(fr["known_from"] - fr["date"]).dt.days < LAG_CUTOFF_DAYS].assign(source="first_release")

    # Fallback: latest-vintage values + assumed lag, for dates without a true first-release vintage
    lat = latest.dropna()
    lat = lat[~lat.index.isin(fr["date"])]
    fb = pd.DataFrame({"date": lat.index, "value": lat.values,
                       "known_from": lat.index + pd.Timedelta(days=ASSUMED_LAG_DAYS[sid]),
                       "source": "latest+lag"})
    return pd.concat([fr, fb], ignore_index=True).sort_values("date").reset_index(drop=True)


# ----------------------------------------------------------------------------- helpers
def asof_join(index: pd.DatetimeIndex, frame: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """For each date in index, the latest value of each col whose known_from <= date."""
    left = pd.DataFrame({"date": index})
    out = pd.DataFrame(index=index)
    for c in cols:
        right = (frame[["known_from", c]].dropna()
                 .sort_values("known_from", kind="stable")
                 .drop_duplicates("known_from", keep="last"))
        m = pd.merge_asof(left, right, left_on="date", right_on="known_from", direction="backward")
        out[c] = m[c].to_numpy()
    return out


def run_length(flag: pd.Series) -> pd.Series:
    """Consecutive count of True values ending at each row (0 when False)."""
    flag = flag.fillna(False).astype(bool)
    return flag.groupby((~flag).cumsum()).cumsum().astype(int)


def rolling_z(x: pd.Series, window: int) -> pd.Series:
    mu = x.rolling(window, min_periods=window // 3).mean()
    sd = x.rolling(window, min_periods=window // 3).std()
    return (x - mu) / sd


def tbill_bey(discount_pct: pd.Series, days: int = 91) -> pd.Series:
    """Convert a T-bill discount yield (%) to bond-equivalent yield (%)."""
    d = discount_pct / 100
    return 100 * 365 * d / (360 - days * d)


# ----------------------------------------------------------------------------- macro features
def monthly_macro(conn, latest: pd.DataFrame) -> pd.DataFrame:
    """Monthly macro features with the date each became known."""
    def to_month(p):  # reindex to a complete monthly calendar so shifts are calendar-correct
        p = p.set_index("date")
        return p.reindex(pd.date_range(p.index.min(), p.index.max(), freq="MS"))

    un = to_month(load_pit(conn, "UNRATE", latest["UNRATE"]))
    sahm = latest["SAHMREALTIME"].dropna()

    # CPI: first-release *values* change index base (1967=100 -> 1982-84=100 in Jan 1988), so they
    # cannot be compared across vintages. Use them only for release DATES; take y/y from NSA CPI
    # (never revised, one consistent base) and the 3m rate from latest-vintage SA CPI (seasonal-factor
    # revisions are small: near point-in-time).
    cpi_dates = load_pit(conn, "CPIAUCSL", latest["CPIAUCSL"]).set_index("date")["known_from"]
    cpi = pd.DataFrame({"nsa": latest["CPIAUCNS"], "sa": latest["CPIAUCSL"]}).dropna(how="all")
    cpi = cpi.reindex(pd.date_range(cpi.index.min(), cpi.index.max(), freq="MS"))
    cpi["known_from"] = cpi_dates.reindex(cpi.index)
    cpi["known_from"] = cpi["known_from"].fillna(
        pd.Series(cpi.index + pd.Timedelta(days=ASSUMED_LAG_DAYS["CPIAUCSL"]), index=cpi.index))
    cpi["value"] = cpi["nsa"]

    f_un = pd.DataFrame({
        "known_from": un["known_from"],
        "unrate": un["value"],
        "unrate_chg_3m": un["value"] - un["value"].shift(3),
        "unrate_chg_12m": un["value"] - un["value"].shift(12),
        "unrate_period": un.index.strftime("%Y-%m").where(un["value"].notna()),
    })
    f_cpi = pd.DataFrame({
        "known_from": cpi["known_from"],
        "cpi_yoy": 100 * (cpi["value"] / cpi["value"].shift(12) - 1),
        "cpi_3m_ann": 100 * ((cpi["sa"] / cpi["sa"].shift(3)) ** 4 - 1),
        "cpi_period": cpi.index.strftime("%Y-%m").where(cpi["value"].notna()),
    })
    # Sahm (real-time series): released with the jobs report for the same month
    sahm_known = un["known_from"].reindex(sahm.index)
    sahm_known = sahm_known.fillna(pd.Series(sahm.index + pd.Timedelta(days=ASSUMED_LAG_DAYS["SAHMREALTIME"]),
                                             index=sahm.index))
    f_sahm = pd.DataFrame({"known_from": sahm_known, "sahm": sahm})
    return f_un, f_cpi, f_sahm


def weekly_claims(conn, latest: pd.DataFrame) -> pd.DataFrame:
    p = load_pit(conn, "ICSA", latest["ICSA"]).set_index("date")
    p = p.reindex(pd.date_range(p.index.min(), p.index.max(), freq="W-SAT"))
    c4 = p["value"].rolling(4).mean()
    return pd.DataFrame({
        "known_from": p["known_from"],
        "claims_4wk": c4,
        "claims_4wk_yoy": 100 * (c4 / c4.shift(52) - 1),
    })


# ----------------------------------------------------------------------------- build
def build_daily(conn) -> pd.DataFrame:
    latest = load_latest(conn)
    gspc = load_prices(conn, "^GSPC")
    sptr = load_prices(conn, "^SP500TR")

    idx = gspc.index[gspc.index >= START]                          # NYSE trading days
    mkt = latest.reindex(latest.index.union(idx)).ffill(limit=5).reindex(idx)  # bond holidays etc.

    f = pd.DataFrame(index=idx)
    f.index.name = "date"

    # --- rates & curve
    f["y3m_bey"] = tbill_bey(mkt["DTB3"])                          # consistent 3m rate since 1954
    f["y2"] = mkt["DGS2"]
    f["y5"] = mkt["DGS5"]
    f["y10"] = mkt["DGS10"]
    f["y30"] = mkt["DGS30"]
    f["slope_10y3m"] = f["y10"] - f["y3m_bey"]                     # NY Fed recession-model definition
    f["slope_10y2y"] = f["y10"] - f["y2"]
    f["curvature"] = 2 * f["y5"] - f["y2"] - f["y10"]              # + = humped belly
    f["y10_chg_63d"] = f["y10"] - f["y10"].shift(63)
    f["y3m_chg_63d"] = f["y3m_bey"] - f["y3m_bey"].shift(63)
    for s in ("10y3m", "10y2y"):
        slope = f[f"slope_{s}"]
        inv = (slope < 0).where(slope.notna())
        f[f"inv_{s}"] = inv.astype("float")
        f[f"inv_{s}_run"] = run_length(inv == True).where(slope.notna())   # consecutive inverted days
        f[f"inv_{s}_share_63d"] = inv.rolling(63, min_periods=40).mean()   # share of last quarter inverted

    # --- credit
    f["baa10y"] = mkt["BAA10Y"]
    f["baa10y_chg_21d"] = f["baa10y"] - f["baa10y"].shift(21)
    f["baa10y_z3y"] = rolling_z(f["baa10y"], Z_WINDOW)
    f["hy_oas"] = mkt["BAMLH0A0HYM2"]                              # short history (alerts only)

    # --- volatility & equity state
    f["vix"] = mkt["VIXCLS"]
    f["vix_pct_1y"] = f["vix"].rolling(PCT_WINDOW, min_periods=126).rank(pct=True)
    logret = np.log(gspc).diff().reindex(idx)
    f["rv_21d"] = 100 * logret.rolling(21).std() * np.sqrt(252)
    f["vrp"] = f["vix"] - f["rv_21d"]                              # implied minus realized vol
    f["gspc"] = gspc.reindex(idx)
    f["sp500tr"] = sptr.reindex(idx)
    f["gspc_ret_63d"] = 100 * (f["gspc"] / f["gspc"].shift(63) - 1)
    f["gspc_dd_252d"] = 100 * (f["gspc"] / f["gspc"].rolling(252, min_periods=1).max() - 1)
    f["gspc_above_200dma"] = (f["gspc"] > f["gspc"].rolling(200).mean()).astype(float)

    # --- macro (as of release date)
    f_un, f_cpi, f_sahm = monthly_macro(conn, latest)
    claims = weekly_claims(conn, latest)
    for frame in (f_un, f_cpi, f_sahm, claims):
        cols = [c for c in frame.columns if c != "known_from"]
        f = f.join(asof_join(idx, frame, cols))

    # --- labels (NOT point-in-time)
    usrec = latest["USREC"].dropna()
    f["label_usrec"] = pd.Series(usrec.values, index=usrec.index.to_period("M")).reindex(
        idx.to_period("M")).to_numpy()
    return f


def resample(daily: pd.DataFrame, rule: str) -> pd.DataFrame:
    out = daily.resample(rule).last()          # last available value in each period, per column
    out.index.name = "date"
    return out


# ----------------------------------------------------------------------------- checks
def sanity_checks(conn, f: pd.DataFrame):
    latest = load_latest(conn)
    print("\n=== Sanity checks ===")

    # 1. our 10y-3m (DTB3 converted to BEY) vs FRED's T10Y3M (uses DGS3MO)
    both = pd.concat([f["slope_10y3m"], latest["T10Y3M"].reindex(f.index)], axis=1).dropna()
    d = (both.iloc[:, 0] - both.iloc[:, 1]).abs()
    print(f"10y3m (DTB3 BEY) vs FRED T10Y3M: mean |diff| {d.mean():.3f}pp, 95th pct {d.quantile(.95):.3f}pp, "
          f"same sign {100 * (np.sign(both.iloc[:, 0]) == np.sign(both.iloc[:, 1])).mean():.1f}% of days")

    # 2. our 10y-2y vs FRED's T10Y2Y
    both = pd.concat([f["slope_10y2y"], latest["T10Y2Y"].reindex(f.index)], axis=1).dropna()
    print(f"10y2y vs FRED T10Y2Y: max |diff| {(both.iloc[:, 0] - both.iloc[:, 1]).abs().max():.3f}pp")

    # 2b. plausible ranges (catches index-base breaks and splices)
    bounds = {"cpi_yoy": (-5, 20), "cpi_3m_ann": (-15, 30), "unrate": (2, 16), "unrate_chg_12m": (-10, 12),
              "slope_10y3m": (-6, 6), "baa10y": (0, 8), "vix": (5, 100), "claims_4wk_yoy": (-95, 3500)}  # 2020-21 COVID base effects are real
    for col, (lo, hi) in bounds.items():
        s = f[col].dropna()
        bad = s[(s < lo) | (s > hi)]
        status = "OK" if bad.empty else f"FAIL: {len(bad)} days outside, e.g. {bad.index[0].date()}={bad.iloc[0]:.2f}"
        print(f"range {col:<16} [{s.min():8.2f}, {s.max():8.2f}] expected [{lo}, {hi}]  {status}")

    # 3. point-in-time demo: COVID unemployment spike
    for d in ("2020-04-15", "2020-05-07", "2020-05-08"):
        r = f.loc[d]
        print(f"On {d}: unrate={r['unrate']:.1f} (period {r['unrate_period']}), "
              f"cpi_yoy={r['cpi_yoy']:.2f} (period {r['cpi_period']}), sahm={r['sahm']:.2f}")

    # 4. inversion episodes of 10y-3m lasting >= 20 trading days
    inv = f["inv_10y3m"] == 1
    grp = (inv != inv.shift()).cumsum()
    eps = (f[inv].groupby(grp[inv])
           .agg(start=("slope_10y3m", lambda s: s.index.min().date()),
                end=("slope_10y3m", lambda s: s.index.max().date()),
                days=("slope_10y3m", "size"),
                min_slope=("slope_10y3m", "min")))
    eps = eps[eps["days"] >= 20].reset_index(drop=True)
    print("\n10y-3m inversion episodes (>= 20 trading days):")
    print(eps.to_string(index=False))


def coverage(f: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "first_valid": {c: f[c].first_valid_index().date() if f[c].first_valid_index() is not None else None
                        for c in f.columns},
        "pct_missing_since_first": {c: round(100 * f[c].loc[f[c].first_valid_index():].isna().mean(), 2)
                                    if f[c].first_valid_index() is not None else 100 for c in f.columns},
        "latest": {c: f[c].dropna().iloc[-1] if f[c].notna().any() else None for c in f.columns},
    })


def save(conn, name: str, df: pd.DataFrame):
    out = df.reset_index()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out.to_sql(name, conn, if_exists="replace", index=False)


def main():
    conn = db.connect()
    daily = build_daily(conn)
    weekly = resample(daily, "W-FRI")
    monthly = resample(daily, "ME")
    for name, df in (("features_daily", daily), ("features_weekly", weekly), ("features_monthly", monthly)):
        save(conn, name, df)
        print(f"Saved {name}: {len(df):,} rows x {df.shape[1]} cols, {df.index.min().date()} -> {df.index.max().date()}")
    conn.commit()

    pd.set_option("display.width", 200)
    print("\n=== Feature coverage (daily) ===")
    print(coverage(daily).to_string())
    sanity_checks(conn, daily)
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
