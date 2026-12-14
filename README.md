# Yield Curve & Macro Regime Monitor

**Question:** Can the yield curve and macro indicators classify market regimes, and how have equities behaved in each?

## Setup

```powershell
python -m venv $env:USERPROFILE\.venvs\macro-regime      # kept outside OneDrive
& $env:USERPROFILE\.venvs\macro-regime\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env    # then add your FRED API key
```

## Phase 1: data backfill

```powershell
python -m src.ingest_fred      # FRED + ALFRED first-release values
python -m src.ingest_equity    # ^GSPC, ^SP500TR, SPY from Yahoo Finance
python -m src.coverage         # writes reports/data_coverage.md
```

Incremental refresh: `python -m src.ingest_fred --start 2026-12-01`

## Phase 2: point-in-time features

```powershell
python -m src.features         # builds features_daily / _weekly / _monthly + sanity checks
```

See [docs/features.md](docs/features.md) for the feature dictionary. Every feature on date *t* uses only
information published by the close of *t* (macro data enters on its actual release date).

## Phase 3: regime detection

```powershell
python -m src.regimes          # rule-based + HMM regimes, writes reports/phase3_regimes.md
```

- **Rule-based baseline:** curve inverted (10y-3m < 0) x credit stress (Baa-10y 3y z-score > 1).
- **Gaussian HMM (K=4)** on weekly 10y-3m slope, Baa-10y spread, log realized vol, 12m change in
  unemployment, 1987+. States: Recovery, Late cycle calm, Late cycle stress, Contraction.
- `hmm_*` columns are full-sample smoothed (descriptive). `hmm_oos_*` columns come from yearly
  expanding-window refits with filtered (forward-only) probabilities: the only version used for returns.

## Phase 4: equity behaviour by regime

```powershell
python -m src.returns          # writes reports/phase4_returns.md and table strategy_weekly
```

Forward 1/3/6/12-month excess returns (S&P 500 total return over T-bills) by point-in-time regime,
Newey-West t-stats, a circular-shift test, next-week risk by regime, and exploratory switching
strategies with a credit-filter robustness grid (threshold x 1-week execution delay, sub-periods).

## Phase 5: recession signals and lead times

```powershell
python -m src.recession        # writes reports/phase5_recession.md and table recession_prob_monthly
```

Lead times of curve inversion, re-steepening, 10y-2y, credit stress, Sahm rule and probit signals
before each NBER recession since 1962 (signal onsets only, never before the previous recession ended);
inversion episodes and false positives; NY Fed-style probit P(recession in t+12) in-sample and
out-of-sample (expanding refits, assuming NBER dates are known with a 12-month delay).

## Phase 6: n8n automation

n8n (local, Node.js) runs the Python pipeline on a schedule: daily refresh and transition-based email
alerts (curve inversion / re-steepening, credit stress, HY spread jump, VIX, Sahm rule, recession
probability), and a weekly email of computed facts with a ready-to-paste prompt for Claude to draft the
weekly note (optional fully automatic Claude API mode). Setup: [docs/n8n_setup.md](docs/n8n_setup.md).

```powershell
python -m src.monitor status   # evaluate alert rules now (no refresh, no state change)
```

## Storage (`data/macro.db`, SQLite)

| Table | Contents |
|---|---|
| `series_meta` | FRED metadata (title, frequency, units, last updated) |
| `observations` | Latest-vintage values, long format `(series_id, date, value)` |
| `first_release` | ALFRED first-release value + date it was published (point-in-time, avoids look-ahead) |
| `equity_prices` | OHLC, adjusted close, volume |
| `ingest_log` | Every ingest run, success or error |
| `features_daily` / `_weekly` / `_monthly` | Point-in-time features (Phase 2) |
| `regimes_weekly` / `_monthly` | Rule-based and HMM regimes + state probabilities (Phase 3) |
| `strategy_weekly` | Equity curves of the exploratory strategies (Phase 4) |
| `recession_prob_monthly` | In-sample and out-of-sample recession probabilities (Phase 5) |
| `alert_state` / `alert_log` | Alert rule status and history (Phase 6) |

## Data notes
- `USREC` (NBER recessions) is used only to validate results, never as a model input.
- FRED's HY OAS series (`BAMLH0A0HYM2`) has truncated history, so `BAA10Y` is the long-history credit proxy.
- `^GSPC` is a price index (no dividends); `^SP500TR` (1988+) includes dividends.
- Revised macro series (UNRATE, CPI, claims) are stored both as latest and as first-release values.
  ALFRED first-release coverage starts at UNRATE 1960, CPI 1972, ICSA 2009; earlier periods need an assumed release lag
  (median observed: UNRATE ~34 days, CPI ~46 days, claims ~5 days after the reference period).
- October 2025 is missing from CPI, UNRATE and SAHMREALTIME: BLS did not collect it during the federal government shutdown.
  This is a real gap, not an ingestion error.

## Project layout
```
src/        ingestion, features, regime models
data/       SQLite DB (git-ignored)
notebooks/  analysis
reports/    generated reports
n8n/        exported workflow JSON (Phase 6)
```
