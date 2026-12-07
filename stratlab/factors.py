"""Long-only factor, industry-momentum and trend-filter backtests on Ken French data.

    python -m stratlab.factors            # main table + recent calendar years + current signal
    python -m stratlab.factors --robust   # industry-momentum parameter sweep

Costs: momentum decile -1.5%/yr (high turnover), value/profitability quintiles -0.2%/yr,
industry rotation and trend switches 0.10% per side on actual turnover.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from .data import french
from .metrics import summarize

COST_SIDE = 0.001


def load():
    ff = french("F-F_Research_Data_Factors")
    return dict(mkt=ff["Mkt-RF"] + ff["RF"], rf=ff["RF"],
                mom=french("10_Portfolios_Prior_12_2"), op=french("Portfolios_Formed_on_OP"),
                bm=french("Portfolios_Formed_on_BE-ME"), ind10=french("10_Industry_Portfolios"),
                ind49=french("49_Industry_Portfolios"))


def industry_momentum(P: pd.DataFrame, top: int = 3, lookback: int = 12) -> tuple[pd.Series, pd.DataFrame]:
    """Hold the `top` industries by trailing (lookback..2)-month return, equal weight, monthly.
    The most recent month is skipped (short-term reversal), so a 12 lookback = months t-12..t-2."""
    score = np.log1p(P).rolling(lookback - 1).sum().shift(1)       # known at end of month t-1
    w = score.rank(axis=1, ascending=False).le(top).astype(float)
    w = w.div(w.sum(axis=1), axis=0).shift(1)                       # held during month t
    ret = (w * P).sum(axis=1) - w.diff().abs().sum(axis=1) * COST_SIDE
    ret[w.sum(axis=1) == 0] = np.nan
    return ret, score


def trend_filter(asset: pd.Series, mkt: pd.Series, rf: pd.Series, months: int = 10) -> pd.Series:
    """Hold `asset` while the market total-return index is above its N-month average, else T-bills."""
    idx = (1 + mkt).cumprod()
    on = (idx > idx.rolling(months).mean()).astype(float).shift(1)
    return on * asset + (1 - on) * rf - on.diff().abs().fillna(0) * COST_SIDE


def strategies(d: dict) -> tuple[pd.DataFrame, pd.Series]:
    S = pd.DataFrame({"Market (index fund)": d["mkt"]})
    S["Momentum top 10%"] = d["mom"]["Hi PRIOR"] - 0.015 / 12
    S["Profitability top 20%"] = d["op"]["Hi 20"] - 0.002 / 12
    S["Value top 20%"] = d["bm"]["Hi 20"] - 0.002 / 12
    S["3-factor blend"] = S[["Momentum top 10%", "Profitability top 20%", "Value top 20%"]].mean(axis=1)
    S["Industry momentum (top 3/10, 12m)"], score = industry_momentum(d["ind10"])
    S["Market + trend filter"] = trend_filter(d["mkt"], d["mkt"], d["rf"])
    S["3-factor blend + trend filter"] = trend_filter(S["3-factor blend"], d["mkt"], d["rf"])
    S["Industry mom + trend filter"] = trend_filter(S["Industry momentum (top 3/10, 12m)"], d["mkt"], d["rf"])
    return S, score


def main_report(d: dict) -> None:
    S, score = strategies(d)
    last = S.dropna().index[-1]
    for label, a in [("1964-now", "1964-01"), ("1994-now (post-publication)", "1994-01"), ("2010-now", "2010-01")]:
        tab = {k: summarize(S[k][a:], d["mkt"][a:], d["rf"][a:]) for k in S}
        print(f"\n### {label}   (data through {last:%Y-%m})\n" + pd.DataFrame(tab).T.to_string())
    yr = (1 + S.dropna()).groupby(S.dropna().index.year).prod() - 1
    print("\nCalendar-year returns (%):\n" + (yr.loc[2018:] * 100).round(1).to_string())
    idx = (1 + d["mkt"]).cumprod()
    print("\nCurrent industry-momentum picks:", list(score.iloc[-1].sort_values(ascending=False).index[:3]),
          "| trend filter invested:", bool(idx.iloc[-1] > idx.rolling(10).mean().iloc[-1]))


def robustness(d: dict) -> None:
    for label, P, tops in [("10 industries", d["ind10"], [2, 3, 4]), ("49 industries", d["ind49"], [5, 8, 12])]:
        for a in ["1964", "1994", "2010"]:
            rows = {}
            for top in tops:
                cells = []
                for lb in [6, 9, 12]:
                    r = industry_momentum(P, top, lb)[0][a:].dropna()
                    b = d["mkt"].reindex(r.index)
                    yrs = len(r) / 12
                    cells.append(f"{((1 + r).prod() ** (1 / yrs) - (1 + b).prod() ** (1 / yrs)) * 100:+.1f}")
                rows[f"top {top}"] = cells
            print(f"\n{label}, {a}-now: excess CAGR vs market (%/yr), lookback 6/9/12 months\n"
                  + pd.DataFrame(rows, index=["6m", "9m", "12m"]).T.to_string())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--robust", action="store_true")
    args = ap.parse_args()
    data = load()
    robustness(data) if args.robust else main_report(data)
