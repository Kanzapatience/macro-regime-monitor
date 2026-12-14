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
            "kpis": kpis(conn), "curve": curve(conn), "monthly": spread_and_prob(conn),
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
<meta name="claude:search" content="A macro research dashboard tracking the US Treasury yield curve, credit spreads, volatility and recession signals. Readers scan headline tiles, then hover over charts of the 10y-3m spread since 1962, a recession-probability model, market regimes from a hidden Markov model against the S&amp;P 500, and risk by regime. Clean light or dark layout with NBER recession shading, like an economics research desk or quant monitor.">

<script src="__PLOTLY__"></script>
<style>
.viz-root {
  color-scheme: light;
  --page: #f9f9f9; --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --axis: #c2c2c2; --border: rgba(11,11,11,0.10); --shade: rgba(25,25,25,0.08);
  --series-1: #257de0; --series-2: #f47230; --series-3: #00b894; --series-4: #f2a600;
  --critical: #dc3c3d; --warning: #fbb315;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10); --shade: rgba(239,239,239,0.09);
    --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --series-4: #d28e05;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --page: #0b0b0b; --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #303030; --axis: #474747; --border: rgba(255,255,255,0.10); --shade: rgba(239,239,239,0.09);
  --series-1: #338ced; --series-2: #e76624; --series-3: #00a888; --series-4: #d28e05;
}
* { box-sizing: border-box; }
body { margin: 0; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
.viz-root { background: var(--page); color: var(--text-primary); min-height: 100vh; padding: 24px clamp(12px, 3vw, 40px) 48px; }
header h1 { font-size: 22px; margin: 0 0 4px; }
header p, .note { color: var(--text-secondary); font-size: 13px; margin: 0; }
.grid { display: grid; gap: 16px; margin-top: 16px; }
.tiles { grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); }
.two { grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); }
.three { grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; min-width: 0; }
.card h2 { font-size: 15px; margin: 0 0 2px; }
.card .sub { color: var(--text-secondary); font-size: 12px; margin: 0 0 8px; }
.tile .label { color: var(--text-secondary); font-size: 12px; }
.tile .value { font-size: 26px; font-weight: 600; margin: 4px 0 2px; }
.tile .value.regime { font-size: 19px; }
.tile .meta { color: var(--text-secondary); font-size: 12px; }
.badge { display: inline-flex; align-items: center; gap: 4px; font-size: 11px; font-weight: 600; color: var(--critical); margin-top: 4px; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 6px; vertical-align: -1px; }
.chart { width: 100%; height: 300px; }
.chart.tall { height: 380px; }
.chart.short { height: 240px; }
table { border-collapse: collapse; width: 100%; font-size: 12.5px; font-variant-numeric: tabular-nums; }
th, td { text-align: left; padding: 5px 8px; border-bottom: 1px solid var(--grid); }
th { color: var(--text-secondary); font-weight: 600; }
.lead-pos { font-weight: 600; }
details summary { cursor: pointer; color: var(--text-secondary); font-size: 12px; margin-top: 6px; }
.findings li { margin-bottom: 6px; font-size: 14px; line-height: 1.45; }
footer { color: var(--text-secondary); font-size: 12px; margin-top: 24px; }
</style>
</head>
<body>
<div class="viz-root" id="root">
<header>
  <h1>Yield Curve &amp; Macro Regime Monitor</h1>
  <p>Data through <span id="asof"></span> · generated <span id="gen"></span> · every series point-in-time (macro data enters on its release date)</p>
</header>

<section class="grid tiles" id="tiles"></section>

<section class="grid two">
  <div class="card">
    <h2>Treasury yield curve</h2><p class="sub">Now vs one year ago, % (FRED DTB3 → BEY, DGS2/5/10/30)</p>
    <div class="chart short" id="ch-curve"></div>
  </div>
  <div class="card">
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
  <div class="card">
    <h2>10y-3m spread since 1962</h2><p class="sub">Monthly average, percentage points; grey bands are NBER recessions (FRED USREC)</p>
    <div class="chart" id="ch-spread"></div>
  </div>
  <div class="card">
    <h2>Recession probability, 12 months ahead</h2>
    <p class="sub">Probit on the 10y-3m spread (NY Fed style), %. Out-of-sample uses only data and NBER dates known at the time; dotted line = 30% alert</p>
    <div class="chart" id="ch-prob"></div>
  </div>
  <div class="card">
    <h2>Market regimes (HMM, out-of-sample) and the S&amp;P 500</h2>
    <p class="sub">Top: S&amp;P 500 total-return index, log scale (^SP500TR). Bottom: regime each week from yearly expanding refits, filtered probabilities only</p>
    <div class="chart tall" id="ch-regime"></div>
  </div>
</section>

<section class="grid three">
  <div class="card"><h2>Equity volatility by regime</h2><p class="sub">Annualized, next-week returns, %</p><div class="chart short" id="ch-vol"></div></div>
  <div class="card"><h2>Worst fall in the next 6 months</h2><p class="sub">Average forward 6-month max drawdown, %</p><div class="chart short" id="ch-mdd"></div></div>
  <div class="card"><h2>Next-6-month excess return</h2><p class="sub">Mean over T-bills, % with 95% Newey-West interval</p><div class="chart short" id="ch-xs"></div></div>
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
// ?theme=light or ?theme=dark overrides the OS setting
const forced = new URLSearchParams(location.search).get('theme');
if (forced === 'light' || forced === 'dark') document.documentElement.dataset.theme = forced;
const css = n => getComputedStyle(document.getElementById('root')).getPropertyValue(n).trim();
const esc = s => String(s ?? '').replace(/[&<>]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const stateColor = () => Object.fromEntries(D.states.map((s, i) => [s, css('--series-' + (i + 1))]));

function baseLayout(extra = {}) {
  return Object.assign({
    paper_bgcolor: css('--surface-1'), plot_bgcolor: css('--surface-1'),
    font: { family: 'system-ui, -apple-system, Segoe UI, sans-serif', size: 12, color: css('--text-secondary') },
    margin: { l: 48, r: 16, t: 8, b: 36 },
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), zeroline: false },
    yaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), zeroline: false },
    hoverlabel: { bgcolor: css('--surface-1'), bordercolor: css('--axis'), font: { color: css('--text-primary') } },
    legend: { orientation: 'h', x: 0, y: 1.12, font: { color: css('--text-secondary') } },
    showlegend: false,
  }, extra);
}
const recShapes = (yref = 'paper') => D.recessions.map(([a, b]) => ({ type: 'rect', xref: 'x', yref, x0: a, x1: b, y0: 0, y1: 1,
  fillcolor: css('--shade'), line: { width: 0 }, layer: 'below' }));
const cfg = { displayModeBar: false, responsive: true };

function tiles() {
  const colors = stateColor();
  document.getElementById('tiles').innerHTML = D.kpis.map(k => `
    <div class="card tile">
      <div class="label">${esc(k.label)}</div>
      <div class="value${k.regime ? ' regime' : ''}">${k.regime ? `<span class="swatch" style="background:${colors[k.value]}"></span>` : ''}${esc(k.value)}</div>
      <div class="meta">${k.change ? esc(k.change) + (k.regime || String(k.change).includes('vs') ? '' : ' 1w') + ' · ' : ''}${esc(k.as_of)}</div>
      <div class="meta">${esc(k.source)}</div>
      ${k.alert ? '<div class="badge">&#9888; Alert on</div>' : ''}
    </div>`).join('');
}

function charts() {
  const c = D.curve;
  Plotly.react('ch-curve', [
    { x: c.x, y: c.now, name: 'Now (' + c.now_date + ')', mode: 'lines+markers', line: { width: 2, color: css('--series-1') }, marker: { size: 8 },
      hovertemplate: '%{x}: %{y:.2f}%<extra>Now</extra>' },
    { x: c.x, y: c.ago, name: '1 year ago (' + c.ago_date + ')', mode: 'lines+markers', line: { width: 2, color: css('--series-2') }, marker: { size: 8 },
      hovertemplate: '%{x}: %{y:.2f}%<extra>1 year ago</extra>' },
  ], baseLayout({ showlegend: true, yaxis: { gridcolor: css('--grid'), ticksuffix: '%' }, xaxis: { type: 'category', linecolor: css('--axis') } }), cfg);

  const m = D.monthly;
  Plotly.react('ch-spread', [
    { x: m.date, y: m.slope, mode: 'lines', line: { width: 2, color: css('--series-1') }, hovertemplate: '%{x|%b %Y}: %{y:+.2f}pp<extra></extra>' },
  ], baseLayout({ shapes: [...recShapes(), { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { color: css('--axis'), width: 1 } }],
    hovermode: 'x', yaxis: { gridcolor: css('--grid'), ticksuffix: 'pp' } }), cfg);

  Plotly.react('ch-prob', [
    { x: m.date, y: m.p_oos, name: 'Out-of-sample', mode: 'lines', line: { width: 2, color: css('--series-1') }, hovertemplate: '%{x|%b %Y}: %{y:.0f}%<extra>Out-of-sample</extra>' },
    { x: m.date, y: m.p_in, name: 'In-sample fit', mode: 'lines', line: { width: 2, color: css('--series-2') }, hovertemplate: '%{x|%b %Y}: %{y:.0f}%<extra>In-sample</extra>' },
  ], baseLayout({ showlegend: true, hovermode: 'x unified',
    shapes: [...recShapes(), { type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 30, y1: 30, line: { color: css('--text-secondary'), width: 1, dash: 'dot' } }],
    yaxis: { gridcolor: css('--grid'), ticksuffix: '%', range: [0, 100] } }), cfg);

  const g = D.regimes, colors = stateColor(), n = D.states.length;
  const scale = D.states.flatMap((s, i) => [[i / n, colors[s]], [(i + 1) / n, colors[s]]]);
  Plotly.react('ch-regime', [
    { x: g.px_date, y: g.px, mode: 'lines', showlegend: false, line: { width: 2, color: css('--text-secondary') }, xaxis: 'x', yaxis: 'y',
      hovertemplate: '%{x|%d %b %Y}: %{y:,.0f}<extra>S&P 500 TR</extra>' },
    { x: g.date, y: ['Regime'], z: [g.code], type: 'heatmap', xaxis: 'x', yaxis: 'y2', showscale: false,
      zmin: -0.5, zmax: n - 0.5, colorscale: scale, customdata: [g.state], hovertemplate: '%{x|%d %b %Y}: %{customdata}<extra></extra>' },
    ...D.states.map(s => ({ x: [null], y: [null], mode: 'markers', name: s, marker: { size: 10, symbol: 'square', color: colors[s] }, showlegend: true, hoverinfo: 'skip' })),
  ], baseLayout({ showlegend: true, hovermode: 'closest', margin: { l: 56, r: 16, t: 8, b: 36 },
    shapes: recShapes().filter(sh => sh.x1 >= g.date[0]).map(sh => Object.assign(sh, { yref: 'y domain' })),
    xaxis: { gridcolor: css('--grid'), linecolor: css('--axis'), anchor: 'y2', range: [g.date[0], g.date[g.date.length - 1]] },
    yaxis: { domain: [0.24, 1], type: 'log', gridcolor: css('--grid'), tickvals: [500, 1000, 2000, 5000, 10000, 20000, 50000], tickformat: ',d' },
    yaxis2: { domain: [0, 0.16], showticklabels: false, showgrid: false, ticks: '' } }), cfg);

  const st = D.regime_stats, sc = st.map(s => colors[s.state]);
  const bar = (id, key, fmt, extra = {}, yextra = {}) => Plotly.react(id, [Object.assign({
    x: st.map(s => s.state), y: st.map(s => s[key]), type: 'bar', marker: { color: sc },
    text: st.map(s => fmt(s[key])), textposition: 'outside', cliponaxis: false, textfont: { color: css('--text-primary') },
    hovertemplate: '%{x}: %{text}<extra></extra>' }, extra)],
    baseLayout({ bargap: 0.35, yaxis: Object.assign({ gridcolor: css('--grid'), ticksuffix: '%' }, yextra), xaxis: { linecolor: css('--axis'), tickfont: { size: 11 } } }), cfg);
  const lo = Math.min(...st.map(s => s.mdd6));
  bar('ch-vol', 'vol', v => v.toFixed(1) + '%');
  // drawdowns are negative: put labels inside the bar ends so they never collide with the category labels
  bar('ch-mdd', 'mdd6', v => v.toFixed(1) + '%', { textposition: 'inside', insidetextanchor: 'end',
    textfont: { color: st.map((s, i) => i === 3 ? '#0b0b0b' : '#ffffff') } }, { range: [lo * 1.15, 0] });
  bar('ch-xs', 'xs6', v => v.toFixed(1) + '%', { error_y: { type: 'data', array: st.map(s => s.xs6_ci), color: css('--text-secondary'), thickness: 1.5, width: 6 }, textposition: 'none',
    hovertemplate: '%{x}: %{y:.1f}% ± %{error_y.array:.1f}<extra></extra>' });
}

function tables() {
  const colors = stateColor();
  document.getElementById('tbl-regimes').innerHTML = '<tr><th>Regime</th><th>Weeks</th><th>Share</th><th>Spells (4w+)</th><th>Vol, ann.</th><th>Avg 6m max drawdown</th><th>6m excess return (95% CI)</th><th>6m hit rate</th></tr>' +
    D.regime_stats.map(s => `<tr><td><span class="swatch" style="background:${colors[s.state]}"></span>${esc(s.state)}</td><td>${s.weeks}</td><td>${s.share}%</td><td>${s.episodes}</td>
      <td>${s.vol}%</td><td>${s.mdd6}%</td><td>${s.xs6}% ± ${s.xs6_ci}</td><td>${s.hit6}%</td></tr>`).join('');
  const cols = Object.keys(D.leads[0] || {});
  document.getElementById('tbl-leads').innerHTML = '<tr>' + cols.map(c => `<th>${esc(c.replace('_', ' '))}</th>`).join('') + '</tr>' +
    D.leads.map(r => '<tr>' + cols.map(c => `<td class="${/\(\+[1-9]/.test(r[c]) ? 'lead-pos' : ''}">${esc(r[c])}</td>`).join('') + '</tr>').join('');
  document.getElementById('tbl-alerts').innerHTML = D.alerts.length
    ? '<tr><th>Data date</th><th>Alert</th><th>Detail</th></tr>' + D.alerts.map(a => `<tr><td>${esc(a.data_date)}</td><td>${a.severity === 'warning' ? '&#9888; ' : ''}${esc(a.title)}</td><td>${esc(a.message)}</td></tr>`).join('')
    : '<tr><td>No alerts have fired since monitoring started; all signals are currently off.</td></tr>';
}

function renderAll() { tiles(); charts(); tables(); }
document.getElementById('asof').textContent = D.kpis[1] ? D.kpis[1].as_of : '';
document.getElementById('gen').textContent = D.generated;
renderAll();
window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', renderAll);
// the viewer (e.g. claude.ai) may set data-theme on <html>; chart colours are read at render, so redraw
const themeObserver = new MutationObserver(renderAll);
themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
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
