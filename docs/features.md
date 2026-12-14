# Feature dictionary

Built by `python -m src.features` into SQLite tables `features_daily` (NYSE trading days, 1954+),
`features_weekly` (Friday) and `features_monthly` (month-end; the current month is partial).
Weekly/monthly rows take the last available daily value in the period.

**Point-in-time rule:** every value on date *t* was publicly known at the close of *t*.
Market data is known the same day (bond-market holidays forward-filled, max 5 days).
Macro data enters on its release date: ALFRED first-release vintages where available
(UNRATE 1960+, CPI 1972+, claims 2009+), otherwise observation date + assumed lag
(UNRATE 34d, CPI 46d, claims 5d). Missing source months (e.g. Oct 2025) are not filled:
the previous release stays current.

## Rates & curve (%, percentage points)
| Column | Definition | From |
|---|---|---|
| `y3m_bey` | 3m T-bill (DTB3) converted from discount basis to bond-equivalent yield | 1954 |
| `y2`, `y5`, `y10`, `y30` | Constant-maturity Treasury yields | 1976 / 1962 / 1962 / 1977 |
| `slope_10y3m` | `y10 - y3m_bey` (NY Fed recession-model definition) | 1962 |
| `slope_10y2y` | `y10 - y2` | 1976 |
| `curvature` | `2*y5 - y2 - y10` (positive = humped belly) | 1976 |
| `y10_chg_63d`, `y3m_chg_63d` | 3-month change in 10y / 3m yield | |
| `inv_10y3m`, `inv_10y2y` | 1 if slope < 0 | |
| `inv_*_run` | Consecutive trading days inverted | |
| `inv_*_share_63d` | Share of last 63 trading days inverted | |

## Credit
| Column | Definition | From |
|---|---|---|
| `baa10y` | Moody's Baa yield minus 10y Treasury | 1986 |
| `baa10y_chg_21d` | 1-month change | |
| `baa10y_z3y` | Z-score vs trailing ~3 years (756 days) | 1986-12 |
| `hy_oas` | ICE BofA HY OAS (short FRED history, alerts only) | 2023-12 |

## Volatility & equity state
| Column | Definition | From |
|---|---|---|
| `vix` | CBOE VIX close | 1990 |
| `vix_pct_1y` | Percentile of VIX within trailing year | 1990-06 |
| `rv_21d` | 21-day realized vol of S&P 500, annualized % | 1954 |
| `vrp` | `vix - rv_21d` (negative = realized above implied, stress) | 1990 |
| `gspc`, `sp500tr` | S&P 500 price / total-return index level | 1954 / 1988 |
| `gspc_ret_63d` | 3-month price return, % | |
| `gspc_dd_252d` | Drawdown from trailing 1-year high, % | |
| `gspc_above_200dma` | 1 if above 200-day moving average | |

## Macro (as of release date)
| Column | Definition |
|---|---|
| `unrate`, `unrate_period` | Unemployment rate and the month it refers to |
| `unrate_chg_3m`, `unrate_chg_12m` | Change in unemployment rate, pp |
| `cpi_yoy`, `cpi_3m_ann`, `cpi_period` | CPI inflation y/y (from NSA CPI, never revised) and 3-month annualized (latest-vintage SA CPI, near point-in-time), %; reference month. Release dates come from ALFRED first releases. First-release CPI *values* are not used: their index base changed in Jan 1988. |
| `sahm` | Real-time Sahm rule indicator (>= 0.5 historically signals recession) |
| `claims_4wk`, `claims_4wk_yoy` | Initial claims 4-week average and its y/y % change |

## Labels (NOT point-in-time, never use as model inputs)
| Column | Definition |
|---|---|
| `label_usrec` | NBER recession month indicator (announced with long delays) |
