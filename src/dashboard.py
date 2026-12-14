"""Phase 7: static HTML dashboard (reports/dashboard.html).

Reads everything from data/macro.db (no refits), so it is quick and can run after every weekly update.
Charts use plotly.js from its CDN (the page needs internet to draw charts); all data is embedded.

Usage:
    python -m src.dashboard
"""
import json
import sys
from datetime import datetime

import numpy as np
import pandas as pd

from src import db
from src.config import REPORTS_DIR
from src.recession import lead_table, load_monthly, recession_starts
from src.returns import HMM_ORDER, hac_by_regime, load as load_returns, n_episodes

PLOTLY_CDN = "https://cdn.plot.ly/plotly-2.35.2.min.js"


def r(x, nd=2):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), nd)


# ----------------------------------------------------------------------------- data
def recessions(conn) -> list[list[str]]:
    u = pd.read_sql("SELECT date, value FROM observations WHERE series_id='USREC' AND date >= '1960-01-01' "
                    "ORDER BY date", conn, parse_dates=["date"]).set_index("date")["value"]
    grp = (u != u.shift()).cumsum()
    out = []
    for _, g in u[u == 1].groupby(grp[u == 1]):
        out.append([g.index.min().strftime("%Y-%m-%d"), (g.index.max() + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")])
    return out


def kpis(conn) -> list[dict]:
    d = pd.read_sql("SELECT * FROM features_daily ORDER BY date DESC LIMIT 300", conn,
                    parse_dates=["date"]).sort_values("date").set_index("date")
    state = pd.read_sql("SELECT rule, active FROM alert_state", conn).set_index("rule")["active"].to_dict()
    rp = pd.read_sql("SELECT date, p_oos FROM recession_prob_monthly WHERE p_oos IS NOT NULL ORDER BY date", conn)
    rg = pd.read_sql("SELECT date, hmm_oos_state, rule_regime FROM regimes_weekly WHERE hmm_oos_state IS NOT NULL "
                     "ORDER BY date", conn)
    run = int((rg["hmm_oos_state"][::-1] == rg["hmm_oos_state"].iloc[-1]).cumprod().sum())

    def tile(label, col, fmt, unit, rule=None, scale=1, source=""):
        s = d[col].dropna() * scale
        now = s.iloc[-1]
        prev = s[s.index <= s.index[-1] - pd.Timedelta(days=7)]
        chg = now - prev.iloc[-1] if len(prev) else None
        return {"label": label, "value": fmt.format(now) + unit, "change": None if chg is None else f"{chg:+.2f}",
                "as_of": s.index[-1].strftime("%Y-%m-%d"), "alert": bool(state.get(rule, 0)) if rule else False,
                "source": source}

    tiles = [
        tile("10y-3m spread", "slope_10y3m", "{:+.2f}", "pp", "curve_10y3m", source="FRED DGS10, DTB3"),
        tile("2s10s spread", "slope_10y2y", "{:+.2f}", "pp", "curve_10y2y", source="FRED DGS10, DGS2"),
        tile("Credit stress (Baa z, 3y)", "baa10y_z3y", "{:+.2f}", "", "credit_stress", source="FRED BAA10Y"),
        tile("VIX", "vix", "{:.1f}", "", "vix_spike", source="FRED VIXCLS"),
        tile("Unemployment", "unrate", "{:.1f}", "%", "sahm_rule", source="FRED UNRATE (as published)"),
        tile("CPI inflation y/y", "cpi_yoy", "{:.1f}", "%", source="FRED CPIAUCNS"),
    ]
    p_now, p_prev = rp["p_oos"].iloc[-1], rp["p_oos"].iloc[-4] if len(rp) > 3 else None
    tiles.insert(2, {"label": "Recession probability, 12m ahead", "value": f"{100 * p_now:.0f}%",
                     "change": None if p_prev is None else f"{100 * (p_now - p_prev):+.1f}pp vs 3m ago",
                     "as_of": rp["date"].iloc[-1][:7], "alert": bool(state.get("recession_prob", 0)),
                     "source": "Probit on 10y-3m, out-of-sample"})
    tiles.insert(0, {"label": "Regime (HMM, out-of-sample)", "value": rg["hmm_oos_state"].iloc[-1],
                     "change": f"{run} weeks in state", "as_of": rg["date"].iloc[-1], "alert": False,
                     "source": f"Rule-based: {rg['rule_regime'].iloc[-1]}", "regime": True})
    return tiles


def curve(conn) -> dict:
    d = pd.read_sql("SELECT date, y3m_bey, y2, y5, y10, y30 FROM features_daily ORDER BY date DESC LIMIT 300",
                    conn, parse_dates=["date"]).dropna().sort_values("date").set_index("date")
    now = d.iloc[-1]
    ago = d[d.index <= d.index[-1] - pd.DateOffset(years=1)]
    ago = ago.iloc[-1] if len(ago) else d.iloc[0]
    return {"x": ["3m", "2y", "5y", "10y", "30y"],
            "now": [r(v) for v in now.values], "now_date": d.index[-1].strftime("%Y-%m-%d"),
            "ago": [r(v) for v in ago.values], "ago_date": ago.name.strftime("%Y-%m-%d")}


def curve_history(conn) -> dict:
    """Monthly-average curve since the 2y starts (Jun 1976), for the playback slider."""
    d = pd.read_sql("SELECT date, y3m_bey, y2, y5, y10, y30 FROM features_daily WHERE date >= '1976-06-01' ORDER BY date",
                    conn, parse_dates=["date"]).set_index("date")
    m = d.resample("ME").mean()
    m = m[m["y2"].notna()]
    u = pd.read_sql("SELECT date, value FROM observations WHERE series_id='USREC' AND date >= '1976-01-01'",
                    conn, parse_dates=["date"]).set_index("date")["value"]
    u.index = u.index + pd.offsets.MonthEnd(0)
    rec = u.reindex(m.index).fillna(0)  # months NBER hasn't covered yet count as no recession
    return {"date": [i.strftime("%Y-%m") for i in m.index], "y": [[r(v) for v in row] for row in m.values],
            "rec": rec.astype(int).tolist()}


def spread_and_prob(conn) -> dict:
    m = pd.read_sql("SELECT date, slope_10y3m, p_insample, p_oos FROM recession_prob_monthly ORDER BY date", conn)
    return {"date": m["date"].tolist(), "slope": [r(v) for v in m["slope_10y3m"]],
            "p_in": [r(100 * v, 1) if v == v else None for v in m["p_insample"]],
            "p_oos": [r(100 * v, 1) if v == v else None for v in m["p_oos"]]}


def regime_timeline(conn) -> dict:
    rg = pd.read_sql("SELECT date, hmm_oos_state FROM regimes_weekly WHERE hmm_oos_state IS NOT NULL ORDER BY date", conn)
    px = pd.read_sql("SELECT date, sp500tr FROM features_weekly WHERE date >= ? ORDER BY date", conn,
                     params=(rg["date"].iloc[0],))
    px = px[px["date"].isin(rg["date"])]
    codes = rg["hmm_oos_state"].map({s: i for i, s in enumerate(HMM_ORDER)})
    return {"date": rg["date"].tolist(), "state": rg["hmm_oos_state"].tolist(), "code": codes.astype(int).tolist(),
            "px_date": px["date"].tolist(), "px": [r(v, 1) for v in px["sp500tr"]]}


def regime_stats(conn) -> list[dict]:
    df = load_returns(conn)
    d = df[df["hmm_oos_state"].notna()]
    six = d[["hmm_oos_state", "xs_6m"]].dropna()
    tstats, _ = hac_by_regime(six["xs_6m"], six["hmm_oos_state"], HMM_ORDER, lags=26)
    out = []
    for s in HMM_ORDER:
        x = d[d["hmm_oos_state"] == s]
        m6 = six.loc[six["hmm_oos_state"] == s, "xs_6m"].mean()
        se = abs(m6 / tstats[s]) if tstats.get(s) else np.nan
        out.append({"state": s, "weeks": int(len(x)), "episodes": n_episodes(d["hmm_oos_state"], s),
                    "share": r(100 * len(x) / len(d), 1),
                    "vol": r(100 * x["eq_ret_next"].std() * np.sqrt(52), 1),
                    "mdd6": r(x["fwd_mdd_6m"].mean(), 1),
                    "xs6": r(m6, 1), "xs6_ci": r(1.96 * se, 1),
                    "hit6": r(100 * (six.loc[six["hmm_oos_state"] == s, "xs_6m"] > 0).mean(), 0)})
    return out


def leads(conn) -> list[dict]:
    m = load_monthly(conn)
    p = pd.read_sql("SELECT date, p_oos FROM recession_prob_monthly", conn, parse_dates=["date"]).set_index("date")["p_oos"]
    m["p_oos"] = p.reindex(m.index)
    return lead_table(m, recession_starts(m)).to_dict("records")


def alerts(conn) -> list[dict]:
    a = pd.read_sql("SELECT data_date, severity, title, message FROM alert_log ORDER BY id DESC LIMIT 15", conn)
    return a.to_dict("records")


def collect() -> dict:
    conn = db.connect()
    data = {"generated": datetime.now().strftime("%Y-%m-%d %H:%M"), "states": HMM_ORDER,
            "kpis": kpis(conn), "curve": curve(conn), "curve_hist": curve_history(conn), "monthly": spread_and_prob(conn),
            "recessions": recessions(conn), "regimes": regime_timeline(conn), "regime_stats": regime_stats(conn),
            "leads": leads(conn), "alerts": alerts(conn)}
    conn.close()
    return data


# ----------------------------------------------------------------------------- page
PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Yield Curve & Macro Regime Monitor</title>
<meta name="claude:search" content="An interactive macro research dashboard tracking the US Treasury yield curve, credit spreads, volatility and recession signals. Readers scan animated headline tiles, play the yield curve back month by month since 1976, zoom the 10y-3m spread and a recession-probability model with range buttons, and highlight hidden-Markov market regimes against the S&amp;P 500. Soft pastel light mode and a deep purple-and-pink dark mode with NBER recession shading.">

<script src="__PLOTLY__"></script>
<style>
/* Light: minimal pastels. Dark: deep purples with pink. Series hues validated with the dataviz palette checker
   (CVD, normal-vision separation, lightness band) against each mode's card surface. */
.viz-root {
  color-scheme: light;
  --page: #faf7fc; --glow-1: rgba(154,124,240,0.10); --glow-2: rgba(240,111,159,0.08);
  --surface-1: #ffffff; --text-primary: #2a2238; --text-secondary: #6f6585;
  --grid: #f0ebf6; --axis: #d9d0e6; --border: #ece5f4; --shade: rgba(154,124,240,0.11);
  --chip: #f4effb; --chip-active: #e6dcfb; --lift: 0 6px 22px rgba(120,90,190,0.12);
  --accent-a: #c9b8f7; --accent-b: #f6b5cf; --accent-c: #a8dbe8;
  --series-1: #9a7cf0; --series-2: #f06f9f; --series-3: #38a9c9; --series-4: #c9a227;
  --on-series: #1a1328; --critical: #d23d55;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #120d1f; --glow-1: rgba(154,124,240,0.20); --glow-2: rgba(217,70,140,0.14);
    --surface-1: #1b1430; --text-primary: #f1eafc; --text-secondary: #a99bc4;
    --grid: #2a2140; --axis: #4a3d66; --border: #2e2447; --shade: rgba(192,160,255,0.10);
    --chip: #251c3d; --chip-active: #3b2b63; --lift: 0 8px 28px rgba(217,70,140,0.16);
    --accent-a: #9a7cf0; --accent-b: #d9468c; --accent-c: #3aaabf;
    --series-1: #9a7cf0; --series-2: #d9468c; --series-3: #3aaabf; --series-4: #c29026;
    --critical: #ff6b8a;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #120d1f; --glow-1: rgba(154,124,240,0.20); --glow-2: rgba(217,70,140,0.14);
  --surface-1: #1b1430; --text-primary: #f1eafc; --text-secondary: #a99bc4;
  --grid: #2a2140; --axis: #4a3d66; --border: #2e2447; --shade: rgba(192,160,255,0.10);
  --chip: #251c3d; --chip-active: #3b2b63; --lift: 0 8px 28px rgba(217,70,140,0.16);
  --accent-a: #9a7cf0; --accent-b: #d9468c; --accent-c: #3aaabf;
  --series-1: #9a7cf0; --series-2: #d9468c; --series-3: #3aaabf; --series-4: #c29026;
  --critical: #ff6b8a;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
.viz-root {
  color: var(--text-primary); min-height: 100vh; padding: 28px clamp(12px, 3vw, 40px) 48px;
  background: radial-gradient(900px 520px at 8% -8%, var(--glow-1), transparent 70%),
              radial-gradient(800px 480px at 100% 0%, var(--glow-2), transparent 70%), var(--page);
  background-attachment: fixed;
}
header h1 { font-size: 24px; margin: 0 0 6px; letter-spacing: -0.01em; }
header h1 span { background: linear-gradient(90deg, var(--series-1), var(--series-2)); -webkit-background-clip: text; background-clip: text; color: transparent; }
header p, .note { color: var(--text-secondary); font-size: 13px; margin: 0; }
.accent-bar { height: 3px; width: 140px; border-radius: 3px; margin: 10px 0 0;
  background: linear-gradient(90deg, var(--accent-a), var(--accent-b), var(--accent-c), var(--accent-a)); background-size: 300% 100%; }
.pulse { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: var(--series-3); margin-right: 6px; vertical-align: 0; position: relative; }
.grid { display: grid; gap: 16px; margin-top: 16px; }
.tiles { grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); }
.two { grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); }
.three { grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 14px; padding: 14px 16px; min-width: 0;
  transition: transform .25s ease, box-shadow .25s ease; }
.card:hover { transform: translateY(-2px); box-shadow: var(--lift); }
.card h2 { font-size: 15px; margin: 0 0 2px; }
.card .sub { color: var(--text-secondary); font-size: 12px; margin: 0 0 8px; }
.card-head { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-start; gap: 8px; }
.tile { position: relative; overflow: hidden; }
.tile::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 3px; background: linear-gradient(90deg, var(--accent-a), var(--accent-b)); opacity: .8; }
.tile .label { color: var(--text-secondary); font-size: 12px; }
.tile .value { font-size: 26px; font-weight: 650; margin: 4px 0 2px; font-variant-numeric: tabular-nums; }
.tile .value.regime { font-size: 19px; }
.tile .meta { color: var(--text-secondary); font-size: 12px; }
.badge { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; color: var(--critical); margin-top: 4px; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
.chart { width: 100%; height: 300px; }
.chart.tall { height: 400px; }
.chart.short { height: 240px; }
.chart.curve { height: 250px; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chip, .btn { font: inherit; font-size: 12px; color: var(--text-primary); background: var(--chip); border: 1px solid var(--border);
  border-radius: 999px; padding: 4px 11px; cursor: pointer; transition: background .2s, transform .15s; }
.chip:hover, .btn:hover { background: var(--chip-active); }
.chip:active, .btn:active { transform: scale(.96); }
.chip[aria-pressed="true"] { background: var(--chip-active); border-color: var(--series-1); font-weight: 600; }
.chip:focus-visible, .btn:focus-visible, input[type=range]:focus-visible { outline: 2px solid var(--series-1); outline-offset: 2px; }
.tm-row { display: flex; align-items: center; gap: 10px; margin: 4px 0 2px; }
.tm-row input[type=range] { flex: 1; accent-color: var(--series-1); min-width: 80px; }
.tm-date { font-weight: 650; font-variant-numeric: tabular-nums; min-width: 64px; text-align: right; }
.tm-readout { font-size: 12px; color: var(--text-secondary); min-height: 22px; display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.flag { font-size: 11px; font-weight: 600; border-radius: 999px; padding: 2px 8px; border: 1px solid var(--border); background: var(--chip); color: var(--text-primary); }
.flag.inv { color: var(--critical); }
.regime-info { font-size: 12px; color: var(--text-secondary); min-height: 18px; margin: 6px 0 0; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--grid); }
th { color: var(--text-secondary); font-weight: 600; }
tbody tr, #tbl-regimes tr { transition: background .2s; }
tr.hl { background: var(--chip); }
.lead-pos { font-weight: 600; }
.findings li { margin-bottom: 6px; font-size: 14px; line-height: 1.45; }
.findings li::marker { color: var(--series-2); }
footer { color: var(--text-secondary); font-size: 12px; margin-top: 24px; }

/* movement (all of it switched off for prefers-reduced-motion) */
@media (prefers-reduced-motion: no-preference) {
  .accent-bar { animation: shimmer 8s linear infinite; }
  .pulse::after { content: ""; position: absolute; inset: 0; border-radius: 50%; background: var(--series-3); animation: ping 2.2s ease-out infinite; }
  .anim .card { opacity: 0; transform: translateY(14px); transition: opacity .7s ease, transform .7s cubic-bezier(.2,.7,.2,1), box-shadow .25s ease; }
  .anim .card.in { opacity: 1; transform: none; }
  .anim .card.in:hover { transform: translateY(-2px); }
}
@keyframes shimmer { to { background-position: 300% 0; } }
@keyframes ping { 0% { transform: scale(1); opacity: .7; } 100% { transform: scale(2.8); opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .card, .card:hover, .chip, .btn { transition: none; transform: none; } }
</style>
</head>
<body>
<div class="viz-root" id="root">
<header>
  <h1><span>Yield Curve &amp; Macro Regime Monitor</span></h1>
  <p><span class="pulse" aria-hidden="true"></span>Updated daily · data through <span id="asof"></span> · generated <span id="gen"></span> · every series point-in-time (macro data enters on its release date)</p>
  <div class="accent-bar"></div>
</header>

<section class="grid tiles" id="tiles"></section>

<section class="grid two">
  <div class="card" data-reveal="curve">
    <h2>Yield curve time machine</h2>
    <p class="sub">Monthly average Treasury curve, % (3m bill as bond-equivalent, 2y, 5y, 10y, 30y). Press play or drag; dotted line = latest</p>
    <div class="tm-row">
      <button class="btn" id="tm-play" type="button" aria-label="Play the yield curve history">&#9654; Play</button>
      <input type="range" id="tm-slider" aria-label="Month">
      <span class="tm-date" id="tm-date"></span>
    </div>
    <div class="chart curve" id="ch-curve"></div>
    <div class="tm-readout" id="tm-readout" aria-live="polite"></div>
  </div>
  <div class="card" data-reveal="findings">
    <h2>Key findings</h2>
    <ul class="findings">
      <li><b>The 10y-3m inversion preceded all 8 recessions since 1962</b>, by 6-17 months (median 12). False alarms: 1966-67 and 2022-24, the longest inversion on record.</li>
      <li><b>Regimes describe risk, not returns.</b> Out-of-sample HMM regimes don't predict different average returns, but equity volatility runs ~15% in Late cycle calm vs ~23% in Contraction.</li>
      <li><b>Credit stress is the useful risk-off signal.</b> Holding T-bills while the Baa spread z-score was above 1 cut the 1997-2026 max drawdown from -55% to -24%; exiting on curve inversion did not help.</li>
      <li><b>The Sahm rule confirms, it doesn't predict:</b> it fired 2-4 months after 7 of 8 recession starts.</li>
    </ul>
  </div>
</section>

<section class="grid">
  <div class="card" data-reveal="spread">
    <h2>10y-3m spread since 1962</h2><p class="sub">Monthly average, percentage points; shaded bands are NBER recessions (FRED USREC). Range buttons and drag-to-zoom also move the chart below</p>
    <div class="chart" id="ch-spread"></div>
  </div>
  <div class="card" data-reveal="prob">
    <h2>Recession probability, 12 months ahead</h2>
    <p class="sub">Probit on the 10y-3m spread (NY Fed style), %. Out-of-sample uses only data and NBER dates known at the time; dotted line = 30% alert</p>
    <div class="chart" id="ch-prob"></div>
  </div>
  <div class="card" data-reveal="regime">
    <div class="card-head">
      <div>
        <h2>Market regimes (HMM, out-of-sample) and the S&amp;P 500</h2>
        <p class="sub">Top: S&amp;P 500 total-return index, log scale (^SP500TR). Bottom: regime each week from yearly expanding refits, filtered probabilities only</p>
      </div>
      <div class="chips" id="regime-chips" role="group" aria-label="Highlight a regime"></div>
    </div>
    <div class="chart tall" id="ch-regime"></div>
    <p class="regime-info" id="regime-info">Pick a regime (or click a bar below) to highlight its weeks on the chart.</p>
  </div>
</section>

<section class="grid three">
  <div class="card" data-reveal="vol"><h2>Equity volatility by regime</h2><p class="sub">Annualized, next-week returns, %</p><div class="chart short" id="ch-vol"></div></div>
  <div class="card" data-reveal="mdd"><h2>Worst fall in the next 6 months</h2><p class="sub">Average forward 6-month max drawdown, %</p><div class="chart short" id="ch-mdd"></div></div>
  <div class="card" data-reveal="xs"><h2>Next-6-month excess return</h2><p class="sub">Mean over T-bills, % with 95% Newey-West interval</p><div class="chart short" id="ch-xs"></div></div>
</section>
<section class="grid">
  <div class="card">
    <h2>Regime statistics (table view)</h2><p class="sub">S&amp;P 500 total return vs 3m T-bill, 1997 onward</p>
    <table id="tbl-regimes"></table>
  </div>
  <div class="card">
    <h2>Recession signal lead times</h2>
    <p class="sub">Month each signal switched on, (months before the recession start; negative = after). n/a = series not yet available</p>
    <div style="overflow-x:auto"><table id="tbl-leads"></table></div>
  </div>
  <div class="card">
    <h2>Recent alerts</h2><p class="sub">From the daily n8n workflow (alerts fire when a signal switches on or off)</p>
    <table id="tbl-alerts"></table>
  </div>
</section>
<footer>Sources: FRED / ALFRED (St. Louis Fed), NBER recession dates via FRED, Yahoo Finance (^SP500TR). Research tool, not investment advice.</footer>
</div>

<script>
const D = __DATA__;
// ?theme=light or ?theme=dark overrides the OS setting (when opened as a file)
const forced = new URLSearchParams(location.search).get('theme');
if (forced === 'light' || forced === 'dark') document.documentElement.dataset.theme = forced;
const MOTION = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
const root = document.getElementById('root');
if (MOTION) root.classList.add('anim');
const css = n => getComputedStyle(root).getPropertyValue(n).trim();
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const hexA = (hex, a) => { const h = hex.replace('#', ''); const n = parseInt(h, 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`; };
const stateColor = () => Object.fromEntries(D.states.map((s, i) => [s, css('--series-' + (i + 1))]));
const easeOut = t => 1 - Math.pow(1 - t, 3);
const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const ym = s => MONTHS[+s.slice(5, 7) - 1] + ' ' + s.slice(0, 4);
let selected = null;          // highlighted regime
const revealed = new Set();   // cards whose entrance animation already ran

function baseLayout(extra = {}) {
  return Object.assign({
    paper_bgcolor: css('--surface-1'), plot_bgcolor: css('--surface-1'),
    font: { family: 'system-ui, -apple-system, Segoe UI, sans-serif', size: 12, color: css('--text-secondary') },
    margin: { l: 48, r: 16, t: 8, b: 36 },
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), zeroline: false },
    yaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), zeroline: false },
    hoverlabel: { bgcolor: css('--surface-1'), bordercolor: css('--series-1'), font: { color: css('--text-primary') } },
    legend: { orientation: 'h', x: 0, y: 1.12, font: { color: css('--text-secondary') } },
    showlegend: false,
  }, extra);
}
const recShapes = (yref = 'paper') => D.recessions.map(([a, b]) => ({ type: 'rect', xref: 'x', yref, x0: a, x1: b, y0: 0, y1: 1,
  fillcolor: css('--shade'), line: { width: 0 }, layer: 'below' }));
const cfg = { displayModeBar: false, responsive: true };

// ---------------------------------------------------------------- tiles (numbers count up on first view)
function tiles() {
  const colors = stateColor();
  document.getElementById('tiles').innerHTML = D.kpis.map((k, i) => `
    <div class="card tile" data-reveal="tile${i}" style="transition-delay:${MOTION ? i * 60 : 0}ms">
      <div class="label">${esc(k.label)}</div>
      <div class="value${k.regime ? ' regime' : ''}" data-final="${esc(k.value)}">${k.regime ? `<span class="swatch" style="background:${colors[k.value]}"></span>` : ''}<span class="num">${esc(k.value)}</span></div>
      <div class="meta">${k.change ? esc(k.change) + (k.regime || String(k.change).includes('vs') ? '' : ' 1w') + ' · ' : ''}${esc(k.as_of)}</div>
      <div class="meta">${esc(k.source)}</div>
      ${k.alert ? '<div class="badge">&#9888; Alert on</div>' : ''}
    </div>`).join('');
}
function countUp(el) {
  const span = el.querySelector('.num'), final = span.textContent;
  const m = final.match(/^([+-]?)(\d+(?:\.\d+)?)(.*)$/);
  if (!m || !MOTION) return;
  const target = parseFloat(m[2]), dec = (m[2].split('.')[1] || '').length, t0 = performance.now();
  const step = now => {
    const t = Math.min(1, (now - t0) / 900);
    span.textContent = m[1] + (target * easeOut(t)).toFixed(dec) + m[3];
    if (t < 1) requestAnimationFrame(step); else span.textContent = final;
  };
  requestAnimationFrame(step);
}

// ---------------------------------------------------------------- yield curve time machine
const H = D.curve_hist;
let tmIdx = H.date.length - 1, tmTimer = null;
const tmTop = y => Math.max(6, Math.ceil(Math.max(...y.filter(v => v != null)) + 1));
function curveChart() {
  const c = D.curve;
  Plotly.react('ch-curve', [
    { x: c.x, y: H.y[tmIdx], name: 'Selected month', mode: 'lines+markers', line: { width: 3, color: css('--series-1'), shape: 'spline', smoothing: 0.6 },
      marker: { size: 9, color: css('--series-1'), line: { width: 2, color: css('--surface-1') } }, hovertemplate: '%{x}: %{y:.2f}%<extra></extra>' },
    { x: c.x, y: c.now, name: 'Latest (' + c.now_date + ')', mode: 'lines+markers', line: { width: 2, dash: 'dot', color: css('--text-secondary') },
      marker: { size: 6, color: css('--text-secondary') }, hovertemplate: '%{x}: %{y:.2f}%<extra>Latest ' + c.now_date + '</extra>' },
  ], baseLayout({ showlegend: true, legend: { orientation: 'h', x: 0, y: 1.14, font: { color: css('--text-secondary') } }, margin: { l: 44, r: 12, t: 20, b: 30 },
    yaxis: { gridcolor: css('--grid'), ticksuffix: '%', range: [0, tmTop(H.y[tmIdx])], zeroline: false },
    xaxis: { type: 'category', linecolor: css('--axis') } }), cfg);
  tmReadout();
}
function tmReadout() {
  const y = H.y[tmIdx], sp = y[3] != null && y[0] != null ? y[3] - y[0] : null;
  document.getElementById('tm-date').textContent = ym(H.date[tmIdx]);
  document.getElementById('tm-slider').value = tmIdx;
  document.getElementById('tm-readout').innerHTML =
    `<span>3m ${y[0]?.toFixed(2)}% · 10y ${y[3]?.toFixed(2)}% · 10y-3m <b>${sp == null ? 'n/a' : (sp >= 0 ? '+' : '') + sp.toFixed(2) + 'pp'}</b></span>` +
    (sp != null && sp < 0 ? '<span class="flag inv">&#9660; Inverted</span>' : '') +
    (H.rec[tmIdx] ? '<span class="flag">&#9632; NBER recession</span>' : '');
}
function tmGo(i, ms) {
  tmIdx = i;
  const y = H.y[i];
  Plotly.animate('ch-curve', { data: [{ y }], traces: [0], layout: { 'yaxis.range': [0, tmTop(y)] } },
    { transition: { duration: MOTION ? ms : 0, easing: 'linear' }, frame: { duration: MOTION ? ms : 0, redraw: false }, mode: 'immediate' });
  tmReadout();
}
function tmStop() { clearInterval(tmTimer); tmTimer = null; document.getElementById('tm-play').innerHTML = '&#9654; Play'; }
function tmPlay() {
  if (tmTimer) return tmStop();
  if (tmIdx >= H.date.length - 1) tmIdx = 0;
  document.getElementById('tm-play').innerHTML = '&#10074;&#10074; Pause';
  tmTimer = setInterval(() => {
    const next = Math.min(H.date.length - 1, tmIdx + 2);
    tmGo(next, 85);
    if (next >= H.date.length - 1) tmStop();
  }, 90);
}
const slider = document.getElementById('tm-slider');
slider.min = 0; slider.max = H.date.length - 1; slider.value = tmIdx;
slider.addEventListener('input', () => { tmStop(); tmGo(+slider.value, 60); });
document.getElementById('tm-play').addEventListener('click', tmPlay);

// ---------------------------------------------------------------- spread + probability (linked zoom)
const m = D.monthly, xFull = [m.date[0], m.date[m.date.length - 1]];
function spreadCharts() {
  const s1 = css('--series-1'), s2 = css('--series-2');
  const lo = Math.min(...m.slope.filter(v => v != null)), hi = Math.max(...m.slope.filter(v => v != null));
  Plotly.react('ch-spread', [
    { x: m.date, y: m.slope, mode: 'lines', line: { width: 2, color: s1 }, fill: 'tozeroy', fillcolor: hexA(s1, 0.14),
      hovertemplate: '%{x|%b %Y}: %{y:+.2f}pp<extra></extra>' },
  ], baseLayout({ margin: { l: 48, r: 16, t: 34, b: 36 }, hovermode: 'x',
    shapes: [...recShapes(), { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { color: s2, width: 1, dash: 'dot' } }],
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), range: xFull, rangeselector: {
      buttons: [{ count: 5, label: '5y', step: 'year', stepmode: 'backward' }, { count: 10, label: '10y', step: 'year', stepmode: 'backward' },
                { count: 20, label: '20y', step: 'year', stepmode: 'backward' }, { step: 'all', label: 'All' }],
      x: 0, y: 1.04, yanchor: 'bottom', bgcolor: css('--chip'), activecolor: css('--chip-active'), bordercolor: css('--border'), borderwidth: 1,
      font: { color: css('--text-primary'), size: 11 } } },
    yaxis: { gridcolor: css('--grid'), ticksuffix: 'pp', range: [lo - 0.5, hi + 0.5], zeroline: false } }), cfg);

  Plotly.react('ch-prob', [
    { x: m.date, y: m.p_oos, name: 'Out-of-sample', mode: 'lines', line: { width: 2, color: s1 }, hovertemplate: '%{y:.0f}%<extra>Out-of-sample</extra>' },
    { x: m.date, y: m.p_in, name: 'In-sample fit', mode: 'lines', line: { width: 2, color: s2 }, hovertemplate: '%{y:.0f}%<extra>In-sample</extra>' },
  ], baseLayout({ showlegend: true, hovermode: 'x unified',
    shapes: [...recShapes(), { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 30, y1: 30, line: { color: css('--text-secondary'), width: 1, dash: 'dot' } }],
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), range: xFull },
    yaxis: { gridcolor: css('--grid'), ticksuffix: '%', range: [0, 100] } }), cfg);
}
let linking = false;
function linkZoom(a, b) {
  document.getElementById(a).on('plotly_relayout', ev => {
    if (linking) return;
    const r0 = ev['xaxis.range[0]'] ?? (ev['xaxis.range'] || [])[0], r1 = ev['xaxis.range[1]'] ?? (ev['xaxis.range'] || [])[1];
    const upd = r0 !== undefined ? { 'xaxis.range': [r0, r1] } : ev['xaxis.autorange'] ? { 'xaxis.range': xFull } : null;
    if (!upd) return;
    linking = true;
    Plotly.relayout(b, upd).finally(() => { linking = false; });
  });
}
// draw a line chart from left to right
function drawIn(id, ms = 1400) {
  const gd = document.getElementById(id), full = gd.data.map(t => ({ x: t.x, y: t.y })), n = full[0].x.length, t0 = performance.now();
  const frame = now => {
    const t = Math.min(1, (now - t0) / ms), k = Math.max(2, Math.round(easeOut(t) * n));
    Plotly.restyle(gd, { x: full.map(f => f.x.slice(0, k)), y: full.map(f => f.y.slice(0, k)) });
    if (t < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

// ---------------------------------------------------------------- regimes
const g = D.regimes;
const runs = (() => {   // consecutive weeks in the same regime -> [state, start, end]
  const out = [];
  g.state.forEach((s, i) => {
    if (!out.length || out[out.length - 1][0] !== s) out.push([s, g.date[i], g.date[i]]);
    else out[out.length - 1][2] = g.date[i];
  });
  for (let i = 0; i < out.length - 1; i++) out[i][2] = out[i + 1][1];
  return out;
})();
function regimeShapes() {
  const base = recShapes().filter(sh => sh.x1 >= g.date[0]).map(sh => Object.assign(sh, { yref: 'y domain' }));
  if (!selected) return base;
  const col = stateColor()[selected];
  return base.concat(runs.filter(r => r[0] === selected).map(([, a, b]) => ({ type: 'rect', xref: 'x', yref: 'y domain', x0: a, x1: b, y0: 0, y1: 1,
    fillcolor: hexA(col, 0.28), line: { width: 0 }, layer: 'below' })));
}
function regimeChart() {
  const colors = stateColor(), n = D.states.length;
  const scale = D.states.flatMap((s, i) => [[i / n, colors[s]], [(i + 1) / n, colors[s]]]);
  Plotly.react('ch-regime', [
    { x: g.px_date, y: g.px, mode: 'lines', showlegend: false, line: { width: 2, color: css('--text-primary') }, xaxis: 'x', yaxis: 'y',
      hovertemplate: '%{x|%d %b %Y}: %{y:,.0f}<extra>S&P 500 TR</extra>' },
    { x: g.date, y: ['Regime'], z: [g.code], type: 'heatmap', xaxis: 'x', yaxis: 'y2', showscale: false,
      zmin: -0.5, zmax: n - 0.5, colorscale: scale, customdata: [g.state], hovertemplate: '%{x|%d %b %Y}: %{customdata}<extra></extra>' },
  ], baseLayout({ hovermode: 'closest',   // the regime chips above the chart double as its legend margin: { l: 56, r: 16, t: 8, b: 36 }, shapes: regimeShapes(),
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), anchor: 'y2', range: [g.date[0], g.date[g.date.length - 1]] },
    yaxis: { domain: [0.24, 1], type: 'log', gridcolor: css('--grid'), tickvals: [500, 1000, 2000, 5000, 10000, 20000, 50000], tickformat: ',d' },
    yaxis2: { domain: [0, 0.16], showticklabels: false, showgrid: false, ticks: '' } }), cfg);
}
function chips() {
  const colors = stateColor();
  document.getElementById('regime-chips').innerHTML = ['All', ...D.states].map(s => {
    const on = (s === 'All' && !selected) || s === selected;
    return `<button type="button" class="chip" data-state="${esc(s)}" aria-pressed="${on}">${s === 'All' ? '' : `<span class="swatch" style="background:${colors[s]}"></span>`}${esc(s)}</button>`;
  }).join('');
}
function selectRegime(s) {
  selected = (s === 'All' || s === selected) ? null : s;
  chips();
  Plotly.relayout('ch-regime', { shapes: regimeShapes() });
  barOpacity();
  document.querySelectorAll('#tbl-regimes tr[data-state]').forEach(tr => tr.classList.toggle('hl', tr.dataset.state === selected));
  const st = D.regime_stats.find(x => x.state === selected);
  document.getElementById('regime-info').innerHTML = st
    ? `<b style="color:var(--text-primary)">${esc(st.state)}</b>: ${st.weeks} weeks (${st.share}% of the time) in ${st.episodes} spells · volatility ${st.vol}% · average 6m max drawdown ${st.mdd6}% · 6m excess return ${st.xs6}% ± ${st.xs6_ci}`
    : 'Pick a regime (or click a bar below) to highlight its weeks on the chart.';
}
document.getElementById('regime-chips').addEventListener('click', e => { const b = e.target.closest('.chip'); if (b) selectRegime(b.dataset.state); });

// ---------------------------------------------------------------- bars by regime (grow on first view, click to highlight)
const st = D.regime_stats, BAR_IDS = ['ch-vol', 'ch-mdd', 'ch-xs'];
const BAR_KEYS = { 'ch-vol': 'vol', 'ch-mdd': 'mdd6', 'ch-xs': 'xs6' };
function barOpacity() {
  BAR_IDS.forEach(id => Plotly.restyle(id, { 'marker.opacity': [st.map(s => !selected || s.state === selected ? 1 : 0.3)] }));
}
function barCharts() {
  const colors = stateColor(), sc = st.map(s => colors[s.state]);
  const bar = (id, key, extra = {}, yrange) => Plotly.react(id, [Object.assign({
    x: st.map(s => s.state), y: st.map(s => s[key]), type: 'bar', marker: { color: sc, opacity: st.map(s => !selected || s.state === selected ? 1 : 0.3) },
    text: st.map(s => s[key].toFixed(1) + '%'), textposition: 'outside', cliponaxis: false, textfont: { color: css('--text-primary') },
    hovertemplate: '%{x}: %{text}<br><i>click to highlight</i><extra></extra>' }, extra)],
    baseLayout({ bargap: 0.35, yaxis: { gridcolor: css('--grid'), ticksuffix: '%', range: yrange, zeroline: true, zerolinecolor: css('--axis') },
      xaxis: { linecolor: css('--axis'), tickfont: { size: 11 } } }), cfg);
  const v = st.map(s => s.vol), dd = st.map(s => s.mdd6), hi = st.map(s => s.xs6 + s.xs6_ci), lo = st.map(s => s.xs6 - s.xs6_ci);
  bar('ch-vol', 'vol', {}, [0, Math.max(...v) * 1.2]);
  // drawdowns are negative: labels sit inside the bar ends, in dark ink that reads on every series colour
  bar('ch-mdd', 'mdd6', { textposition: 'inside', insidetextanchor: 'end', textfont: { color: css('--on-series') } }, [Math.min(...dd) * 1.15, 0]);
  bar('ch-xs', 'xs6', { error_y: { type: 'data', array: st.map(s => s.xs6_ci), color: css('--text-secondary'), thickness: 1.5, width: 6 }, textposition: 'none',
    hovertemplate: '%{x}: %{y:.1f}% ± %{error_y.array:.1f}<br><i>click to highlight</i><extra></extra>' },
    [Math.min(0, ...lo) * 1.15, Math.max(...hi) * 1.15]);
}
function growBars(id) {
  const key = BAR_KEYS[id];
  Plotly.restyle(id, { y: [st.map(() => 0)] }).then(() =>
    Plotly.animate(id, { data: [{ y: st.map(s => s[key]) }], traces: [0] },
      { transition: { duration: 900, easing: 'cubic-out' }, frame: { duration: 900, redraw: false } }));
}

// ---------------------------------------------------------------- tables
function tables() {
  const colors = stateColor();
  document.getElementById('tbl-regimes').innerHTML = '<tr><th>Regime</th><th>Weeks</th><th>Share</th><th>Spells (4w+)</th><th>Vol, ann.</th><th>Avg 6m max drawdown</th><th>6m excess return (95% CI)</th><th>6m hit rate</th></tr>' +
    D.regime_stats.map(s => `<tr data-state="${esc(s.state)}" class="${s.state === selected ? 'hl' : ''}"><td><span class="swatch" style="background:${colors[s.state]}"></span>${esc(s.state)}</td><td>${s.weeks}</td><td>${s.share}%</td><td>${s.episodes}</td>
      <td>${s.vol}%</td><td>${s.mdd6}%</td><td>${s.xs6}% ± ${s.xs6_ci}</td><td>${s.hit6}%</td></tr>`).join('');
  const cols = Object.keys(D.leads[0] || {});
  document.getElementById('tbl-leads').innerHTML = '<tr>' + cols.map(c => `<th>${esc(c.replace('_', ' '))}</th>`).join('') + '</tr>' +
    D.leads.map(r => '<tr>' + cols.map(c => `<td class="${/\(\+[1-9]/.test(r[c]) ? 'lead-pos' : ''}">${esc(r[c])}</td>`).join('') + '</tr>').join('');
  document.getElementById('tbl-alerts').innerHTML = D.alerts.length
    ? '<tr><th>Data date</th><th>Alert</th><th>Detail</th></tr>' + D.alerts.map(a => `<tr><td>${esc(a.data_date)}</td><td>${a.severity === 'warning' ? '&#9888; ' : ''}${esc(a.title)}</td><td>${esc(a.message)}</td></tr>`).join('')
    : '<tr><td>No alerts have fired since monitoring started; all signals are currently off.</td></tr>';
}

// ---------------------------------------------------------------- render + entrance animations
const ON_REVEAL = {
  spread: () => drawIn('ch-spread'), prob: () => drawIn('ch-prob'),
  vol: () => growBars('ch-vol'), mdd: () => growBars('ch-mdd'), xs: () => growBars('ch-xs'),
};
function reveal(el) {
  const key = el.dataset.reveal;
  el.classList.add('in');
  if (revealed.has(key)) return;
  revealed.add(key);
  if (!MOTION) return;
  if (key.startsWith('tile')) countUp(el.querySelector('.value'));
  if (ON_REVEAL[key]) ON_REVEAL[key]();
}
let io = null;
function observe() {
  const cards = document.querySelectorAll('.card');
  if (!MOTION || !('IntersectionObserver' in window)) { cards.forEach(c => c.classList.add('in')); return; }
  io && io.disconnect();
  io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); e.target.dataset.reveal ? reveal(e.target) : e.target.classList.add('in'); } }),
    { threshold: 0.15 });
  cards.forEach(c => revealed.has(c.dataset.reveal) ? c.classList.add('in') : io.observe(c));
}
function renderAll() {
  tmStop(); tiles(); curveChart(); spreadCharts(); chips(); regimeChart(); barCharts(); tables(); observe();
}
document.getElementById('asof').textContent = D.kpis[1] ? D.kpis[1].as_of : '';
document.getElementById('gen').textContent = D.generated;
renderAll();
// safety net: never leave a card hidden if the observer doesn't fire (print, odd embeds)
setTimeout(() => document.querySelectorAll('.card:not(.in)').forEach(c => c.dataset.reveal ? reveal(c) : c.classList.add('in')), 4000);
linkZoom('ch-spread', 'ch-prob'); linkZoom('ch-prob', 'ch-spread');
BAR_IDS.forEach(id => document.getElementById(id).on('plotly_click', ev => selectRegime(ev.points[0].x)));
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', renderAll);
// the viewer (e.g. claude.ai) may set data-theme on <html>; chart colours are read at render, so redraw
new MutationObserver(renderAll).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
</script>
</body>
</html>
"""


def main():
    data = collect()
    html = PAGE.replace("__PLOTLY__", PLOTLY_CDN).replace("__DATA__", json.dumps(data, default=str))
    REPORTS_DIR.mkdir(exist_ok=True)
    out = REPORTS_DIR / "dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out} ({len(html) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
