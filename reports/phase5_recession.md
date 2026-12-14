# Phase 5: Recession signals and lead times

NBER recessions since 1962: 1970-01, 1973-12, 1980-02, 1981-08, 1990-08, 2001-04, 2008-01, 2020-03. Lead = months from the signal to the recession start (positive = warning came first). Monthly averages of daily spreads; Sahm and credit signals use their point-in-time values.

**Summary:** 10y-3m inversion preceded 8/8 recessions; lead median 12 months (range 6 to 17). Re-steepening came a median 1 month after the start (range: 7 months before to 7 months after).

## Lead times

| recession_start   | 10y3m inverts   | 10y2y inverts   | probit p>30% (OOS)   | credit z>1    | Sahm >= 0.5   | 10y3m re-steepens   |
|:------------------|:----------------|:----------------|:---------------------|:--------------|:--------------|:--------------------|
| 1970-01           | 1968-12 (+13)   | n/a             | n/a                  | n/a           | 1969-11 (+2)  | 1970-03 (-2)        |
| 1973-12           | 1973-06 (+6)    | n/a             | n/a                  | n/a           | 1974-04 (-4)  | 1974-07 (-7)        |
| 1980-02           | 1978-11 (+15)   | 1978-09 (+17)   | n/a                  | n/a           | 1980-05 (-3)  | 1980-05 (-3)        |
| 1981-08           | 1980-10 (+10)   | 1980-09 (+11)   | n/a                  | n/a           | 1981-12 (-4)  | 1981-10 (-2)        |
| 1990-08           | 1989-06 (+14)   | 1989-01 (+19)   | none                 | 1990-11 (-3)  | 1990-12 (-4)  | 1990-01 (+7)        |
| 2001-04           | 2000-07 (+9)    | 2000-02 (+14)   | 2000-08 (+8)         | 1999-08 (+20) | 2001-07 (-3)  | 2001-02 (+2)        |
| 2008-01           | 2006-08 (+17)   | 2006-02 (+23)   | 2006-10 (+15)        | 2007-08 (+5)  | 2008-05 (-4)  | 2007-06 (+7)        |
| 2020-03           | 2019-05 (+10)   | none            | 2019-06 (+9)         | 2020-03 (+0)  | 2020-05 (-2)  | 2020-03 (+0)        |

## 10y-3m inversion episodes and outcomes

| inversion_start   | inversion_end   |   months |   min_spread |   months_to_next_recession | outcome                                  |
|:------------------|:----------------|---------:|-------------:|---------------------------:|:-----------------------------------------|
| 1966-01           | 1966-01         |        1 |        -0.09 |                         48 | FALSE POSITIVE (no recession within 24m) |
| 1966-09           | 1967-02         |        6 |        -0.49 |                         40 | FALSE POSITIVE (no recession within 24m) |
| 1968-12           | 1969-02         |        3 |        -0.28 |                         13 | recession 1970-01                        |
| 1969-04           | 1969-04         |        1 |        -0.12 |                          9 | recession 1970-01                        |
| 1969-06           | 1970-02         |        9 |        -0.51 |                          7 | recession 1970-01                        |
| 1973-06           | 1974-06         |       13 |        -1.59 |                          6 | recession 1973-12                        |
| 1974-08           | 1974-09         |        2 |        -1.25 |                         66 | FALSE POSITIVE (no recession within 24m) |
| 1974-11           | 1974-11         |        1 |        -0.06 |                         63 | FALSE POSITIVE (no recession within 24m) |
| 1978-11           | 1980-04         |       18 |        -3.28 |                         15 | recession 1980-02                        |
| 1980-10           | 1981-09         |       12 |        -3.51 |                         10 | recession 1981-08                        |
| 1989-06           | 1989-08         |        3 |        -0.16 |                         14 | recession 1990-08                        |
| 1989-11           | 1989-12         |        2 |        -0.07 |                          9 | recession 1990-08                        |
| 2000-07           | 2001-01         |        7 |        -0.7  |                          9 | recession 2001-04                        |
| 2006-08           | 2007-05         |       10 |        -0.51 |                         17 | recession 2008-01                        |
| 2019-05           | 2019-09         |        5 |        -0.36 |                         10 | recession 2020-03                        |
| 2020-02           | 2020-02         |        1 |        -0.04 |                          1 | recession 2020-03                        |
| 2022-11           | 2024-11         |       25 |        -1.7  |                        nan | FALSE POSITIVE (no recession within 24m) |
| 2025-03           | 2025-04         |        2 |        -0.03 |                        nan | window still open                        |

## Probit models: P(recession in month t+12)

| model                 | sample             |   n |   coef slope_10y3m |   z slope_10y3m |   pseudo_R2 |   AUC |   coef baa10y_z3y |   z baa10y_z3y |
|:----------------------|:-------------------|----:|-------------------:|----------------:|------------:|------:|------------------:|---------------:|
| M1: 10y-3m            | 1962-01 to 2025-11 | 767 |             -0.558 |           -4.34 |       0.217 | 0.84  |           nan     |         nan    |
| M1: 10y-3m (1987+)    | 1987-01 to 2025-11 | 467 |             -0.426 |           -2.51 |       0.125 | 0.793 |           nan     |         nan    |
| M2: 10y-3m + credit z | 1987-01 to 2025-11 | 467 |             -0.549 |           -3.5  |       0.228 | 0.861 |             0.327 |           2.34 |
| M3: credit z only     | 1987-01 to 2025-11 | 467 |            nan     |          nan    |       0.071 | 0.679 |             0.245 |           2.09 |

Out-of-sample M1 (expanding refits from 1985-01, labels used only after a 12-month NBER delay): **AUC 0.776** over 491 months.

Peak out-of-sample probability in the 24 months before each recession:

| recession_start   |   max p_oos in prior 24m |
|:------------------|-------------------------:|
| 1990-08           |                    0.271 |
| 2001-04           |                    0.41  |
| 2008-01           |                    0.381 |
| 2020-03           |                    0.358 |

2022-26 (no recession dated): p_oos peaked at 69.1% in 2023-05.

## Current reading

Latest month 2026-12 (partial month average): 10y-3m = 0.66pp -> P(recession in 2027-12) = 11.9% (out-of-sample model), 11.6% (in-sample fit).

Caveats: 8 recessions is a small sample; NBER dates are revised and announced late; the 2022-24 inversion (the longest on record) has not been followed by an NBER-dated recession as of the data.
