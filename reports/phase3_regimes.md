# Phase 3: Regime detection
Sample: weekly, 1987-01-02 to 2026-12-11 (2085 weeks).
HMM inputs (standardized): 10y-3m slope, Baa-10y credit spread, log 21-day realized vol, 12-month change in unemployment (clipped to (-2.0, 3.0)).

## Model selection

|   K |   log_lik |   BIC |   switches |   min_state_share |
|----:|----------:|------:|-----------:|------------------:|
|   2 |     -8994 | 18225 |         12 |             0.327 |
|   3 |     -7773 | 15928 |         13 |             0.219 |
|   4 |     -6983 | 14509 |         26 |             0.159 |
|   5 |     -6621 | 13960 |         29 |             0.094 |
|   6 |     -6072 | 13053 |         26 |             0.035 |

BIC keeps falling as K grows (typical with ~2,000 observations), so K=4 was chosen for interpretability: each state maps to a distinct cycle phase. K=5 is shown below as a robustness check.

## HMM state profiles (full sample, smoothed; descriptive only)

| state             |   share_of_weeks |   avg_spell_weeks |   slope_10y3m |   baa10y |   unrate_chg_12m |   rv_21d |   vix |   cpi_yoy |   nber_recession |
|:------------------|-----------------:|------------------:|--------------:|---------:|-----------------:|---------:|------:|----------:|-----------------:|
| Recovery          |            0.323 |             112.2 |          2.39 |     2.47 |            -0.78 |    15.16 | 18    |      2.75 |             0    |
| Late cycle calm   |            0.313 |             108.7 |          0.44 |     1.65 |            -0.21 |    12.69 | 16.82 |      3.17 |             0.01 |
| Late cycle stress |            0.205 |              38.9 |          0.65 |     2.32 |            -0.22 |    16.65 | 19.87 |      2.83 |             0.12 |
| Contraction       |            0.159 |              83   |          2.61 |     2.89 |             1.7  |    20.65 | 25.01 |      2.29 |             0.29 |

## Transition matrix (weekly)

|                   |   Recovery |   Late cycle calm |   Late cycle stress |   Contraction |
|:------------------|-----------:|------------------:|--------------------:|--------------:|
| Recovery          |      0.991 |             0.001 |               0.007 |         0     |
| Late cycle calm   |      0     |             0.992 |               0.008 |         0     |
| Late cycle stress |      0.005 |             0.012 |               0.974 |         0.009 |
| Contraction       |      0.012 |             0     |               0     |         0.988 |

## HMM episodes (>= 8 weeks)

| state             | start      | end        |   weeks |
|:------------------|:-----------|:-----------|--------:|
| Late cycle stress | 1987-01-02 | 1987-04-03 |      14 |
| Recovery          | 1987-04-10 | 1988-08-19 |      72 |
| Late cycle calm   | 1988-09-23 | 1990-09-28 |     106 |
| Late cycle stress | 1990-10-05 | 1990-12-28 |      13 |
| Contraction       | 1991-01-04 | 1992-11-27 |     100 |
| Recovery          | 1992-12-04 | 1994-11-18 |     103 |
| Late cycle calm   | 1994-11-25 | 1998-08-21 |     196 |
| Late cycle stress | 1998-08-28 | 1999-12-17 |      69 |
| Late cycle calm   | 1999-12-24 | 2000-02-18 |       9 |
| Late cycle stress | 2000-02-25 | 2001-08-31 |      80 |
| Contraction       | 2001-09-07 | 2002-11-15 |      63 |
| Recovery          | 2002-11-22 | 2004-11-05 |     103 |
| Late cycle stress | 2004-11-12 | 2005-01-14 |      10 |
| Late cycle calm   | 2005-01-21 | 2007-08-10 |     134 |
| Late cycle stress | 2007-08-17 | 2008-02-29 |      29 |
| Contraction       | 2008-03-07 | 2010-05-28 |     117 |
| Recovery          | 2010-06-04 | 2016-07-01 |     318 |
| Late cycle stress | 2016-07-08 | 2017-12-22 |      77 |
| Late cycle calm   | 2017-12-29 | 2018-05-25 |      22 |
| Late cycle stress | 2018-06-01 | 2020-03-13 |      94 |
| Contraction       | 2020-05-08 | 2021-04-30 |      52 |
| Recovery          | 2021-05-07 | 2022-10-07 |      75 |
| Late cycle stress | 2022-10-14 | 2023-05-26 |      33 |
| Late cycle calm   | 2023-06-02 | 2026-12-11 |     185 |

## Out-of-sample HMM (yearly expanding refits, filtered probabilities, 1997-01-01+)

Agreement with full-sample smoothed states: **72.9%** of weeks.

| state             |   share_of_weeks |   avg_spell_weeks |   slope_10y3m |   baa10y |   unrate_chg_12m |   rv_21d |   vix |   cpi_yoy |   nber_recession |
|:------------------|-----------------:|------------------:|--------------:|---------:|-----------------:|---------:|------:|----------:|-----------------:|
| Recovery          |            0.19  |              33   |          2.44 |     2.55 |            -0.82 |    13.72 | 17.59 |      2.26 |             0    |
| Late cycle calm   |            0.305 |              53   |          0.27 |     1.69 |            -0.19 |    13.26 | 17.03 |      2.89 |             0    |
| Late cycle stress |            0.345 |              28.4 |          1.3  |     2.69 |             0.05 |    18.18 | 21.38 |      2.31 |             0.07 |
| Contraction       |            0.159 |              35.6 |          2    |     2.88 |             0.83 |    22.03 | 25.78 |      2.83 |             0.33 |

## NBER recession weeks by state

|                   |   HMM (full sample) |   HMM (out-of-sample) |
|:------------------|--------------------:|----------------------:|
| Recovery          |                0.01 |                  0    |
| Late cycle calm   |                0.06 |                  0    |
| Late cycle stress |                0.32 |                  0.32 |
| Contraction       |                0.61 |                  0.68 |

## Rule-based baseline

Inverted = 10y-3m < 0; stress = Baa-10y z-score (3y) > 1.0.

| state                 |   share_of_weeks |   avg_spell_weeks |   slope_10y3m |   baa10y |   unrate_chg_12m |   rv_21d |   vix |   cpi_yoy |   nber_recession |
|:----------------------|-----------------:|------------------:|--------------:|---------:|-----------------:|---------:|------:|----------:|-----------------:|
| Expansion             |            0.718 |              29.3 |          1.74 |     2.11 |            -0.23 |    13.72 | 17.59 |      2.81 |             0.02 |
| Late cycle (inverted) |            0.103 |              10.7 |         -0.65 |     1.81 |            -0.07 |    13.01 | 15.86 |      3.55 |             0    |
| Inverted + stress     |            0.013 |               5.6 |         -0.43 |     2.61 |            -0.18 |    21.12 | 24.63 |      3.37 |             0    |
| Stress (steep curve)  |            0.166 |               9.9 |          1.73 |     3.09 |             0.52 |    24.65 | 27.17 |      2.41 |             0.36 |

### Rule regime vs HMM state (row shares)

| rule_regime           |   Recovery |   Late cycle calm |   Late cycle stress |   Contraction |
|:----------------------|-----------:|------------------:|--------------------:|--------------:|
| Expansion             |        0.4 |              0.33 |                0.14 |          0.12 |
| Late cycle (inverted) |        0   |              0.73 |                0.27 |          0    |
| Inverted + stress     |        0   |              0    |                1    |          0    |
| Stress (steep curve)  |        0.2 |              0.01 |                0.36 |          0.42 |

## Robustness: K=5 state means

|    |   slope_10y3m |   baa10y |   log_rv |   unrate_chg_12m |
|---:|--------------:|---------:|---------:|-----------------:|
|  0 |          0.42 |     1.68 |     2.48 |            -0.22 |
|  1 |          0.88 |     2.31 |     2.71 |            -0.5  |
|  2 |          2.78 |     3.55 |     3.2  |             1.16 |
|  3 |          2.33 |     2.63 |     2.57 |            -0.83 |
|  4 |          2.72 |     2.15 |     2.49 |             1.04 |

Share of each K=5 state falling in each K=4 state:

| row_0             |   K5_s0 |   K5_s1 |   K5_s2 |   K5_s3 |   K5_s4 |
|:------------------|--------:|--------:|--------:|--------:|--------:|
| Contraction       |     0   |    0.01 |    0.7  |       0 |    0.63 |
| Late cycle calm   |     0.9 |    0    |    0    |       0 |    0    |
| Late cycle stress |     0.1 |    0.81 |    0.02 |       0 |    0    |
| Recovery          |     0   |    0.18 |    0.28 |       1 |    0.37 |

## Latest week (2026-12-11)

- Rule-based: **Expansion**
- HMM (full sample): **Late cycle calm**
- HMM (out-of-sample): **Late cycle calm**  
  probabilities: Recovery 0.00, Late cycle calm 1.00, Late cycle stress 0.00, Contraction 0.00
