"""Data access with on-disk caching.

Sources (all free):
  * Ken French Data Library  - academic US stock portfolios back to 1926 (no survivorship bias)
  * FRED                     - Treasury bill rates
  * Alpha Vantage            - ETF/stock prices and congressional trade disclosures
                               (needs ALPHAVANTAGE_API_KEY; free tier = 25 calls/day, 1 call/sec)

Everything is cached under ./data so repeated runs cost no API calls. You can also
drop files in by hand: data/prices/<SYMBOL>.csv (Alpha Vantage weekly-adjusted CSV
format) and data/congress/<SYMBOL>.json (Alpha Vantage CONGRESS_TRADES JSON).
"""
from __future__ import annotations

import io
import json
import os
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

DATA = Path(os.environ.get("STRATLAB_DATA", Path(__file__).resolve().parent.parent / "data"))
FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{name}_CSV.zip"
AV_URL = "https://www.alphavantage.co/query"


def _get(url: str, **kw) -> bytes:
    r = requests.get(url, timeout=60, **kw)
    r.raise_for_status()
    return r.content


# ----------------------------------------------------------------- Ken French
def french(name: str) -> pd.DataFrame:
    """First table (value-weighted monthly returns) of a Ken French CSV file, as decimals.

    e.g. french("10_Industry_Portfolios"), french("F-F_Research_Data_Factors")
    """
    path = DATA / "french" / f"{name}.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        z = zipfile.ZipFile(io.BytesIO(_get(FRENCH_URL.format(name=name))))
        path.write_bytes(z.read(z.namelist()[0]))
    lines = path.read_text(encoding="latin-1").splitlines()
    start = next(i for i, l in enumerate(lines)
                 if l.startswith(",") and i + 1 < len(lines) and lines[i + 1].strip()[:6].isdigit())
    end = start + 1
    while end < len(lines) and len(lines[end].split(",")[0].strip()) == 6 and lines[end].strip()[:6].isdigit():
        end += 1
    df = pd.read_csv(io.StringIO("\n".join(lines[start:end])), index_col=0)
    df.index = pd.to_datetime(df.index.astype(str).str.strip(), format="%Y%m") + pd.offsets.MonthEnd(0)
    df.columns = [c.strip() for c in df.columns]
    return df.replace([-99.99, -999], np.nan) / 100


# ----------------------------------------------------------------------- FRED
def fred(series: str) -> pd.Series:
    path = DATA / "fred" / f"{series}.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"))
    df = pd.read_csv(path, parse_dates=[0], index_col=0)
    return pd.to_numeric(df.iloc[:, 0], errors="coerce")


# -------------------------------------------------------------- Alpha Vantage
_last_call = 0.0


def _av(params: dict) -> bytes:
    global _last_call
    key = os.environ.get("ALPHAVANTAGE_API_KEY")
    if not key:
        raise RuntimeError("Set ALPHAVANTAGE_API_KEY (see .env.example), or place the file in data/ by hand.")
    wait = 1.2 - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()
    body = _get(AV_URL, params={**params, "apikey": key})
    if body[:1] == b"{" and (b'"Note"' in body[:300] or b'"Information"' in body[:300] or b'"error"' in body[:300]):
        raise RuntimeError(f"Alpha Vantage refused the request (quota/premium): {body[:200]!r}")
    return body


def weekly_adjusted(symbol: str) -> pd.Series:
    """Weekly dividend-adjusted closes (Alpha Vantage TIME_SERIES_WEEKLY_ADJUSTED), ~1999 onward."""
    path = DATA / "prices" / f"{symbol.upper()}.csv"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(_av({"function": "TIME_SERIES_WEEKLY_ADJUSTED", "symbol": symbol, "datatype": "csv"}))
    df = pd.read_csv(path, parse_dates=["timestamp"]).dropna(subset=["adjusted close"])
    return df.set_index("timestamp")["adjusted close"].sort_index()


def yahoo_daily(symbols: list[str], refresh: bool = False) -> pd.DataFrame:
    """Daily dividend-adjusted closes from Yahoo Finance (unofficial API via yfinance; free, no key).
    Cached to data/prices/yahoo.csv; pass refresh=True to re-download through today."""
    path = DATA / "prices" / "yahoo.csv"
    if path.exists() and not refresh:
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        if set(symbols) <= set(df.columns):
            return df[symbols]
    import yfinance as yf
    df = yf.download(" ".join(symbols), start="1998-12-01", auto_adjust=True, progress=False)["Close"]
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path)
    return df[symbols]


def congress_trades(symbol: str | None = None, bioguide_id: str | None = None) -> list[dict]:
    """Congressional trade disclosures (House + Senate) for one stock or one member."""
    key = symbol.upper() if symbol else bioguide_id
    path = DATA / "congress" / f"{key}.json"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        params = {"function": "CONGRESS_TRADES"}
        params.update({"symbol": symbol} if symbol else {"bioguide_id": bioguide_id})
        path.write_bytes(_av(params))
    data = json.loads(path.read_text())
    return data.get("trades", data.get("data", []))
