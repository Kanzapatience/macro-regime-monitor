"""Central configuration: paths and the series universe."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
REPORTS_DIR = ROOT / "reports"
DB_PATH = DATA_DIR / "macro.db"

# FRED series to ingest.
#   group         : used for organisation / reporting
#   first_release : also pull ALFRED first-release values (point-in-time data
#                   for series that get revised), to avoid look-ahead bias
FRED_SERIES = [
    # --- Treasury yields (daily) ---
    {"id": "DTB3",   "group": "yields", "first_release": False},  # 3m T-bill, secondary mkt, discount basis, 1954+
    {"id": "DGS3MO", "group": "yields", "first_release": False},  # 3m constant maturity, 1981+
    {"id": "DGS2",   "group": "yields", "first_release": False},  # 1976+
    {"id": "DGS5",   "group": "yields", "first_release": False},  # for curvature
    {"id": "DGS10",  "group": "yields", "first_release": False},  # 1962+
    {"id": "DGS30",  "group": "yields", "first_release": False},
    # --- Treasury yields (monthly, longer history for recession lead-time study) ---
    {"id": "GS10",   "group": "yields_monthly", "first_release": False},  # 1953+
    {"id": "TB3MS",  "group": "yields_monthly", "first_release": False},  # 1934+
    # --- Pre-computed curve spreads (daily) ---
    {"id": "T10Y2Y", "group": "spreads", "first_release": False},
    {"id": "T10Y3M", "group": "spreads", "first_release": False},
    # --- Credit ---
    {"id": "BAA10Y",       "group": "credit", "first_release": False},  # Moody's Baa - 10y, long history
    {"id": "BAMLH0A0HYM2", "group": "credit", "first_release": False},  # HY OAS (FRED history is truncated)
    # --- Volatility ---
    {"id": "VIXCLS", "group": "vol", "first_release": False},
    # --- Macro (revised -> pull first release too) ---
    {"id": "UNRATE",       "group": "macro", "first_release": True},
    {"id": "CPIAUCSL",     "group": "macro", "first_release": True},   # first-release used for release DATES only
    {"id": "CPIAUCNS",     "group": "macro", "first_release": False},  # NSA CPI is not revised -> point-in-time y/y
    {"id": "ICSA",         "group": "macro", "first_release": True},
    {"id": "SAHMREALTIME", "group": "macro", "first_release": False},  # already real-time by construction
    # --- Labels (validation only, never a model input) ---
    {"id": "USREC", "group": "labels", "first_release": False},
]

# Equity / ETF tickers (Yahoo Finance)
EQUITY_TICKERS = [
    "^GSPC",     # S&P 500 price index, 1927+
    "^SP500TR",  # S&P 500 total return index, 1988+
    "SPY",       # ETF, 1993+
]
