"""Sector-ETF rotation: industry momentum mapped onto tradable SPDR sector ETFs.

Uses Ken French's 12-industry portfolios as the history (back to 1926) because they line up closely
with the 11 GICS sectors the SPDR ETFs track. The 'Other' catch-all has no ETF and is excluded.
Durables and Shops both map to XLY (they merge into one position if both are picked).

    python -m stratlab.sectors            # backtest tables + current picks
    python -m stratlab.sectors --capital 25000   # also print a target allocation in dollars

Costs: 0.10% per side on turnover + 0.09%/yr ETF expense ratio.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from .data import french
from .metrics import summarize

ETF = {"NoDur": "XLP", "Durbl": "XLY", "Manuf": "XLI", "Enrgy": "XLE", "Chems": "XLB",
       "BusEq": "XLK", "Telcm": "XLC", "Utils": "XLU", "Shops": "XLY", "Hlth": "XLV", "Money": "XLF"}
COST_SIDE, EXPENSE = 0.001, 0.0009 / 12


def rotate(P: pd.DataFrame, top: int = 3, lookback: int = 12, every: int = 1, trend: pd.Series | None = None,
           rf: pd.Series | None = None) -> pd.Series:
    """Hold the `top` industries by trailing return (months t-lookback..t-2), equal weight.
    `every`=3 rebalances quarterly. `trend` (market index) switches to T-bills below its 10-month average."""
    score = np.log1p(P).rolling(lookback - 1).sum().shift(1)
    w = score.rank(axis=1, ascending=False).le(top).astype(float)
    w = w.div(w.sum(axis=1), axis=0)
    if every > 1:                                   # only change holdings every N months
        keep = np.arange(len(w)) % every != 0
        w[keep] = np.nan
        w = w.ffill()
    w = w.shift(1)
    if trend is not None:
        idx = (1 + trend).cumprod()
        on = (idx > idx.rolling(10).mean()).astype(float).shift(1)
        w = w.mul(on, axis=0)
        cash = 1 - on
    else:
        cash = 0
    ret = (w * P).sum(axis=1) + (cash * rf if trend is not None else 0)
    turnover = w.diff().abs().sum(axis=1) + (cash.diff().abs() if trend is not None else 0)
    ret = ret - turnover * COST_SIDE - EXPENSE
    ret[w.sum(axis=1).add(cash if trend is not None else 0) == 0] = np.nan
    return ret


def picks(P: pd.DataFrame, top: int = 3, lookback: int = 12) -> pd.Series:
    """Trailing score at the latest month end (what you'd trade on for next month)."""
    return np.expm1(np.log1p(P).iloc[-(lookback - 1):].sum()).sort_values(ascending=False)


def report(capital: float | None = None) -> None:
    ind = french("12_Industry_Portfolios")
    P = ind[list(ETF)]                                  # drop 'Other'
    ff = french("F-F_Research_Data_Factors")
    mkt, rf = ff["Mkt-RF"] + ff["RF"], ff["RF"]
    mkt, rf = mkt.reindex(P.index), rf.reindex(P.index)

    S = pd.DataFrame({"Market (SPY-like)": mkt,
                      "Equal-weight all sectors": P.mean(axis=1) - EXPENSE})
    for top in (2, 3, 4):
        S[f"Top {top}, monthly"] = rotate(P, top)
    S["Top 3, quarterly"] = rotate(P, 3, every=3)
    S["Top 3, monthly + trend filter"] = rotate(P, 3, trend=mkt, rf=rf)
    last = S.dropna().index[-1]

    for label, a in [("1964-now", "1964-01"), ("1999-now (sector-ETF era)", "1999-01"), ("2010-now", "2010-01")]:
        tab = {k: summarize(S[k][a:], mkt[a:], rf[a:]) for k in S}
        print(f"\n### {label}   (data through {last:%Y-%m})\n" + pd.DataFrame(tab).T.to_string())

    yr = (1 + S.dropna()).groupby(S.dropna().index.year).prod() - 1
    cols = ["Market (SPY-like)", "Equal-weight all sectors", "Top 3, monthly", "Top 3, monthly + trend filter"]
    print("\nCalendar-year returns (%), 1999+:\n" + (yr.loc[1999:, cols] * 100).round(1).to_string())

    # How often does it lose to the market over rolling windows?
    r3, m = S["Top 3, monthly"]["1999":], mkt["1999":]
    for n, lab in [(12, "1y"), (36, "3y"), (60, "5y")]:
        ex = (1 + r3).rolling(n).apply(np.prod, raw=True) - (1 + m).rolling(n).apply(np.prod, raw=True)
        print(f"Rolling {lab} windows since 1999 where top-3 beat the market: {(ex.dropna() > 0).mean():.0%}")

    sc = picks(P)
    print(f"\nTrailing 12-month (skip latest) returns at {last:%Y-%m}:")
    print(pd.DataFrame({"ETF": [ETF[i] for i in sc.index], "return": (sc * 100).round(1)}).to_string())
    held = list(dict.fromkeys(ETF[i] for i in sc.index[:3]))
    idx = (1 + mkt).cumprod()
    on = bool(idx.iloc[-1] > idx.rolling(10).mean().iloc[-1])
    print(f"\nHold next month: {held} | market above 10-month average: {on}")
    if capital:
        alloc = pd.Series([ETF[i] for i in sc.index[:3]]).value_counts() / 3 * capital
        print("Target allocation ($):\n" + alloc.round(0).to_string())


SECTOR_ETFS = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]


def etf_monthly(refresh: bool = False) -> pd.DataFrame:
    """Month-end adjusted closes of the sector ETFs + SPY from Yahoo, completed months only."""
    from .data import yahoo_daily
    m = yahoo_daily(SECTOR_ETFS + ["SPY"], refresh).resample("ME").last()
    return m[m.index < pd.Timestamp.today().normalize().replace(day=1)]


def live_signal(capital: float | None = None, top: int = 3) -> None:
    """This month's picks from real ETF prices: return over months t-12..t-1 (latest month skipped)."""
    m = etf_monthly(refresh=True)
    score = (m.iloc[-2] / m.iloc[-13] - 1).drop("SPY").dropna().sort_values(ascending=False)
    spy = m["SPY"]
    on = bool(spy.iloc[-1] > spy.iloc[-10:].mean())
    print(f"Signal as of {m.index[-1]:%Y-%m} close (11-month return, latest month skipped):")
    print((score * 100).round(1).to_string())
    print(f"\nHold: {list(score.index[:top])} | SPY above 10-month average: {on}")
    if capital:
        print("Target ($): " + ", ".join(f"{s} {capital / top:,.0f}" for s in score.index[:top]))


def etf_backtest(top: int = 3) -> None:
    """Same rule run on the actual ETFs (1999+; XLRE from 2015, XLC from 2018 join when they have 12 months)."""
    m = etf_monthly()
    R = m.pct_change()
    P, spy = R.drop(columns="SPY"), R["SPY"]
    r = rotate(P, top).dropna()
    rf = french("F-F_Research_Data_Factors")["RF"]
    r.index, spy.index = r.index.to_period("M").to_timestamp("M"), spy.index.to_period("M").to_timestamp("M")
    print(pd.Series(summarize(r, spy.reindex(r.index), rf.reindex(r.index).fillna(0))).to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--capital", type=float)
    ap.add_argument("--live", action="store_true", help="current picks from real ETF prices")
    ap.add_argument("--etf", action="store_true", help="backtest on actual ETF prices")
    a = ap.parse_args()
    live_signal(a.capital) if a.live else etf_backtest() if a.etf else report(a.capital)
