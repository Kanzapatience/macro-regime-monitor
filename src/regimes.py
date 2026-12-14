"""Phase 3: regime detection (rule-based baseline + Gaussian HMM).

Outputs
  * SQLite table regimes_weekly (and regimes_monthly = last week of each month)
  * reports/phase3_regimes.md

HMM outputs come in two flavours:
  * hmm_*      full-sample fit, smoothed probabilities: descriptive only (uses future data)
  * hmm_oos_*  expanding-window refits (yearly) + filtered probabilities: point-in-time,
               the only version allowed in return/backtest analysis.

Usage:
    python -m src.regimes
"""
import logging
import sys
import warnings

import numpy as np
import pandas as pd
from hmmlearn.hmm import GaussianHMM
from scipy.optimize import linear_sum_assignment
from scipy.special import logsumexp
from scipy.stats import multivariate_normal

from src import db
from src.config import REPORTS_DIR

warnings.filterwarnings("ignore", module="hmmlearn")
logging.getLogger("hmmlearn").setLevel(logging.ERROR)  # EM "not converging" chatter on non-best seeds

SAMPLE_START = "1987-01-01"   # first full year with credit spreads
K = 4                         # main specification (K=5 reported as robustness)
N_SEEDS = 10
OOS_START = "1997-01-01"      # first out-of-sample week (10 years of training)
REFIT_EVERY_WEEKS = 52
UNRATE_CLIP = (-2.0, 3.0)     # stop the 2020 spike (+11pp) from getting a state of its own

# Rule-based baseline thresholds
CREDIT_STRESS_Z = 1.0         # Baa-10y spread > 1 sd above its trailing 3-year mean

STATE_NAMES = ["Recovery", "Late cycle calm", "Late cycle stress", "Contraction"]


# ----------------------------------------------------------------------------- data
def load_inputs(conn) -> tuple[pd.DataFrame, pd.DataFrame]:
    w = pd.read_sql("SELECT * FROM features_weekly", conn, parse_dates=["date"]).set_index("date")
    w = w[w.index >= SAMPLE_START]
    X = pd.DataFrame({
        "slope_10y3m": w["slope_10y3m"],
        "baa10y": w["baa10y"],
        "log_rv": np.log(w["rv_21d"]),
        "unrate_chg_12m": w["unrate_chg_12m"].clip(*UNRATE_CLIP),
    }).dropna()
    return X, w.reindex(X.index)


# ----------------------------------------------------------------------------- rule-based
def rule_regimes(w: pd.DataFrame) -> pd.Series:
    inverted = w["slope_10y3m"] < 0
    stress = w["baa10y_z3y"] > CREDIT_STRESS_Z
    out = np.select(
        [~inverted & ~stress, inverted & ~stress, inverted & stress, ~inverted & stress],
        ["Expansion", "Late cycle (inverted)", "Inverted + stress", "Stress (steep curve)"],
        default="n/a",
    )
    return pd.Series(out, index=w.index, name="rule_regime")


# ----------------------------------------------------------------------------- HMM
def fit_hmm(Z: np.ndarray, k: int, seeds: int = N_SEEDS) -> GaussianHMM:
    best, best_ll = None, -np.inf
    for s in range(seeds):
        m = GaussianHMM(k, covariance_type="full", n_iter=500, tol=1e-4, random_state=s)
        m.fit(Z)
        ll = m.score(Z)
        if ll > best_ll:
            best, best_ll = m, ll
    return best


def n_params(k: int, d: int) -> int:
    return k * (k - 1) + (k - 1) + k * d + k * d * (d + 1) // 2


def filtered_proba(m: GaussianHMM, Z: np.ndarray) -> np.ndarray:
    """Forward algorithm: P(state_t | obs_1..t). Uses no future information."""
    logB = np.column_stack([multivariate_normal(m.means_[i], m.covars_[i], allow_singular=True).logpdf(Z)
                            for i in range(m.n_components)])
    logA = np.log(m.transmat_ + 1e-300)
    alpha = np.empty_like(logB)
    alpha[0] = np.log(m.startprob_ + 1e-300) + logB[0]
    alpha[0] -= logsumexp(alpha[0])
    for t in range(1, len(Z)):
        alpha[t] = logsumexp(alpha[t - 1][:, None] + logA, axis=0) + logB[t]
        alpha[t] -= logsumexp(alpha[t])
    return np.exp(alpha)


def name_states(means: pd.DataFrame) -> dict[int, str]:
    """Deterministic economic labels from state means (original units)."""
    left = list(means.index)
    contraction = means.loc[left, "unrate_chg_12m"].idxmax(); left.remove(contraction)
    recovery = means.loc[left, "slope_10y3m"].idxmax(); left.remove(recovery)
    stress_score = means.loc[left, "baa10y"].rank() + means.loc[left, "log_rv"].rank()
    late_stress = stress_score.idxmax(); left.remove(late_stress)
    late_calm = left[0]
    return {recovery: "Recovery", late_calm: "Late cycle calm",
            late_stress: "Late cycle stress", contraction: "Contraction"}


def oos_regimes(X: pd.DataFrame, ref_means_z: np.ndarray, ref_names: dict[int, str],
                mu: pd.Series, sd: pd.Series) -> pd.DataFrame:
    """Expanding-window yearly refits; filtered probabilities for each following year.

    States from each refit are matched to the full-sample reference states (Hungarian
    algorithm on means) so labels stay consistent. The reference is used only for
    naming, never for the probabilities themselves.
    """
    dates = X.index
    refit_points = list(range(dates.searchsorted(pd.Timestamp(OOS_START)), len(dates), REFIT_EVERY_WEEKS))
    probs = pd.DataFrame(np.nan, index=dates, columns=STATE_NAMES)
    for j, start in enumerate(refit_points):
        end = refit_points[j + 1] if j + 1 < len(refit_points) else len(dates)
        train = X.iloc[:start]
        tmu, tsd = train.mean(), train.std()                     # training-only scaling
        m = fit_hmm(((train - tmu) / tsd).values, K, seeds=5)
        p = filtered_proba(m, ((X.iloc[:end] - tmu) / tsd).values)[start:end]
        # map refit states -> reference states
        refit_means = (m.means_ * tsd.values + tmu.values - mu.values) / sd.values
        cost = ((refit_means[:, None, :] - ref_means_z[None, :, :]) ** 2).sum(-1)
        rows, cols = linear_sum_assignment(cost)
        for r, cidx in zip(rows, cols):
            probs.iloc[start:end, STATE_NAMES.index(ref_names[cidx])] = p[:, r]
    return probs


# ----------------------------------------------------------------------------- reporting
def episodes(states: pd.Series, min_weeks: int = 8) -> pd.DataFrame:
    grp = (states != states.shift()).cumsum()
    ep = states.groupby(grp).agg(state="first").assign(
        start=states.index.to_series().groupby(grp).min().dt.date.values,
        end=states.index.to_series().groupby(grp).max().dt.date.values,
        weeks=states.groupby(grp).size().values)
    return ep[ep["weeks"] >= min_weeks].reset_index(drop=True)


def profile(states: pd.Series, X: pd.DataFrame, w: pd.DataFrame, order: list[str]) -> pd.DataFrame:
    df = X.assign(rv_21d=np.exp(X["log_rv"]), vix=w["vix"], cpi_yoy=w["cpi_yoy"],
                  nber_recession=w["label_usrec"], state=states).drop(columns="log_rv")
    g = df.groupby("state")
    out = g.mean().round(2)
    out.insert(0, "share_of_weeks", (g.size() / len(df)).round(3))
    runs = states.groupby((states != states.shift()).cumsum()).agg(["first", "size"])
    out.insert(1, "avg_spell_weeks", runs.groupby("first")["size"].mean().round(1))
    return out.reindex([o for o in order if o in out.index])


def main():
    conn = db.connect()
    X, w = load_inputs(conn)
    mu, sd = X.mean(), X.std()
    Z = ((X - mu) / sd).values
    print(f"HMM sample: {len(X)} weeks, {X.index.min().date()} -> {X.index.max().date()}")

    # --- model selection table
    sel, models = [], {}
    for k in range(2, 7):
        m = fit_hmm(Z, k)
        models[k] = m
        ll = m.score(Z)
        st = m.predict(Z)
        sel.append({"K": k, "log_lik": round(ll), "BIC": round(-2 * ll + n_params(k, Z.shape[1]) * np.log(len(Z))),
                    "switches": int((np.diff(st) != 0).sum()),
                    "min_state_share": round(np.bincount(st, minlength=k).min() / len(st), 3)})
    sel = pd.DataFrame(sel)
    print(sel.to_string(index=False))

    # --- main model (full sample, smoothed: descriptive)
    m = models[K]
    means = pd.DataFrame(m.means_ * sd.values + mu.values, columns=X.columns)
    names = name_states(means)
    smooth = pd.DataFrame(m.predict_proba(Z), index=X.index).rename(columns=names)[STATE_NAMES]
    hmm_state = smooth.idxmax(axis=1)
    trans = pd.DataFrame(m.transmat_, index=[names[i] for i in range(K)],
                         columns=[names[i] for i in range(K)]).loc[STATE_NAMES, STATE_NAMES].round(3)

    # --- robustness: K=5 crosstab vs K=4
    st5 = pd.Series(models[5].predict(Z), index=X.index)
    m5 = pd.DataFrame(models[5].means_ * sd.values + mu.values, columns=X.columns).round(2)
    xt5 = pd.crosstab(hmm_state, st5.map(lambda s: f"K5_s{s}"), normalize="columns").round(2)

    # --- out-of-sample (expanding refits, filtered)
    ref_means_z = m.means_  # already standardized with full-sample mu/sd
    print("Running expanding-window refits (yearly)...")
    oos = oos_regimes(X, ref_means_z, names, mu, sd)
    valid = oos.notna().all(axis=1)
    oos_state = pd.Series(pd.NA, index=oos.index, dtype="object")
    oos_state[valid] = oos[valid].idxmax(axis=1)

    # --- rule-based
    rule = rule_regimes(w)

    # --- assemble + save
    out = pd.DataFrame({"rule_regime": rule, "hmm_state": hmm_state, "hmm_oos_state": oos_state}, index=X.index)
    for n in STATE_NAMES:
        slug = n.lower().replace(" ", "_")
        out[f"hmm_p_{slug}"] = smooth[n]
        out[f"hmm_oos_p_{slug}"] = oos[n]
    out.index.name = "date"
    for tbl, df in (("regimes_weekly", out), ("regimes_monthly", out.resample("ME").last())):
        df = df.reset_index()
        df["date"] = df["date"].dt.strftime("%Y-%m-%d")
        df.to_sql(tbl, conn, if_exists="replace", index=False)
    conn.commit()

    # --- diagnostics
    rule_order = ["Expansion", "Late cycle (inverted)", "Inverted + stress", "Stress (steep curve)"]
    prof_hmm = profile(hmm_state, X, w, STATE_NAMES)
    prof_oos = profile(oos_state.dropna(), X.loc[oos_state.dropna().index], w.loc[oos_state.dropna().index], STATE_NAMES)
    prof_rule = profile(rule, X, w, rule_order)
    oos_mask = oos_state.notna()
    agree = (oos_state[oos_mask] == hmm_state[oos_mask]).mean()
    xt_rule = pd.crosstab(rule, hmm_state, normalize="index").reindex(index=rule_order, columns=STATE_NAMES).round(2)
    rec = w["label_usrec"] == 1
    rec_share = pd.DataFrame({
        "HMM (full sample)": hmm_state[rec].value_counts(normalize=True),
        "HMM (out-of-sample)": oos_state[rec & oos_mask].value_counts(normalize=True),
    }).reindex(STATE_NAMES).fillna(0).round(2)
    current = out.iloc[-1]

    for title, df in [("State profiles (full-sample HMM)", prof_hmm), ("Transition matrix", trans),
                      ("State profiles (out-of-sample HMM)", prof_oos), ("Rule-based profiles", prof_rule),
                      ("Rule vs HMM", xt_rule), ("NBER recession weeks by state", rec_share)]:
        print(f"\n=== {title} ===\n{df.to_string()}")
    print(f"\nOOS filtered vs full-sample smoothed agreement: {agree:.1%}")
    print("\nHMM episodes (>= 8 weeks):")
    print(episodes(hmm_state).to_string(index=False))
    print("\nLatest week:", current.name.date(), dict(current[["rule_regime", "hmm_state", "hmm_oos_state"]]))

    # --- report
    md = [
        "# Phase 3: Regime detection\n",
        f"Sample: weekly, {X.index.min().date()} to {X.index.max().date()} ({len(X)} weeks).\n",
        "HMM inputs (standardized): 10y-3m slope, Baa-10y credit spread, log 21-day realized vol, "
        f"12-month change in unemployment (clipped to {UNRATE_CLIP}).\n",
        "\n## Model selection\n\n", sel.to_markdown(index=False),
        f"\n\nBIC keeps falling as K grows (typical with ~2,000 observations), so K={K} was chosen for "
        "interpretability: each state maps to a distinct cycle phase. K=5 is shown below as a robustness check.\n",
        "\n## HMM state profiles (full sample, smoothed; descriptive only)\n\n", prof_hmm.to_markdown(),
        "\n\n## Transition matrix (weekly)\n\n", trans.to_markdown(),
        "\n\n## HMM episodes (>= 8 weeks)\n\n", episodes(hmm_state).to_markdown(index=False),
        f"\n\n## Out-of-sample HMM (yearly expanding refits, filtered probabilities, {OOS_START}+)\n\n",
        f"Agreement with full-sample smoothed states: **{agree:.1%}** of weeks.\n\n", prof_oos.to_markdown(),
        "\n\n## NBER recession weeks by state\n\n", rec_share.to_markdown(),
        f"\n\n## Rule-based baseline\n\nInverted = 10y-3m < 0; stress = Baa-10y z-score (3y) > {CREDIT_STRESS_Z}.\n\n",
        prof_rule.to_markdown(), "\n\n### Rule regime vs HMM state (row shares)\n\n", xt_rule.to_markdown(),
        f"\n\n## Robustness: K=5 state means\n\n", m5.to_markdown(),
        "\n\nShare of each K=5 state falling in each K=4 state:\n\n", xt5.to_markdown(),
        f"\n\n## Latest week ({current.name.date()})\n\n",
        f"- Rule-based: **{current['rule_regime']}**\n- HMM (full sample): **{current['hmm_state']}**\n"
        f"- HMM (out-of-sample): **{current['hmm_oos_state']}**  \n  probabilities: "
        + ", ".join(f"{n} {current[f'hmm_oos_p_{n.lower().replace(' ', '_')}']:.2f}" for n in STATE_NAMES) + "\n",
    ]
    REPORTS_DIR.mkdir(exist_ok=True)
    (REPORTS_DIR / "phase3_regimes.md").write_text("".join(md), encoding="utf-8")
    print(f"\nWrote {REPORTS_DIR / 'phase3_regimes.md'}")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
