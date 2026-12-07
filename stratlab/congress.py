"""Score congressional stock trades against SPY.

    python -m stratlab.congress NVDA AAPL MSFT ...

For every disclosed BUY/SELL of a common stock we compare the stock's return with SPY's
over the next 3, 6 and 12 months:
  * BUY  scores (stock - SPY)       - good if the stock then beat the market
  * SELL scores (SPY - stock)       - good if they got out before it lagged
Measured twice: from the TRADE date (the member's own result) and from the FILING date
("copycat": what you could earn following the public disclosure, up to 45 days later).

Caveats: disclosures give dollar RANGES not exact sizes; weekly closes approximate trade
prices; a handful of stocks is NOT a fair sample of a member's skill (one huge winner like
NVDA makes every buyer look brilliant) - use many tickers before ranking people.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .data import DATA, congress_trades, weekly_adjusted

HORIZONS = {"3m": 13, "6m": 26, "12m": 52}   # weeks


def fwd(series: pd.Series, when, weeks: int) -> float:
    if pd.isna(when):
        return np.nan
    i = series.index.searchsorted(when)        # first weekly close on/after the date
    return np.nan if i + weeks >= len(series) else series.iloc[i + weeks] / series.iloc[i] - 1


def score(symbols: list[str]) -> pd.DataFrame:
    spy = weekly_adjusted("SPY")
    rows = []
    for sym in symbols:
        px = weekly_adjusted(sym)
        for t in congress_trades(symbol=sym):
            if t.get("transaction_type") not in ("BUY", "SELL") or t.get("asset_type_code") not in ("Stock", "ST", None):
                continue
            row = dict(symbol=sym, member=t["politician_canonical"], party=t["party"], chamber=t["chamber"],
                       side=t["transaction_type"], owner=t.get("owner_code"),
                       trade_date=pd.Timestamp(t["transaction_date"]),
                       filed_date=pd.Timestamp(t["filed_date"]) if t.get("filed_date") else pd.NaT,
                       amount_mid=(float(t.get("amount_min") or 0) + float(t.get("amount_max") or t.get("amount_min") or 0)) / 2)
            sign = 1 if row["side"] == "BUY" else -1
            for h, w in HORIZONS.items():
                for base, lab in [("trade_date", "trade"), ("filed_date", "copy")]:
                    row[f"{lab}_{h}"] = sign * (fwd(px, row[base], w) - fwd(spy, row[base], w))
            rows.append(row)
    return pd.DataFrame(rows)


def report(df: pd.DataFrame, min_trades: int = 4) -> None:
    pct = lambda x: f"{x.mean() * 100:+.1f}%" if x.notna().any() else "n/a"
    def table(g):
        return pd.DataFrame({"trades": g.size(),
                             "beat SPY 12m": g["trade_12m"].apply(lambda x: f"{(x.dropna() > 0).mean():.0%}"),
                             "avg edge 3m": g["trade_3m"].apply(pct),
                             "avg edge 12m": g["trade_12m"].apply(pct),
                             "copycat edge 12m": g["copy_12m"].apply(pct)})
    print(f"{len(df)} trades | {df.symbol.nunique()} stocks | {df.member.nunique()} members | "
          f"{df.trade_date.min():%Y-%m} to {df.trade_date.max():%Y-%m}\n")
    df = df.assign(all="ALL")
    for k in ["all", "side", "party", "chamber"]:
        print(table(df.groupby(k)).to_string(), "\n")
    m = table(df.groupby("member"))
    m = m[m.trades >= min_trades].assign(_k=df.groupby("member")["trade_12m"].mean()).sort_values("_k", ascending=False)
    print(f"Members with >= {min_trades} trades, by average 12-month edge vs SPY:\n" + m.drop(columns="_k").to_string())


if __name__ == "__main__":
    syms = [s.upper() for s in sys.argv[1:]] or ["NVDA"]
    out = score(syms)
    (DATA / "results").mkdir(parents=True, exist_ok=True)
    out.to_csv(DATA / "results" / "congress_scored_trades.csv", index=False)
    report(out)
