"""Phase 5: recession signals and lead times.

1. Lead-time table: for each NBER recession since 1962, when each signal first fired
   relative to the recession start (positive lead = warning came before).
2. False positives: 10y-3m inversions not followed by a recession within 24 months.
3. Probit model (NY Fed style): P(USREC in month t+12) from the monthly-average 10y-3m spread.
   * in-sample fit, 1962+ (HAC errors; overlapping 12m-ahead target)
   * out-of-sample expanding fit from 1985: at month t, only uses training pairs whose label
     would already be known, assuming NBER dates recessions with a 12-month delay
   * extension with the credit spread z-score (1987+, in-sample comparison only)

Usage:
    python -m src.recession
"""
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm

from src import db
from src.config import REPORTS_DIR

HORIZON = 12              # months ahead (NY Fed target: recession in month t+12)
NBER_LAG = 12             # months before a recession month is assumed known
OOS_START = "1985-01-31"
PROB_THRESHOLD = 0.30     # alert threshold for the probit probability
SIGNAL_WINDOW = (-24, 12) # search signals from 24m before to 12m after a recession start
                          # (never before the previous recession ended)
FALSE_POS_WINDOW = 24     # inversion counts as a hit if a recession starts within this many months


# ----------------------------------------------------------------------------- data
def load_monthly(conn) -> pd.DataFrame:
    d = pd.read_sql("SELECT date, slope_10y3m, slope_10y2y, baa10y_z3y, sahm FROM features_daily",
                    conn, parse_dates=["date"]).set_index("date")
    m = d[["slope_10y3m", "slope_10y2y", "baa10y_z3y"]].resample("ME").mean()   # monthly averages (NY Fed)
    m["sahm"] = d["sahm"].resample("ME").last()                                   # as known at month end
    u = pd.read_sql("SELECT date, value FROM observations WHERE series_id='USREC'", conn,
                    parse_dates=["date"]).set_index("date")["value"]
    u.index = u.index + pd.offsets.MonthEnd(0)
    m["usrec"] = u.reindex(m.index)
    m["target"] = m["usrec"].shift(-HORIZON)
    return m[m.index >= "1962-01-31"]


def recession_starts(m: pd.DataFrame) -> list[pd.Timestamp]:
    u = m["usrec"]
    return list(u[(u == 1) & (u.shift() == 0)].index)


# ----------------------------------------------------------------------------- probit
def auc(y: np.ndarray, p: np.ndarray) -> float:
    """Area under ROC curve via the Mann-Whitney rank formula."""
    y, p = np.asarray(y), np.asarray(p)
    ranks = pd.Series(p).rank().values
    n1, n0 = y.sum(), len(y) - y.sum()
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def fit_probit(df: pd.DataFrame, cols: list[str]):
    X = sm.add_constant(df[cols])
    return sm.Probit(df["target"], X).fit(disp=False, cov_type="HAC", cov_kwds={"maxlags": HORIZON})


def oos_probit(m: pd.DataFrame, cols: list[str]) -> pd.Series:
    out = pd.Series(np.nan, index=m.index)
    for t in m.index[m.index >= OOS_START]:
        # training pair s is usable at t if its label month s+12 was announced by t (NBER lag)
        cutoff = t - pd.DateOffset(months=HORIZON + NBER_LAG)
        train = m.loc[:cutoff, cols + ["target"]].dropna()
        if train["target"].sum() < 2:
            continue
        res = fit_probit(train, cols)
        x = m.loc[[t], cols]
        if x.notna().all(axis=1).iloc[0]:
            out[t] = float(np.asarray(res.predict(sm.add_constant(x, has_constant="add")))[0])
    return out


def model_table(m: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    rows, fits = [], {}
    specs = [("M1: 10y-3m", ["slope_10y3m"], "1962-01-31"),
             ("M1: 10y-3m (1987+)", ["slope_10y3m"], "1987-01-31"),
             ("M2: 10y-3m + credit z", ["slope_10y3m", "baa10y_z3y"], "1987-01-31"),
             ("M3: credit z only", ["baa10y_z3y"], "1987-01-31")]
    for name, cols, start in specs:
        d = m.loc[start:, cols + ["target"]].dropna()
        res = fit_probit(d, cols)
        fits[name] = res
        rows.append({"model": name, "sample": f"{d.index.min():%Y-%m} to {d.index.max():%Y-%m}", "n": len(d),
                     **{f"coef {c}": round(res.params[c], 3) for c in cols},
                     **{f"z {c}": round(res.tvalues[c], 2) for c in cols},
                     "pseudo_R2": round(res.prsquared, 3), "AUC": round(auc(d["target"], res.predict()), 3)})
    return pd.DataFrame(rows), fits


# ----------------------------------------------------------------------------- signals
def first_signal(flag: pd.Series, start: pd.Timestamp, prev_end: pd.Timestamp | None, window=SIGNAL_WINDOW):
    lo, hi = start + pd.DateOffset(months=window[0]), start + pd.DateOffset(months=window[1])
    if prev_end is not None:
        lo = max(lo, prev_end)
    on = flag.fillna(False).astype(bool)
    onset = on & ~on.shift(fill_value=False)       # count only the month a signal switches ON
    f = onset.loc[lo:hi]
    f = f[f]
    return f.index[0] if len(f) else None


def months_between(a: pd.Timestamp, b: pd.Timestamp) -> int:
    return (b.year - a.year) * 12 + (b.month - a.month)


def lead_table(m: pd.DataFrame, starts: list[pd.Timestamp]) -> pd.DataFrame:
    inv3m = m["slope_10y3m"] < 0
    signals = {
        "10y3m inverts": inv3m.where(m["slope_10y3m"].notna()),
        "10y2y inverts": (m["slope_10y2y"] < 0).where(m["slope_10y2y"].notna()),
        f"probit p>{PROB_THRESHOLD:.0%} (OOS)": (m["p_oos"] > PROB_THRESHOLD).where(m["p_oos"].notna()),
        "credit z>1": (m["baa10y_z3y"] > 1).where(m["baa10y_z3y"].notna()),
        "Sahm >= 0.5": (m["sahm"] >= 0.5).where(m["sahm"].notna()),
    }
    u = m["usrec"]
    ends = list(u[(u == 0) & (u.shift() == 1)].index)
    rows = []
    for s in starts:
        prev_end = max([e for e in ends if e < s], default=None)
        row = {"recession_start": s.strftime("%Y-%m")}
        for name, flag in signals.items():
            if flag.loc[:s].dropna().empty:          # series not available yet
                row[name] = "n/a"
                continue
            d = first_signal(flag, s, prev_end)
            row[name] = f"{d:%Y-%m} ({months_between(d, s):+d})" if d is not None else "none"
        # re-steepening: first positive month after the last inverted month before the start
        lo = s + pd.DateOffset(months=SIGNAL_WINDOW[0])
        pre = inv3m.loc[max(lo, prev_end) if prev_end is not None else lo:s]
        if pre.any():
            last_inv = pre[pre].index[-1]
            after = inv3m.loc[last_inv:]
            rest = after[~after].index[0] if (~after).any() else None
            row["10y3m re-steepens"] = f"{rest:%Y-%m} ({months_between(rest, s):+d})" if rest is not None else "none"
        else:
            row["10y3m re-steepens"] = "no inversion"
        rows.append(row)
    return pd.DataFrame(rows)


def inversion_episodes(m: pd.DataFrame, starts: list[pd.Timestamp]) -> pd.DataFrame:
    inv = m["slope_10y3m"] < 0
    grp = (inv != inv.shift()).cumsum()
    rows = []
    for _, g in m[inv].groupby(grp[inv]):
        a, b = g.index.min(), g.index.max()
        nxt = [s for s in starts if s >= a]
        lead = months_between(a, nxt[0]) if nxt else None
        horizon_end = a + pd.DateOffset(months=FALSE_POS_WINDOW)
        if lead is not None and lead <= FALSE_POS_WINDOW:
            outcome = f"recession {nxt[0]:%Y-%m}"
        elif horizon_end > m.index[-1]:
            outcome = "window still open"
        else:
            outcome = "FALSE POSITIVE (no recession within 24m)"
        rows.append({"inversion_start": f"{a:%Y-%m}", "inversion_end": f"{b:%Y-%m}", "months": len(g),
                     "min_spread": round(g["slope_10y3m"].min(), 2),
                     "months_to_next_recession": lead, "outcome": outcome})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- main
def main():
    conn = db.connect()
    m = load_monthly(conn)
    starts = recession_starts(m)
    pd.set_option("display.width", 220)

    models, fits = model_table(m)
    print("=== Probit models (in-sample, HAC z-stats) ===\n" + models.to_string(index=False))

    print("\nRunning out-of-sample probit (monthly expanding refits)...")
    m["p_oos"] = oos_probit(m, ["slope_10y3m"])
    m1 = fits["M1: 10y-3m"]
    m["p_insample"] = m1.predict(sm.add_constant(m[["slope_10y3m"]]))
    ev = m.loc[OOS_START:, ["p_oos", "target"]].dropna()
    oos_auc = auc(ev["target"], ev["p_oos"])
    print(f"OOS AUC ({ev.index.min():%Y-%m} to {ev.index.max():%Y-%m}, n={len(ev)}): {oos_auc:.3f}")

    leads = lead_table(m, starts)
    eps = inversion_episodes(m, starts)
    print("\n=== Lead times (signal month, months before recession start) ===\n" + leads.to_string(index=False))
    print("\n=== 10y-3m inversion episodes (monthly average < 0) ===\n" + eps.to_string(index=False))

    # summary stats on 10y3m lead
    lead_nums = leads["10y3m inverts"].str.extract(r"\(([+-]\d+)\)")[0].dropna().astype(int)
    rest_nums = leads["10y3m re-steepens"].str.extract(r"\(([+-]\d+)\)")[0].dropna().astype(int)
    def when(x):
        n = abs(x)
        return f"{n:.0f} month{'s' if n != 1 else ''} {'before' if x > 0 else 'after'}" if x != 0 else "the same month as"
    summary = (f"10y-3m inversion preceded {(lead_nums > 0).sum()}/{len(starts)} recessions; lead median "
               f"{lead_nums.median():.0f} months (range {lead_nums.min()} to {lead_nums.max()}). "
               f"Re-steepening came a median {when(rest_nums.median())} the start "
               f"(range: {when(rest_nums.max())} to {when(rest_nums.min())}).")
    print("\n" + summary)

    # current reading
    last = m.dropna(subset=["slope_10y3m"]).iloc[-1]
    latest = m.dropna(subset=["slope_10y3m"]).index[-1]
    target_month = latest + pd.DateOffset(months=HORIZON)
    current = (f"Latest month {latest:%Y-%m} (partial month average): 10y-3m = {last['slope_10y3m']:.2f}pp -> "
               f"P(recession in {target_month:%Y-%m}) = {last['p_oos']:.1%} (out-of-sample model), "
               f"{last['p_insample']:.1%} (in-sample fit).")
    print(current)

    # peak probabilities before each recession and recent window
    peaks = pd.DataFrame([{"recession_start": f"{s:%Y-%m}",
                           "max p_oos in prior 24m": round(m.loc[s - pd.DateOffset(months=24):s, "p_oos"].max(), 3)}
                          for s in starts if s >= pd.Timestamp(OOS_START)])
    recent_peak = m.loc["2022":, "p_oos"]
    peak_txt = f"2022-26 (no recession dated): p_oos peaked at {recent_peak.max():.1%} in {recent_peak.idxmax():%Y-%m}."
    print(peaks.to_string(index=False)); print(peak_txt)

    # save
    out = m[["slope_10y3m", "p_insample", "p_oos", "usrec"]].reset_index()
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out.to_sql("recession_prob_monthly", conn, if_exists="replace", index=False)
    conn.commit(); conn.close()

    md = ["# Phase 5: Recession signals and lead times\n\n",
          f"NBER recessions since 1962: {', '.join(f'{s:%Y-%m}' for s in starts)}. Lead = months from the "
          "signal to the recession start (positive = warning came first). Monthly averages of daily spreads; "
          "Sahm and credit signals use their point-in-time values.\n\n",
          f"**Summary:** {summary}\n\n",
          "## Lead times\n\n", leads.to_markdown(index=False),
          "\n\n## 10y-3m inversion episodes and outcomes\n\n", eps.to_markdown(index=False),
          f"\n\n## Probit models: P(recession in month t+{HORIZON})\n\n", models.to_markdown(index=False),
          f"\n\nOut-of-sample M1 (expanding refits from {OOS_START[:7]}, labels used only after a {NBER_LAG}-month "
          f"NBER delay): **AUC {oos_auc:.3f}** over {len(ev)} months.\n\n",
          "Peak out-of-sample probability in the 24 months before each recession:\n\n", peaks.to_markdown(index=False),
          f"\n\n{peak_txt}\n\n## Current reading\n\n{current}\n\n",
          "Caveats: 8 recessions is a small sample; NBER dates are revised and announced late; the 2022-24 "
          "inversion (the longest on record) has not been followed by an NBER-dated recession as of the data.\n"]
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "phase5_recession.md").write_text("".join(md), encoding="utf-8")
    print(f"\nWrote {REPORTS_DIR / 'phase5_recession.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
