"""Phase 4: equity behaviour by regime.

Only point-in-time regimes are used:
  * hmm_oos_state : HMM, yearly expanding refits + filtered probabilities (1997+)
  * rule_regime   : rule-based (inputs are point-in-time) (1988+, total-return index start)
The full-sample HMM (hmm_state) is shown once, labelled in-sample, for comparison only.

Returns: S&P 500 total-return index (^SP500TR), excess over 3m T-bill, from the Friday close
when the regime is known to the close h weeks later.

Inference:
  * Newey-West (HAC, lags = h) t-stats of each regime's mean excess return, and a joint
    test that all regime means are equal
  * circular-shift test: shift the regime series against returns by random offsets (keeps
    regime persistence and return autocorrelation, breaks the link) -> p-value for the
    dispersion of regime means

Usage:
    python -m src.returns
"""
import sys

import numpy as np
import pandas as pd
import statsmodels.api as sm

from src import db
from src.config import REPORTS_DIR

HORIZONS = {"1m": 4, "3m": 13, "6m": 26, "12m": 52}
N_SHIFTS = 2000
MIN_SHIFT = 52
COST_BPS = 10          # one-way trading cost per switch, strategy section
RNG = np.random.default_rng(42)

HMM_ORDER = ["Recovery", "Late cycle calm", "Late cycle stress", "Contraction"]
RULE_ORDER = ["Expansion", "Late cycle (inverted)", "Inverted + stress", "Stress (steep curve)"]


# ----------------------------------------------------------------------------- data
def load(conn) -> pd.DataFrame:
    f = pd.read_sql("SELECT date, sp500tr, y3m_bey FROM features_weekly", conn, parse_dates=["date"]).set_index("date")
    r = pd.read_sql("SELECT date, rule_regime, hmm_state, hmm_oos_state FROM regimes_weekly",
                    conn, parse_dates=["date"]).set_index("date")
    df = f.join(r, how="inner")
    df = df[df["sp500tr"].notna()]
    # weekly cash return earned from t to t+1 at the 3m rate known at t
    df["cash_ret_next"] = df["y3m_bey"] / 100 * (df.index.to_series().diff().shift(-1).dt.days / 365)
    df["eq_ret_next"] = df["sp500tr"].shift(-1) / df["sp500tr"] - 1
    eq_idx, cash_idx = df["sp500tr"], (1 + df["cash_ret_next"].shift(1).fillna(0)).cumprod()
    for name, h in HORIZONS.items():
        eq = eq_idx.shift(-h) / eq_idx - 1
        cash = cash_idx.shift(-h) / cash_idx - 1
        df[f"xs_{name}"] = 100 * (eq - cash)
    # forward 6m max drawdown (worst point over next 26 weeks vs today), %
    fut_min = eq_idx.shift(-1)[::-1].rolling(26, min_periods=26).min()[::-1]
    df["fwd_mdd_6m"] = 100 * np.minimum(fut_min / eq_idx - 1, 0)
    return df


# ----------------------------------------------------------------------------- statistics
def hac_by_regime(y: pd.Series, reg: pd.Series, order: list[str], lags: int):
    d = pd.get_dummies(reg).reindex(columns=[o for o in order if o in set(reg)]).astype(float)
    res = sm.OLS(y.values, d.values).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    k = d.shape[1]
    R = np.zeros((k - 1, k)); R[:, 0] = 1; R[np.arange(k - 1), np.arange(1, k)] = -1
    p_equal = float(res.f_test(R).pvalue)
    return pd.Series(res.tvalues, index=d.columns), p_equal


def dispersion(y: np.ndarray, codes: np.ndarray, k: int) -> float:
    """Weighted between-regime variance of mean returns."""
    counts = np.bincount(codes, minlength=k)
    means = np.bincount(codes, weights=y, minlength=k) / np.maximum(counts, 1)
    return float((counts * (means - y.mean()) ** 2).sum() / counts.sum())


def circular_shift_p(y: pd.Series, reg: pd.Series) -> float:
    codes, uniq = pd.factorize(reg)
    k, n, yv = len(uniq), len(y), y.values
    actual = dispersion(yv, codes, k)
    shifts = RNG.integers(MIN_SHIFT, n - MIN_SHIFT, N_SHIFTS)
    null = np.array([dispersion(yv, np.roll(codes, s), k) for s in shifts])
    return float((1 + (null >= actual).sum()) / (1 + N_SHIFTS))


def n_episodes(reg: pd.Series, name: str, min_weeks: int = 4) -> int:
    """Distinct spells of a regime lasting at least min_weeks (how much independent evidence there is)."""
    s = reg == name
    runs = s.groupby((s != s.shift()).cumsum()).agg(["first", "size"])
    return int(((runs["first"]) & (runs["size"] >= min_weeks)).sum())


def regime_table(df: pd.DataFrame, col: str, order: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows, tests = [], []
    base = df[df[col].notna()]
    episodes = {r: n_episodes(base[col], r) for r in order}
    for name, h in HORIZONS.items():
        d = base[[col, f"xs_{name}"]].dropna()
        y, reg = d[f"xs_{name}"], d[col]
        tstats, p_eq = hac_by_regime(y, reg, order, lags=h)
        tests.append({"horizon": name, "n_weeks": len(d), "HAC p(all means equal)": round(p_eq, 4),
                      "circular-shift p": round(circular_shift_p(y, reg), 4)})
        all_row = {"horizon": name, "regime": "ALL", "n_weeks": len(y), "mean_xs_%": y.mean(),
                   "median_xs_%": y.median(), "hit_rate": (y > 0).mean(), "std_%": y.std(), "t_HAC": np.nan}
        rows.append(all_row)
        for r in order:
            yr = y[reg == r]
            if yr.empty:
                continue
            rows.append({"horizon": name, "regime": r, "n_weeks": len(yr), "episodes_4wk+": episodes[r],
                         "mean_xs_%": yr.mean(),
                         "median_xs_%": yr.median(), "hit_rate": (yr > 0).mean(), "std_%": yr.std(),
                         "t_HAC": tstats.get(r, np.nan)})
    cols = ["horizon", "regime", "n_weeks", "episodes_4wk+", "mean_xs_%", "median_xs_%", "hit_rate", "std_%", "t_HAC"]
    return pd.DataFrame(rows)[cols].round(2), pd.DataFrame(tests)


def weekly_risk_table(df: pd.DataFrame, col: str, order: list[str]) -> pd.DataFrame:
    """Next-week (non-overlapping) returns while in each regime, annualized."""
    d = df[[col, "eq_ret_next", "cash_ret_next", "fwd_mdd_6m"]].dropna(subset=[col, "eq_ret_next"])
    d = d.assign(xs=d["eq_ret_next"] - d["cash_ret_next"])
    out = []
    for r in ["ALL"] + order:
        x = d if r == "ALL" else d[d[col] == r]
        if x.empty:
            continue
        out.append({"regime": r, "weeks": len(x),
                    "ann_xs_return_%": 100 * x["xs"].mean() * 52,
                    "ann_vol_%": 100 * x["eq_ret_next"].std() * np.sqrt(52),
                    "sharpe": x["xs"].mean() / x["xs"].std() * np.sqrt(52),
                    "worst_week_%": 100 * x["eq_ret_next"].min(),
                    "avg_fwd_6m_max_drawdown_%": x["fwd_mdd_6m"].mean()})
    return pd.DataFrame(out).set_index("regime").round(2)


# ----------------------------------------------------------------------------- strategy
def backtest(df: pd.DataFrame, invested: pd.Series) -> dict:
    d = df[["eq_ret_next", "cash_ret_next"]].assign(w=invested.astype(float)).dropna()
    switches = d["w"].diff().abs().fillna(0)
    ret = d["w"] * d["eq_ret_next"] + (1 - d["w"]) * d["cash_ret_next"] - switches * COST_BPS / 1e4
    xs = ret - d["cash_ret_next"]
    eq = (1 + ret).cumprod()
    years = len(ret) / 52
    return {"CAGR_%": 100 * (eq.iloc[-1] ** (1 / years) - 1),
            "ann_vol_%": 100 * ret.std() * np.sqrt(52),
            "sharpe": xs.mean() / xs.std() * np.sqrt(52),
            "max_drawdown_%": 100 * (eq / eq.cummax() - 1).min(),
            "time_in_equities_%": 100 * d["w"].mean(),
            "switches": int(switches.sum())}, eq


def strategies(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = df[df["hmm_oos_state"].notna()]          # common sample: OOS HMM period
    variants = {
        "Buy & hold": pd.Series(True, index=d.index),
        "HMM: out in Contraction": d["hmm_oos_state"] != "Contraction",
        "HMM: out in Late stress + Contraction": ~d["hmm_oos_state"].isin(["Late cycle stress", "Contraction"]),
        "Rule: out when credit stressed": ~d["rule_regime"].isin(["Stress (steep curve)", "Inverted + stress"]),
        "Rule: out when curve inverted": ~d["rule_regime"].isin(["Late cycle (inverted)", "Inverted + stress"]),
    }
    stats, curves = {}, {}
    for name, inv in variants.items():
        stats[name], curves[name] = backtest(d, inv)
    return pd.DataFrame(stats).T.round(2), pd.DataFrame(curves)


def credit_filter_robustness(conn, df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Credit-stress filter: threshold / execution-delay sensitivity and sub-period split."""
    d = df[df["hmm_oos_state"].notna()]
    z = pd.read_sql("SELECT date, baa10y_z3y FROM features_weekly", conn,
                    parse_dates=["date"]).set_index("date")["baa10y_z3y"].reindex(d.index)
    grid = []
    for thr in (0.5, 1.0, 1.5, 2.0):
        for lag in (0, 1):
            st, _ = backtest(d, z.shift(lag) <= thr)
            grid.append({"z_threshold": thr, "delay_weeks": lag, **st})
    inv = z.shift(1) <= 1.0
    split = []
    for a, b in (("1997", "2006"), ("2007", "2016"), ("2017", "2026")):
        s, _ = backtest(d.loc[a:b], inv.loc[a:b])
        bh, _ = backtest(d.loc[a:b], pd.Series(True, index=d.loc[a:b].index))
        split.append({"period": f"{a}-{b}", "filter_sharpe": s["sharpe"], "bh_sharpe": bh["sharpe"],
                      "filter_mdd_%": s["max_drawdown_%"], "bh_mdd_%": bh["max_drawdown_%"]})
    return pd.DataFrame(grid).round(2), pd.DataFrame(split).round(2)


# ----------------------------------------------------------------------------- main
def main():
    conn = db.connect()
    df = load(conn)
    pd.set_option("display.width", 200)

    sections = []
    for title, col, order, note in [
        ("HMM regimes, out-of-sample (point-in-time)", "hmm_oos_state", HMM_ORDER, "1997+"),
        ("Rule-based regimes (point-in-time)", "rule_regime", RULE_ORDER, "1988+"),
        ("HMM regimes, full-sample smoothed (IN-SAMPLE, look-ahead, comparison only)", "hmm_state", HMM_ORDER, "1988+"),
    ]:
        tbl, tests = regime_table(df, col, order)
        risk = weekly_risk_table(df, col, order)
        sections.append((title, note, tbl, tests, risk))
        print(f"\n##### {title} ({note})")
        print(tbl.to_string(index=False)); print(tests.to_string(index=False)); print(risk.to_string())

    strat, curves = strategies(df)
    print(f"\n##### Strategies, {curves.index.min().date()} -> {curves.index.max().date()}, {COST_BPS}bp per switch")
    print(strat.to_string())
    grid, split = credit_filter_robustness(conn, df)
    print("\n##### Credit filter robustness\n" + grid.to_string(index=False) + "\n" + split.to_string(index=False))

    out = curves.reset_index().rename(columns={"index": "date"})
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    out.to_sql("strategy_weekly", conn, if_exists="replace", index=False)
    conn.commit(); conn.close()

    md = ["# Phase 4: Equity behaviour by regime\n\n",
          "Excess returns of the S&P 500 total-return index over 3m T-bills, measured from the Friday close at which "
          "the regime is known. Forward windows overlap, so t-stats use Newey-West (HAC) errors with lags = horizon; "
          f"the circular-shift test uses {N_SHIFTS} random offsets of the regime series.\n"]
    for title, note, tbl, tests, risk in sections:
        md += [f"\n## {title} ({note})\n\n### Forward excess returns (%)\n\n", tbl.to_markdown(index=False),
               "\n\n### Do regime means differ?\n\n", tests.to_markdown(index=False),
               "\n\n### Next-week risk profile while in regime (annualized)\n\n", risk.to_markdown(), "\n"]
    md += [f"\n## Exploratory strategies ({curves.index.min().date()} to {curves.index.max().date()}, "
           f"{COST_BPS}bp per switch, cash = 3m T-bill)\n\n", strat.to_markdown(), "\n\n",
           "Switching rules were defined from regime names before looking at returns; with ~3 recessions in the "
           "sample, treat these as illustrations, not evidence of a tradable edge.\n",
           "\n### Credit-stress filter: threshold and execution-delay sensitivity\n\n"
           "Out of equities when the Baa-10y spread z-score (3y) exceeds the threshold; delay 1 = trade a week "
           "after the signal.\n\n", grid.to_markdown(index=False),
           "\n\n### Credit-stress filter (z > 1, 1-week delay) by sub-period\n\n", split.to_markdown(index=False), "\n"]
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "phase4_returns.md").write_text("".join(md), encoding="utf-8")
    print(f"\nWrote {REPORTS_DIR / 'phase4_returns.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
