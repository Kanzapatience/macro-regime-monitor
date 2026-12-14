"""Phase 6: entry point for the n8n workflows.

    python -m src.monitor daily    refresh data, rebuild features, evaluate alert rules
    python -m src.monitor weekly   daily + refit regimes and recession model, build weekly facts
    python -m src.monitor status   evaluate alerts on the current database, no refresh, no state change

stdout carries exactly one JSON object (n8n parses it); all logs go to stderr.
Alerts fire on state TRANSITIONS only (state kept in SQLite table alert_state), so a condition
that stays on does not re-send every day. The first run records the current state silently.
"""
import json
import math
import os
import sys
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd
from dotenv import load_dotenv

from src import dashboard, db, features, ingest_equity, ingest_fred, recession, regimes
from src.config import REPORTS_DIR, ROOT

STATES = ["Recovery", "Late cycle calm", "Late cycle stress", "Contraction"]


# ----------------------------------------------------------------------------- helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean(x):
    """JSON-safe scalars (NaN -> None, numpy -> python)."""
    if isinstance(x, (np.floating, float)):
        return None if math.isnan(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (pd.Timestamp, date)):
        return x.strftime("%Y-%m-%d")
    return x


def email_config() -> dict:
    load_dotenv(ROOT / ".env")
    to, frm = os.getenv("ALERT_EMAIL_TO", "").strip(), os.getenv("ALERT_EMAIL_FROM", "").strip()
    if not to or not frm:
        raise SystemExit("ALERT_EMAIL_TO / ALERT_EMAIL_FROM missing in .env")
    return {"to": to, "from": frm}


# ----------------------------------------------------------------------------- refresh
def refresh(full_models: bool) -> list[str]:
    """Incremental ingest + feature rebuild (+ model refits). Returns ingest error messages."""
    started = now_iso()
    start = (date.today() - timedelta(days=60)).isoformat()
    with redirect_stdout(sys.stderr):
        ingest_fred.main(["--start", start])
        ingest_equity.main([])
        features.main()
        if full_models:
            regimes.main()
            recession.main()
        dashboard.main()          # reports/dashboard.html stays current
    conn = db.connect()
    errs = pd.read_sql("SELECT item, message FROM ingest_log WHERE status='error' AND ts >= ?", conn, params=(started,))
    conn.close()
    return [f"{r.item}: {r.message}" for r in errs.itertuples()]


# ----------------------------------------------------------------------------- alert rules
def rule_inputs(conn) -> dict:
    d = pd.read_sql("SELECT * FROM features_daily ORDER BY date DESC LIMIT 40", conn,
                    parse_dates=["date"]).sort_values("date").set_index("date")
    last = d.iloc[-1]
    rp = pd.read_sql("SELECT date, p_oos FROM recession_prob_monthly WHERE p_oos IS NOT NULL "
                     "ORDER BY date DESC LIMIT 1", conn)
    rg = pd.read_sql("SELECT date, hmm_oos_state FROM regimes_weekly WHERE hmm_oos_state IS NOT NULL "
                     "ORDER BY date DESC LIMIT 1", conn)
    return {
        "data_date": d["y10"].last_valid_index(),
        "slope_10y3m_5d": d["slope_10y3m"].tail(5).mean(),
        "slope_10y2y_5d": d["slope_10y2y"].tail(5).mean(),
        "baa10y_z3y": last["baa10y_z3y"],
        "hy_oas_chg_21d": d["hy_oas"].dropna().iloc[-1] - d["hy_oas"].dropna().iloc[-22] if d["hy_oas"].notna().sum() > 22 else np.nan,
        "vix": d["vix"].dropna().iloc[-1],
        "sahm": last["sahm"],
        "recession_prob": rp["p_oos"].iloc[0] if len(rp) else np.nan,
        "hmm_oos_state": rg["hmm_oos_state"].iloc[0] if len(rg) else None,
    }


# Each threshold rule: on when on(x); once on, stays on until off(x) (hysteresis avoids flapping)
RULES = [
    {"rule": "curve_10y3m", "metric": "slope_10y3m_5d", "fmt": "{:+.2f}pp (5-day avg)",
     "on": lambda x: x < 0, "off": lambda x: x > 0,
     "title_on": "10y-3m yield curve INVERTED", "sev_on": "warning",
     "msg_on": "The 10y-3m inversion preceded all 8 US recessions since 1962, by 6-17 months (median 12). "
               "False alarms: 1966-67 and 2022-24. During past inversions equities still beat their average.",
     "title_off": "10y-3m yield curve UN-INVERTED (re-steepening)", "sev_off": "warning",
     "msg_off": "After sustained inversions, recessions began a median 1 month after re-steepening "
                "(range 7 months before to 7 months after)."},
    {"rule": "curve_10y2y", "metric": "slope_10y2y_5d", "fmt": "{:+.2f}pp (5-day avg)",
     "on": lambda x: x < 0, "off": lambda x: x > 0,
     "title_on": "2s10s yield curve INVERTED", "sev_on": "info",
     "msg_on": "2s10s inverted before 6 of the 7 recessions since 1976 (11-23 months ahead); it did not invert before 2020.",
     "title_off": "2s10s yield curve UN-INVERTED", "sev_off": "info", "msg_off": "2s10s spread back above zero."},
    {"rule": "credit_stress", "metric": "baa10y_z3y", "fmt": "z = {:+.2f}",
     "on": lambda x: x > 1.0, "off": lambda x: x < 0.5,
     "title_on": "Credit stress: Baa spread > 1 sd above its 3-year mean", "sev_on": "warning",
     "msg_on": "In the 1997-2026 backtest, holding T-bills while this signal was on cut the max drawdown "
               "from -55% to -24% (Sharpe 0.48 -> 0.69), mostly via 2008.",
     "title_off": "Credit stress cleared (z < 0.5)", "sev_off": "info", "msg_off": "Baa spread back near its 3-year norm."},
    {"rule": "hy_oas_jump", "metric": "hy_oas_chg_21d", "fmt": "{:+.2f}pp over 21 days",
     "on": lambda x: x > 1.0, "off": lambda x: x < 0.25,
     "title_on": "High-yield spread jumped > 1pp in a month", "sev_on": "warning",
     "msg_on": "A fast widening of HY spreads signals rapidly tightening credit conditions.",
     "title_off": "High-yield spread stabilised", "sev_off": "info", "msg_off": "21-day HY OAS change back below +0.25pp."},
    {"rule": "vix_spike", "metric": "vix", "fmt": "{:.1f}",
     "on": lambda x: x >= 30, "off": lambda x: x < 25,
     "title_on": "VIX at or above 30", "sev_on": "warning",
     "msg_on": "Equity volatility is in stress territory.",
     "title_off": "VIX back below 25", "sev_off": "info", "msg_off": "Volatility has normalised."},
    {"rule": "sahm_rule", "metric": "sahm", "fmt": "{:.2f}",
     "on": lambda x: x >= 0.5, "off": lambda x: x < 0.3,
     "title_on": "Sahm rule TRIGGERED (>= 0.5)", "sev_on": "warning",
     "msg_on": "Historically the Sahm rule fired 2-4 months AFTER recessions began (7 of 8 cases): it confirms rather than predicts.",
     "title_off": "Sahm rule back below 0.3", "sev_off": "info", "msg_off": "Labour-market deterioration has eased."},
    {"rule": "recession_prob", "metric": "recession_prob", "fmt": "{:.0%}",
     "on": lambda x: x >= 0.30, "off": lambda x: x < 0.20,
     "title_on": "Recession probability (12m ahead) >= 30%", "sev_on": "warning",
     "msg_on": "Out-of-sample probit on the 10y-3m spread. Before real recessions it peaked at 27-41%; "
               "during the 2022-24 false alarm it reached 69%.",
     "title_off": "Recession probability back below 20%", "sev_off": "info", "msg_off": "Curve-implied recession risk has receded."},
]


def evaluate(conn, include_regime: bool, record: bool = True) -> tuple[list[dict], dict]:
    x = rule_inputs(conn)
    data_date = clean(x["data_date"])
    state = pd.read_sql("SELECT * FROM alert_state", conn).set_index("rule")
    alerts, ts = [], now_iso()

    def emit(rule, direction, sev, title, msg, value_txt):
        a = {"rule": rule, "direction": direction, "severity": sev, "title": title,
             "value": value_txt, "message": msg, "data_date": data_date}
        alerts.append(a)
        if record:
            conn.execute("INSERT INTO alert_log (ts, data_date, rule, direction, severity, title, message) "
                         "VALUES (?,?,?,?,?,?,?)", (ts, data_date, rule, direction, sev, title, f"{value_txt}. {msg}"))

    def save(rule, active, value, since):
        if record:
            conn.execute("INSERT OR REPLACE INTO alert_state VALUES (?,?,?,?,?)", (rule, active, value, since, ts))

    for r in RULES:
        v = x[r["metric"]]
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        v_txt = r["fmt"].format(v)
        if r["rule"] not in state.index:                      # bootstrap: record silently
            save(r["rule"], int(bool(r["on"](v))), v_txt, data_date)
            continue
        was = bool(state.at[r["rule"], "active"])
        now = (not r["off"](v)) if was else bool(r["on"](v))
        if now != was:
            d = "on" if now else "off"
            emit(r["rule"], d, r[f"sev_{d}"], r[f"title_{d}"], r[f"msg_{d}"], v_txt)
            save(r["rule"], int(now), v_txt, data_date)
        else:
            save(r["rule"], int(now), v_txt, state.at[r["rule"], "since"])

    if include_regime and x["hmm_oos_state"]:
        cur = x["hmm_oos_state"]
        if "hmm_regime" not in state.index:
            save("hmm_regime", 1, cur, data_date)
        elif state.at["hmm_regime", "value"] != cur:
            prev = state.at["hmm_regime", "value"]
            emit("hmm_regime", "change", "warning" if cur in ("Late cycle stress", "Contraction") else "info",
                 f"Regime change: {prev} -> {cur}", "Out-of-sample HMM regime (weekly). Regimes separate risk "
                 "far better than returns: equity vol ~15% in Late cycle calm vs ~23% in Contraction.", cur)
            save("hmm_regime", 1, cur, data_date)
    if record:
        conn.commit()
    return alerts, x


# ----------------------------------------------------------------------------- snapshot & HTML
SNAPSHOT = [  # column, label, format, change format
    ("y3m_bey", "3m T-bill (BEY)", "{:.2f}%", "{:+.2f}"), ("y2", "2y Treasury", "{:.2f}%", "{:+.2f}"),
    ("y10", "10y Treasury", "{:.2f}%", "{:+.2f}"), ("y30", "30y Treasury", "{:.2f}%", "{:+.2f}"),
    ("slope_10y3m", "10y-3m spread", "{:+.2f}pp", "{:+.2f}"), ("slope_10y2y", "2s10s spread", "{:+.2f}pp", "{:+.2f}"),
    ("baa10y", "Baa-10y credit spread", "{:.2f}pp", "{:+.2f}"), ("hy_oas", "High-yield OAS", "{:.2f}pp", "{:+.2f}"),
    ("vix", "VIX", "{:.1f}", "{:+.1f}"), ("gspc", "S&P 500", "{:,.0f}", "{:+.1%}"),
]


def snapshot(conn, lookback_days: int) -> pd.DataFrame:
    d = pd.read_sql("SELECT * FROM features_daily ORDER BY date DESC LIMIT 400", conn,
                    parse_dates=["date"]).sort_values("date").set_index("date")
    rows = []
    for col, label, fmt, cfmt in SNAPSHOT:
        s = d[col].dropna()
        if s.empty:
            continue
        now = s.iloc[-1]
        past = s[s.index <= s.index[-1] - pd.Timedelta(days=lookback_days)]
        chg = (now / past.iloc[-1] - 1) if col == "gspc" and len(past) else (now - past.iloc[-1] if len(past) else np.nan)
        rows.append({"metric": label, "level": fmt.format(now),
                     "change": cfmt.format(chg) if not (isinstance(chg, float) and math.isnan(chg)) else "",
                     "as_of": s.index[-1].strftime("%Y-%m-%d"), "_col": col, "_level": now, "_chg": chg})
    return pd.DataFrame(rows)


def html_table(df: pd.DataFrame, cols: list[str], headers: list[str]) -> str:
    th = "".join(f'<th style="text-align:left;padding:4px 10px;border-bottom:1px solid #ccc">{h}</th>' for h in headers)
    trs = "".join("<tr>" + "".join(f'<td style="padding:3px 10px">{r[c]}</td>' for c in cols) + "</tr>"
                  for _, r in df.iterrows())
    return f'<table style="border-collapse:collapse;font-family:Arial,sans-serif;font-size:13px"><tr>{th}</tr>{trs}</table>'


def alerts_html(alerts: list[dict]) -> str:
    color = {"warning": "#b45309", "info": "#1d4ed8", "error": "#b91c1c"}
    return "".join(
        f'<div style="margin:0 0 12px 0;padding:8px 12px;border-left:4px solid {color.get(a["severity"], "#555")};'
        f'font-family:Arial,sans-serif;font-size:14px"><b>{a["title"]}</b> &mdash; {a["value"]}<br>'
        f'<span style="color:#444">{a["message"]}</span></div>' for a in alerts)


# ----------------------------------------------------------------------------- weekly facts
def regime_context(conn, state: str) -> dict:
    """Historical behaviour of the S&P 500 in this out-of-sample regime (Phase 4 data)."""
    from src.returns import load
    df = load(conn)
    d = df[df["hmm_oos_state"] == state]
    if d.empty:
        return {}
    xs = d["eq_ret_next"] - d["cash_ret_next"]
    return {"weeks_in_sample": int(len(d)),
            "ann_vol_pct": clean(100 * d["eq_ret_next"].std() * np.sqrt(52)),
            "avg_fwd_6m_max_drawdown_pct": clean(d["fwd_mdd_6m"].mean()),
            "mean_fwd_6m_excess_return_pct": clean(d["xs_6m"].mean()),
            "ann_excess_return_pct": clean(100 * xs.mean() * 52),
            "all_weeks_ann_vol_pct": clean(100 * df.loc[df["hmm_oos_state"].notna(), "eq_ret_next"].std() * np.sqrt(52))}


def weekly_facts(conn, alerts_now: list[dict]) -> dict:
    snap = snapshot(conn, 7)
    snap4 = snapshot(conn, 28).set_index("_col")
    rg = pd.read_sql("SELECT * FROM regimes_weekly ORDER BY date DESC", conn)
    cur = rg.iloc[0]
    run = int((rg["hmm_oos_state"] == cur["hmm_oos_state"]).cumprod().sum())
    rp = pd.read_sql("SELECT date, slope_10y3m, p_oos FROM recession_prob_monthly WHERE p_oos IS NOT NULL "
                     "ORDER BY date DESC LIMIT 4", conn)
    f = pd.read_sql("SELECT * FROM features_daily ORDER BY date DESC LIMIT 8", conn).iloc[0]
    f_prev = pd.read_sql("SELECT * FROM features_daily ORDER BY date DESC LIMIT 8", conn).iloc[-1]
    week_alerts = pd.read_sql("SELECT data_date, title, message FROM alert_log WHERE ts >= ? ORDER BY id",
                              conn, params=((datetime.now(timezone.utc) - timedelta(days=7)).isoformat(),))
    releases = [name for name, col in (("Jobs report (unemployment)", "unrate_period"), ("CPI", "cpi_period"))
                if f[col] != f_prev[col]]
    slug = lambda s: s.lower().replace(" ", "_")
    return {
        "week_ending": clean(pd.Timestamp(f["date"])),
        "markets": [{"metric": r["metric"], "level": r["level"], "change_1w": r["change"],
                     "change_4w": snap4.at[r["_col"], "change"] if r["_col"] in snap4.index else "", "as_of": r["as_of"]}
                    for _, r in snap.iterrows()],
        "equity_state": {"drawdown_from_1y_high_pct": clean(f["gspc_dd_252d"]), "return_3m_pct": clean(f["gspc_ret_63d"]),
                         "above_200dma": bool(f["gspc_above_200dma"]), "vix_1y_percentile": clean(f["vix_pct_1y"]),
                         "realized_vol_21d_pct": clean(f["rv_21d"])},
        "macro": {"unemployment_rate": clean(f["unrate"]), "unemployment_period": f["unrate_period"],
                  "unemployment_change_12m": clean(f["unrate_chg_12m"]), "cpi_yoy_pct": clean(f["cpi_yoy"]),
                  "cpi_3m_annualized_pct": clean(f["cpi_3m_ann"]), "cpi_period": f["cpi_period"],
                  "sahm_indicator": clean(f["sahm"]), "initial_claims_4wk_avg": clean(f["claims_4wk"]),
                  "claims_4wk_yoy_pct": clean(f["claims_4wk_yoy"]), "new_releases_this_week": releases},
        "curve": {"slope_10y3m": clean(f["slope_10y3m"]), "inverted_10y3m": bool(f["inv_10y3m"] == 1),
                  "days_inverted_10y3m": clean(f["inv_10y3m_run"]), "slope_10y2y": clean(f["slope_10y2y"]),
                  "credit_z3y": clean(f["baa10y_z3y"])},
        "regime": {"hmm_out_of_sample": cur["hmm_oos_state"], "weeks_in_current_state": run,
                   "state_4_weeks_ago": rg.iloc[min(4, len(rg) - 1)]["hmm_oos_state"],
                   "probabilities": {s: clean(cur[f"hmm_oos_p_{slug(s)}"]) for s in STATES},
                   "rule_based": cur["rule_regime"],
                   "historical_behaviour_in_this_state": regime_context(conn, cur["hmm_oos_state"])},
        "recession_model": {"p_recession_12m_ahead": clean(rp["p_oos"].iloc[0]), "month": rp["date"].iloc[0][:7],
                            "p_3_months_earlier": clean(rp["p_oos"].iloc[-1]) if len(rp) > 3 else None},
        "alerts_this_week": [{"date": r.data_date, "title": r.title, "detail": r.message}
                             for r in week_alerts.itertuples()] + [a for a in alerts_now if a["rule"] == "hmm_regime"],
        "alert_thresholds": {
            "curve_inversion": "10y-3m or 2s10s 5-day average below 0",
            "credit_stress": "Baa-10y z-score (3y) above 1.0 (clears below 0.5)",
            "high_yield_jump": "HY OAS up more than 1pp in 21 trading days",
            "vix": "VIX at or above 30 (clears below 25)",
            "sahm_rule": "Sahm indicator at or above 0.5",
            "recession_probability": "12m-ahead probability at or above 30% (clears below 20%)",
        },
        "research_findings": [
            "Out-of-sample HMM regimes do NOT predict different average returns (p > 0.5); they DO separate risk: "
            "equity vol ~15% in Late cycle calm vs ~23% in Contraction, deeper 6-month drawdowns in stress states.",
            "10y-3m inversion preceded all 8 recessions since 1962 by 6-17 months (median 12); false alarms 1966-67 and 2022-24.",
            "Credit stress (Baa spread z > 1) is the most useful risk-off filter in backtests; curve inversion alone is not.",
            "Sahm rule confirms recessions 2-4 months after they start.",
        ],
    }


WRITING_RULES = [
    "Use only numbers that appear in the facts. Do not invent data, prices, news or events, and do not forecast market levels.",
    "Explain what changed this week and what it means for the regime and recession signals, in plain language.",
    "Stay consistent with research_findings: regimes describe risk (volatility, drawdowns), not expected returns; "
    "a curve inversion is a long-lead warning (6-17 months), not a timing signal; the Sahm rule confirms recessions "
    "after they start. Do not overstate.",
    "If alerts_this_week is not empty, lead with them.",
    "In 'What to watch', say how far the key signals are from their alert_thresholds.",
    "250-400 words, short sections: Rates and curve; Credit and volatility; Macro data; Regime and recession risk; What to watch.",
]


def weekly_prompt(facts: dict) -> str:
    """Ready-to-paste prompt for a Claude chat (claude.ai): instructions + the week's facts."""
    rules = "\n".join(f"- {r}" for r in WRITING_RULES)
    return (f"Please draft my weekly macro monitor email. The JSON below holds the facts my yield-curve and macro "
            f"regime monitor computed for the week ending {facts['week_ending']}.\n\n"
            f"Rules:\n{rules}\n"
            "- Start with a subject line, then the body. Plain text with simple headings and bullets that paste "
            "cleanly into Gmail (no tables, no code blocks).\n\n"
            f"Facts:\n```json\n{json.dumps(facts, indent=2)}\n```\n")


def weekly_email_html(facts: dict, prompt: str, alerts: list[dict]) -> str:
    esc = prompt.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (f'<h2 style="font-family:Arial,sans-serif">Weekly macro facts &mdash; week ending {facts["week_ending"]}</h2>'
            + alerts_html(alerts)
            + facts_html(facts)
            + '<h3 style="font-family:Arial,sans-serif">Prompt for Claude</h3>'
              '<p style="font-family:Arial,sans-serif;font-size:13px">Copy everything in the box into a new chat at '
              'claude.ai; Claude will draft the email from these numbers only.</p>'
            + f'<pre style="white-space:pre-wrap;font-size:12px;background:#f4f4f4;padding:10px;border:1px solid #ddd">{esc}</pre>'
            + "<p style='font-family:Arial,sans-serif;font-size:11px;color:#777'>Research tool, not investment advice.</p>")


def facts_html(facts: dict) -> str:
    mk = pd.DataFrame(facts["markets"])
    reg = facts["regime"]
    probs = ", ".join(f"{k} {v:.0%}" for k, v in reg["probabilities"].items() if v is not None)
    rm = facts["recession_model"]
    return (html_table(mk, ["metric", "level", "change_1w", "change_4w", "as_of"], ["Metric", "Level", "1w chg", "4w chg", "As of"])
            + f'<p style="font-family:Arial,sans-serif;font-size:13px"><b>Regime (HMM, out-of-sample):</b> {reg["hmm_out_of_sample"]} '
              f'({reg["weeks_in_current_state"]} weeks; {probs}). <b>Rule-based:</b> {reg["rule_based"]}.<br>'
              f'<b>Recession probability, 12m ahead:</b> {rm["p_recession_12m_ahead"]:.0%} ({rm["month"]}).</p>')


# ----------------------------------------------------------------------------- main
def main(argv=None):
    mode = (argv or sys.argv[1:] or ["daily"])[0]
    email = email_config()
    errors = refresh(full_models=(mode == "weekly")) if mode in ("daily", "weekly") else []
    conn = db.connect()
    alerts, x = evaluate(conn, include_regime=(mode == "weekly"), record=(mode != "status"))
    if errors:
        alerts.append({"rule": "ingest_error", "direction": "on", "severity": "error",
                       "title": f"Data ingestion errors ({len(errors)})", "value": "see details",
                       "message": "; ".join(errors)[:1000], "data_date": clean(x["data_date"])})
    data_date = clean(x["data_date"])
    out = {"mode": mode, "run_at": now_iso(), "data_as_of": data_date, "email": email,
           "alert_count": len(alerts), "alerts": alerts}

    if mode in ("daily", "status"):
        snap = snapshot(conn, 1)
        out["subject"] = (f"[Macro monitor] {len(alerts)} alert{'s' if len(alerts) != 1 else ''}: "
                          + "; ".join(a["title"] for a in alerts))[:180] if alerts else "[Macro monitor] no alerts"
        out["html"] = (f'<h2 style="font-family:Arial,sans-serif">Macro monitor &mdash; data as of {data_date}</h2>'
                       + alerts_html(alerts)
                       + "<h3 style='font-family:Arial,sans-serif'>Snapshot (1-day change)</h3>"
                       + html_table(snap, ["metric", "level", "change", "as_of"], ["Metric", "Level", "1d chg", "As of"])
                       + "<p style='font-family:Arial,sans-serif;font-size:11px;color:#777'>Automated alert from the "
                         "yield-curve & macro regime monitor. Research tool, not investment advice.</p>")
    else:
        facts = weekly_facts(conn, alerts)
        out["facts"] = facts
        out["facts_html"] = facts_html(facts)
        out["prompt_text"] = weekly_prompt(facts)
        out["html"] = weekly_email_html(facts, out["prompt_text"], alerts)
        out["subject"] = f"[Macro monitor] Weekly facts + Claude prompt, week ending {facts['week_ending']}"
        wdir = REPORTS_DIR / "weekly"
        wdir.mkdir(parents=True, exist_ok=True)
        (wdir / f"{facts['week_ending']}_facts.json").write_text(json.dumps(facts, indent=2), encoding="utf-8")
        (wdir / f"{facts['week_ending']}_prompt.md").write_text(out["prompt_text"], encoding="utf-8")
    conn.close()
    sys.stdout.write(json.dumps(out, default=clean))
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
