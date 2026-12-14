# Yield Curve & Macro Regime Monitor

**Question:** Can the yield curve and macro indicators classify market regimes, and how have US equities behaved in each?

An end-to-end, point-in-time research pipeline on 60+ years of free data (FRED/ALFRED, NBER, Yahoo Finance):
regime detection (rule-based and Hidden Markov model), forward equity returns by regime with overlap-robust
inference, recession-signal lead times, and an n8n automation that refreshes the data daily, emails alerts when
signals change, and builds a weekly macro summary.

![Dashboard](docs/dashboard.png)

## Short answer

1. **The 10y-3m curve is the best long-lead recession signal, but not a market-timing signal.** It inverted before
   all 8 US recessions since 1962, a median 12 months ahead (range 6-17). But it also gave two false alarms, including
   2022-24, the longest inversion on record, and stocks *beat* their average while the curve was inverted.
2. **Macro regimes describe risk, not returns.** A 4-state HMM, run strictly out of sample, finds regimes with very
   different volatility and drawdowns, but no statistically significant difference in average forward returns
   (p = 0.51-0.91 at every horizon).
3. **Credit stress is the most useful risk-off filter.** Holding T-bills while the Baa-10y spread is more than
   1 standard deviation above its 3-year mean improved the 1997-2026 Sharpe ratio from 0.48 to 0.69 and cut the max
   drawdown from -55% to -24%, robust to a 1-week execution delay. Most of the gain came from 2008.
4. **The Sahm rule confirms recessions; it doesn't predict them.** It fired 2-4 months *after* the start in 7 of 8 cases.

## Findings

### Recession signals (8 NBER recessions, 1962-2026)

| Signal | Fired before the recession | Typical timing |
|---|---|---|
| 10y-3m inversion | 8 of 8 | median 12 months before (6-17) |
| 2s10s inversion (1976+) | 5 of 6 (missed 2020) | 11-23 months before |
| Probit probability > 30%, out of sample (1985+) | 3 of 4 (missed 1990) | 8-15 months before |
| Curve re-steepens after inversion | n/a | median 1 month **after** the start (7 before to 7 after) |
| Sahm rule ≥ 0.5 | 1 of 8 | 2-4 months after the start |

- **False positives:** 1966-67, and the 2022-24 inversion, which has not been followed by an NBER-dated recession as of
  Nov 2026. The out-of-sample recession probability peaked at **69%** in May 2023, higher than before any real
  recession since 1985 (27-41%).
- **Probit models** (P(recession in month t+12)): AUC 0.84 in sample (1962+), **0.78 out of sample** (1985+, using
  NBER dates only once they would have been announced). Adding the credit-spread z-score raises the 1987+ in-sample
  AUC from 0.79 to 0.86.

### Equity behaviour by regime (out-of-sample HMM, weekly, 1997-2026)

| Regime | Share of weeks | Equity vol, ann. | Avg worst fall over next 6m | Next-6m excess return (95% CI) |
|---|---|---|---|---|
| Recovery | 19% | 14.6% | -5.7% | 2.7% ± 3.2 |
| Late cycle calm | 31% | 14.7% | -4.9% | 5.7% ± 2.3 |
| Late cycle stress | 35% | 18.9% | -6.4% | 4.2% ± 3.9 |
| Contraction | 16% | 22.8% | -8.8% | 3.9% ± 9.0 |

The volatility and drawdown gradient is large and monotonic; the return differences are not significant
(Newey-West joint test and a circular-shift permutation test). Out of sample, 100% of NBER recession weeks fell in
Late cycle stress (32%) or Contraction (68%).

### Exploratory switching strategies (1997-2026, 10bp per switch)

| Strategy | CAGR | Vol | Sharpe | Max drawdown |
|---|---|---|---|---|
| Buy & hold S&P 500 (total return) | 9.7% | 17.7% | 0.48 | -55% |
| **T-bills when credit z > 1** (1-week delay) | **10.5%** | **13.3%** | **0.65** | **-25%** |
| T-bills when curve inverted | 8.8% | 16.7% | 0.45 | -55% |
| T-bills in HMM Contraction | 7.6% | 15.2% | 0.41 | -45% |

The rules were fixed before looking at returns, but with about 3 recessions in the sample these are illustrations,
not evidence of a tradable edge. The credit filter works at thresholds of 0.5-1.0 and fades at 1.5-2.0; in 2017-26
it reduced drawdowns but not the Sharpe ratio.

## Method

- **Point-in-time data.** Every feature on date *t* uses only what was published by the close of *t*. Revised macro
  series (unemployment, CPI, claims) enter on their actual release dates from ALFRED vintages, including the
  shutdown-delayed releases of late 2025. NBER recession dates are used only for evaluation, never as model inputs.
- **Regimes.** A rule-based baseline (curve inverted × credit stressed) and a 4-state Gaussian HMM on weekly 10y-3m
  slope, Baa-10y spread, log realized volatility and the 12-month change in unemployment. K=4 was chosen for
  interpretability (BIC keeps falling with K on ~2,000 observations); K=5 is reported as a robustness check.
- **No look-ahead in regimes.** Returns are evaluated only on out-of-sample regimes: the HMM is refit every year on
  an expanding window, regimes come from *filtered* (forward-only) probabilities, and refit states are matched to
  reference states by the Hungarian algorithm.
- **Inference with overlapping returns.** Forward 1/3/6/12-month windows overlap, so t-stats use Newey-West errors
  (lags = horizon), checked with a circular-shift permutation test that keeps regime persistence and return
  autocorrelation. Each regime table reports how many separate episodes stand behind it.
- **Recession models.** A NY Fed-style probit on the monthly-average 10y-3m spread (10y CMT minus the 3m T-bill
  converted to bond-equivalent yield, which extends the series back to 1962), with expanding-window refits that only
  use recessions NBER would already have dated (12-month announcement lag).

### Data problems found and fixed along the way
- **CPI index base break.** First-release CPI values switch from a 1967=100 to a 1982-84=100 base in January 1988,
  which produced -65% "inflation". Year-over-year CPI now comes from unrevised NSA CPI, with release dates from ALFRED.
  Range checks were added to the feature build so a break like this fails loudly.
- **October 2025 gap.** BLS collected no October 2025 data during the government shutdown; it is kept as missing,
  not interpolated.
- **Signal-window leakage.** An early lead-time table let signals from the previous cycle count as warnings for the
  next recession; signals now count only when they switch on, and never before the previous recession ended.

## Architecture

```mermaid
flowchart LR
    FRED[FRED / ALFRED API] --> ING[ingest_fred.py]
    YF[Yahoo Finance] --> ING2[ingest_equity.py]
    ING --> DB[(SQLite macro.db)]
    ING2 --> DB
    DB --> FEAT[features.py<br/>point-in-time]
    FEAT --> REG[regimes.py<br/>rules + HMM]
    FEAT --> REC[recession.py<br/>lead times + probit]
    REG --> RET[returns.py<br/>by-regime stats]
    REG & REC --> MON[monitor.py<br/>alerts + weekly facts]
    MON --> DASH[dashboard.html]
    N8N[n8n schedules] -->|daily / weekly| MON
    MON -->|alert / summary email| GMAIL[Gmail]
```

**n8n workflows** (local, Node.js): *daily alerts* (Tue-Sat 07:00 ET, email only when a signal switches on or off:
curve inversion/re-steepening, credit stress, high-yield spread jump, VIX ≥ 30, Sahm rule, recession probability),
*weekly summary* (Sat 09:00 ET: model refits, the week's facts, and a ready-to-paste prompt for Claude to draft the note;
an optional mode calls the Claude API directly), and an *error handler*. Setup: [docs/n8n_setup.md](docs/n8n_setup.md).

## Reproduce

```powershell
python -m venv $env:USERPROFILE\.venvs\macro-regime      # kept outside OneDrive
& $env:USERPROFILE\.venvs\macro-regime\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env          # add a free FRED API key (and alert email addresses for Phase 6)

python -m src.ingest_fred       # 1. FRED + ALFRED backfill
python -m src.ingest_equity     #    S&P 500 price / total return, SPY
python -m src.coverage          #    data coverage report
python -m src.features          # 2. point-in-time features + sanity checks
python -m src.regimes           # 3. regimes             -> reports/phase3_regimes.md
python -m src.returns           # 4. returns by regime   -> reports/phase4_returns.md
python -m src.recession         # 5. recession signals   -> reports/phase5_recession.md
python -m src.dashboard         # 7. dashboard           -> reports/dashboard.html
python -m src.monitor status    # 6. evaluate alert rules now
```

Detailed results: [phase 3](reports/phase3_regimes.md) · [phase 4](reports/phase4_returns.md) ·
[phase 5](reports/phase5_recession.md) · [data coverage](reports/data_coverage.md) · [feature dictionary](docs/features.md)

## Limitations
- **Few independent events.** 8 recessions since 1962 (4 in the out-of-sample period); every recession statistic
  rests on a handful of episodes.
- **The latest cycle is unresolved.** The 2022-24 inversion is scored as a false positive only because no recession
  has been dated as of Nov 2026; NBER dates arrive with long delays.
- **Credit history.** The Baa-10y spread starts in 1986; FRED's high-yield OAS covers only the last ~3 years, so it is
  used for alerts, not research.
- **HMM probabilities are overconfident** (often 0.99+); treat them as a ranking, not calibrated odds.
- **Not investment advice.** Strategy results are exploratory, before taxes, with simple cost assumptions.

## Repository layout
```
src/        ingestion, features, regimes, returns, recession models, monitor, dashboard
scripts/    n8n wrapper scripts and workflow generator
n8n/        exported n8n workflows
docs/       feature dictionary, n8n setup, dashboard screenshot
reports/    generated reports and dashboard (weekly outputs are git-ignored)
data/       SQLite database and logs (git-ignored)
```

<details>
<summary>Storage tables and data notes</summary>

| Table | Contents |
|---|---|
| `series_meta` | FRED metadata (title, frequency, units, last updated) |
| `observations` | Latest-vintage values, long format `(series_id, date, value)` |
| `first_release` | ALFRED first-release value + date it was published |
| `equity_prices` | OHLC, adjusted close, volume |
| `ingest_log` | Every ingest run, success or error |
| `features_daily` / `_weekly` / `_monthly` | Point-in-time features |
| `regimes_weekly` / `_monthly` | Rule-based and HMM regimes + state probabilities |
| `strategy_weekly` | Equity curves of the exploratory strategies |
| `recession_prob_monthly` | In-sample and out-of-sample recession probabilities |
| `alert_state` / `alert_log` | Alert rule status and history |

- `^GSPC` is a price index (no dividends); `^SP500TR` (1988+) includes dividends and is used for all return analysis.
- ALFRED first-release coverage starts at UNRATE 1960, CPI 1972, ICSA 2009; earlier periods use the median observed
  release lag (UNRATE ~34 days, CPI ~46 days, claims ~5 days after the reference period).
</details>
