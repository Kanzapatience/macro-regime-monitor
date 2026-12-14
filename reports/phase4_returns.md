# Phase 4: Equity behaviour by regime

Excess returns of the S&P 500 total-return index over 3m T-bills, measured from the Friday close at which the regime is known. Forward windows overlap, so t-stats use Newey-West (HAC) errors with lags = horizon; the circular-shift test uses 2000 random offsets of the regime series.

## HMM regimes, out-of-sample (point-in-time) (1997+)

### Forward excess returns (%)

| horizon   | regime            |   n_weeks |   episodes_4wk+ |   mean_xs_% |   median_xs_% |   hit_rate |   std_% |   t_HAC |
|:----------|:------------------|----------:|----------------:|------------:|--------------:|-----------:|--------:|--------:|
| 1m        | ALL               |      1559 |             nan |        0.65 |          1.2  |       0.62 |    4.62 |  nan    |
| 1m        | Recovery          |       297 |               8 |        0.29 |          0.87 |       0.6  |    3.77 |    0.81 |
| 1m        | Late cycle calm   |       473 |               9 |        0.59 |          1.05 |       0.62 |    3.85 |    2.01 |
| 1m        | Late cycle stress |       540 |              16 |        0.78 |          1.39 |       0.64 |    5.11 |    2.19 |
| 1m        | Contraction       |       249 |               7 |        0.89 |          1.8  |       0.61 |    5.65 |    1.43 |
| 3m        | ALL               |      1550 |             nan |        2.11 |          3.1  |       0.68 |    7.77 |  nan    |
| 3m        | Recovery          |       297 |               8 |        0.83 |          1.66 |       0.61 |    5.89 |    0.91 |
| 3m        | Late cycle calm   |       464 |               9 |        2.34 |          2.73 |       0.69 |    6.51 |    2.97 |
| 3m        | Late cycle stress |       540 |              16 |        2.58 |          3.54 |       0.71 |    7.85 |    2.74 |
| 3m        | Contraction       |       249 |               7 |        2.17 |          5.12 |       0.68 |   10.94 |    1.01 |
| 6m        | ALL               |      1537 |             nan |        4.3  |          5.42 |       0.71 |   11.18 |  nan    |
| 6m        | Recovery          |       297 |               8 |        2.7  |          4.31 |       0.66 |    8    |    1.66 |
| 6m        | Late cycle calm   |       451 |               9 |        5.72 |          5.42 |       0.78 |    7.71 |    4.87 |
| 6m        | Late cycle stress |       540 |              16 |        4.17 |          6.14 |       0.72 |   11.63 |    2.08 |
| 6m        | Contraction       |       249 |               7 |        3.89 |          9.02 |       0.63 |   16.99 |    0.84 |
| 12m       | ALL               |      1511 |             nan |        8.68 |         11.42 |       0.78 |   16.85 |  nan    |
| 12m       | Recovery          |       297 |               8 |        8.33 |          8.14 |       0.85 |    9.36 |    3.71 |
| 12m       | Late cycle calm   |       425 |               9 |       10.64 |         11.3  |       0.86 |   12.63 |    3.78 |
| 12m       | Late cycle stress |       540 |              16 |        9.05 |         13.98 |       0.78 |   17.17 |    2.4  |
| 12m       | Contraction       |       249 |               7 |        4.94 |          9.66 |       0.58 |   26.26 |    0.6  |

### Do regime means differ?

| horizon   |   n_weeks |   HAC p(all means equal) |   circular-shift p |
|:----------|----------:|-------------------------:|-------------------:|
| 1m        |      1559 |                   0.7455 |             0.8541 |
| 3m        |      1550 |                   0.5335 |             0.8691 |
| 6m        |      1537 |                   0.5053 |             0.8846 |
| 12m       |      1511 |                   0.8645 |             0.9115 |

### Next-week risk profile while in regime (annualized)

| regime            |   weeks |   ann_xs_return_% |   ann_vol_% |   sharpe |   worst_week_% |   avg_fwd_6m_max_drawdown_% |
|:------------------|--------:|------------------:|------------:|---------:|---------------:|----------------------------:|
| ALL               |    1562 |              8.57 |       17.7  |     0.48 |         -18.14 |                       -6.21 |
| Recovery          |     297 |              2.76 |       14.57 |     0.19 |          -7.15 |                       -5.74 |
| Late cycle calm   |     476 |              7.6  |       14.75 |     0.52 |          -9.05 |                       -4.89 |
| Late cycle stress |     540 |              9.97 |       18.91 |     0.53 |         -14.95 |                       -6.38 |
| Contraction       |     249 |             14.3  |       22.85 |     0.63 |         -18.14 |                       -8.78 |

## Rule-based regimes (point-in-time) (1988+)

### Forward excess returns (%)

| horizon   | regime                |   n_weeks |   episodes_4wk+ |   mean_xs_% |   median_xs_% |   hit_rate |   std_% |   t_HAC |
|:----------|:----------------------|----------:|----------------:|------------:|--------------:|-----------:|--------:|--------:|
| 1m        | ALL                   |      2028 |             nan |        0.69 |          1.14 |       0.62 |    4.31 |  nan    |
| 1m        | Expansion             |      1439 |              27 |        0.75 |          1.05 |       0.62 |    3.64 |    4.85 |
| 1m        | Late cycle (inverted) |       214 |               7 |        1.11 |          1.63 |       0.71 |    3.8  |    3.19 |
| 1m        | Inverted + stress     |        28 |               1 |       -2.99 |         -3.09 |       0.25 |    3.76 |   -3.41 |
| 1m        | Stress (steep curve)  |       347 |              16 |        0.46 |          1.35 |       0.57 |    6.5  |    0.79 |
| 3m        | ALL                   |      2019 |             nan |        2.23 |          2.92 |       0.69 |    7.24 |  nan    |
| 3m        | Expansion             |      1430 |              27 |        2.38 |          2.81 |       0.71 |    6.29 |    5.13 |
| 3m        | Late cycle (inverted) |       214 |               7 |        3.45 |          3.73 |       0.76 |    5.21 |    4.62 |
| 3m        | Inverted + stress     |        28 |               1 |       -7.81 |         -8.83 |       0.07 |    6.02 |   -5.75 |
| 3m        | Stress (steep curve)  |       347 |              16 |        1.68 |          2.9  |       0.63 |   10.64 |    1.02 |
| 6m        | ALL                   |      2006 |             nan |        4.58 |          5.35 |       0.73 |   10.44 |  nan    |
| 6m        | Expansion             |      1417 |              27 |        5.31 |          5.61 |       0.77 |    8.63 |    6.25 |
| 6m        | Late cycle (inverted) |       214 |               7 |        5.67 |          6.58 |       0.8  |    7.83 |    4    |
| 6m        | Inverted + stress     |        28 |               1 |      -10.9  |        -11.09 |       0.07 |   11.16 |   -3.4  |
| 6m        | Stress (steep curve)  |       347 |              16 |        2.14 |          3.91 |       0.6  |   15.86 |    0.65 |
| 12m       | ALL                   |      1980 |             nan |        9.54 |         11.27 |       0.81 |   15.81 |  nan    |
| 12m       | Expansion             |      1391 |              27 |       11.06 |         11.78 |       0.86 |   12.42 |    6.75 |
| 12m       | Late cycle (inverted) |       214 |               7 |        9.7  |         11.34 |       0.81 |   12.52 |    2.59 |
| 12m       | Inverted + stress     |        28 |               1 |      -19.05 |        -22.18 |       0.07 |   15.5  |   -4.36 |
| 12m       | Stress (steep curve)  |       347 |              16 |        5.68 |         10.05 |       0.67 |   24.58 |    0.89 |

### Do regime means differ?

| horizon   |   n_weeks |   HAC p(all means equal) |   circular-shift p |
|:----------|----------:|-------------------------:|-------------------:|
| 1m        |      2028 |                   0.0001 |             0.0495 |
| 3m        |      2019 |                   0      |             0.1224 |
| 6m        |      2006 |                   0      |             0.1709 |
| 12m       |      1980 |                   0      |             0.2029 |

### Next-week risk profile while in regime (annualized)

| regime                |   weeks |   ann_xs_return_% |   ann_vol_% |   sharpe |   worst_week_% |   avg_fwd_6m_max_drawdown_% |
|:----------------------|--------:|------------------:|------------:|---------:|---------------:|----------------------------:|
| ALL                   |    2031 |              9.05 |       16.55 |     0.55 |         -18.14 |                       -5.3  |
| Expansion             |    1442 |             10.46 |       14.04 |     0.75 |          -8.57 |                       -4.37 |
| Late cycle (inverted) |     214 |             13.49 |       14.62 |     0.92 |         -11.44 |                       -3.75 |
| Inverted + stress     |      28 |            -37.28 |       20.23 |    -1.84 |         -10.53 |                      -15.91 |
| Stress (steep curve)  |     347 |              4.18 |       24.89 |     0.17 |         -18.14 |                       -9.19 |

## HMM regimes, full-sample smoothed (IN-SAMPLE, look-ahead, comparison only) (1988+)

### Forward excess returns (%)

| horizon   | regime            |   n_weeks |   episodes_4wk+ |   mean_xs_% |   median_xs_% |   hit_rate |   std_% |   t_HAC |
|:----------|:------------------|----------:|----------------:|------------:|--------------:|-----------:|--------:|--------:|
| 1m        | ALL               |      2028 |             nan |        0.69 |          1.14 |       0.62 |    4.31 |  nan    |
| 1m        | Recovery          |       634 |               5 |        0.78 |          0.97 |       0.62 |    3.72 |    3.31 |
| 1m        | Late cycle calm   |       648 |               6 |        0.8  |          1.19 |       0.64 |    3.55 |    3.4  |
| 1m        | Late cycle stress |       414 |              10 |        0.42 |          1.23 |       0.61 |    4.77 |    1.07 |
| 1m        | Contraction       |       332 |               4 |        0.61 |          1.11 |       0.59 |    5.83 |    1.11 |
| 3m        | ALL               |      2019 |             nan |        2.23 |          2.92 |       0.69 |    7.24 |  nan    |
| 3m        | Recovery          |       634 |               5 |        2.53 |          2.59 |       0.71 |    5.74 |    4.03 |
| 3m        | Late cycle calm   |       639 |               6 |        3.04 |          3.58 |       0.74 |    6.01 |    4.59 |
| 3m        | Late cycle stress |       414 |              10 |        1.43 |          2.56 |       0.64 |    7.93 |    1.33 |
| 3m        | Contraction       |       332 |               4 |        1.1  |          2.35 |       0.62 |   10.25 |    0.63 |
| 6m        | ALL               |      2006 |             nan |        4.58 |          5.35 |       0.73 |   10.44 |  nan    |
| 6m        | Recovery          |       634 |               5 |        5.05 |          5.33 |       0.76 |    8.07 |    4.06 |
| 6m        | Late cycle calm   |       626 |               6 |        6.59 |          6.66 |       0.8  |    8.1  |    5.67 |
| 6m        | Late cycle stress |       414 |              10 |        2.52 |          3.68 |       0.62 |   10.46 |    1.26 |
| 6m        | Contraction       |       332 |               4 |        2.45 |          4.6  |       0.67 |   16.07 |    0.65 |
| 12m       | ALL               |      1980 |             nan |        9.54 |         11.27 |       0.81 |   15.81 |  nan    |
| 12m       | Recovery          |       634 |               5 |       10.55 |         10.66 |       0.85 |   11.46 |    4.45 |
| 12m       | Late cycle calm   |       600 |               6 |       12.65 |         12.87 |       0.87 |   12.69 |    4.72 |
| 12m       | Late cycle stress |       414 |              10 |        3.92 |          8.07 |       0.69 |   19.37 |    0.8  |
| 12m       | Contraction       |       332 |               4 |        9.02 |         10.22 |       0.78 |   20.6  |    1.73 |

### Do regime means differ?

| horizon   |   n_weeks |   HAC p(all means equal) |   circular-shift p |
|:----------|----------:|-------------------------:|-------------------:|
| 1m        |      2028 |                   0.8432 |             0.91   |
| 3m        |      2019 |                   0.5264 |             0.7386 |
| 6m        |      2006 |                   0.2863 |             0.6157 |
| 12m       |      1980 |                   0.4125 |             0.6847 |

### Next-week risk profile while in regime (annualized)

| regime            |   weeks |   ann_xs_return_% |   ann_vol_% |   sharpe |   worst_week_% |   avg_fwd_6m_max_drawdown_% |
|:------------------|--------:|------------------:|------------:|---------:|---------------:|----------------------------:|
| ALL               |    2031 |              9.05 |       16.55 |     0.55 |         -18.14 |                       -5.3  |
| Recovery          |     634 |              9.86 |       14.58 |     0.68 |          -7.15 |                       -3.91 |
| Late cycle calm   |     651 |             10.67 |       13.76 |     0.78 |          -9.05 |                       -3.63 |
| Late cycle stress |     414 |              6.25 |       18.3  |     0.34 |         -14.95 |                       -7.28 |
| Contraction       |     332 |              7.81 |       21.98 |     0.36 |         -18.14 |                       -8.63 |

## Exploratory strategies (1997-01-03 to 2026-12-04, 10bp per switch, cash = 3m T-bill)

|                                       |   CAGR_% |   ann_vol_% |   sharpe |   max_drawdown_% |   time_in_equities_% |   switches |
|:--------------------------------------|---------:|------------:|---------:|-----------------:|---------------------:|-----------:|
| Buy & hold                            |     9.7  |       17.7  |     0.48 |           -54.71 |               100    |          0 |
| HMM: out in Contraction               |     7.63 |       15.18 |     0.41 |           -45.35 |                84.06 |         14 |
| HMM: out in Late stress + Contraction |     4.57 |       10.34 |     0.26 |           -27.62 |                49.49 |         34 |
| Rule: out when credit stressed        |    11.09 |       13.18 |     0.69 |           -24.21 |                78.75 |         44 |
| Rule: out when curve inverted         |     8.8  |       16.65 |     0.45 |           -54.71 |                85.72 |         36 |

Switching rules were defined from regime names before looking at returns; with ~3 recessions in the sample, treat these as illustrations, not evidence of a tradable edge.

### Credit-stress filter: threshold and execution-delay sensitivity

Out of equities when the Baa-10y spread z-score (3y) exceeds the threshold; delay 1 = trade a week after the signal.

|   z_threshold |   delay_weeks |   CAGR_% |   ann_vol_% |   sharpe |   max_drawdown_% |   time_in_equities_% |   switches |
|--------------:|--------------:|---------:|------------:|---------:|-----------------:|---------------------:|-----------:|
|           0.5 |             0 |    10.66 |       12.23 |     0.7  |           -23.87 |                70.68 |         32 |
|           0.5 |             1 |    11.01 |       12.27 |     0.73 |           -23.87 |                70.61 |         33 |
|           1   |             0 |    11.09 |       13.18 |     0.69 |           -24.21 |                78.75 |         44 |
|           1   |             1 |    10.47 |       13.25 |     0.65 |           -25.32 |                78.68 |         45 |
|           1.5 |             0 |    10.09 |       14.08 |     0.59 |           -44.16 |                85.4  |         34 |
|           1.5 |             1 |     9.06 |       14.15 |     0.52 |           -51.9  |                85.34 |         35 |
|           2   |             0 |     8.38 |       14.99 |     0.46 |           -56.5  |                90.27 |         30 |
|           2   |             1 |     8.52 |       15.19 |     0.46 |           -58.17 |                90.2  |         31 |

### Credit-stress filter (z > 1, 1-week delay) by sub-period

| period    |   filter_sharpe |   bh_sharpe |   filter_mdd_% |   bh_mdd_% |
|:----------|----------------:|------------:|---------------:|-----------:|
| 1997-2006 |            0.42 |        0.34 |         -25.32 |     -45.83 |
| 2007-2016 |            0.83 |        0.43 |         -17.04 |     -54.71 |
| 2017-2026 |            0.68 |        0.69 |         -23.87 |     -31.66 |
