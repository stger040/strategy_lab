"""Breadth + transfer + leverage tests for the regime-switching system.

    python -m stratlab.breadth

1. 83 large US stocks (large caps circa 2000-2005, incl. later laggards; delisted names unavailable),
   all scored on 2006-2026:
   - honest   : each stock's own walk-forward mapping (switching.walk_forward)
   - transfer : mapping deliberately OVERFIT with hindsight on S&P 500 + Nasdaq-100 1980-2005, frozen,
                then applied unchanged to every stock in 2006-2026 (different assets AND later period)
   - best single strategy (walk-forward, no regimes) and buy & hold
2. Equal-weight portfolios of all stocks under each method.
3. Leverage on the index versions: L x system return, borrowing at T-bill + 1.5% (approx. IB margin).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import DATA
from .replicate import load
from .switching import STRATS, positions, regimes, run, stats, walk_forward

EVAL = "2006"
UNIVERSE = """GE MSFT XOM WMT C PFE INTC CSCO AIG IBM JNJ BAC KO PG MRK ORCL VZ T HD PEP WFC MO BMY AMGN JPM MDT LLY TXN
QCOM DIS CMCSA HPQ MMM UNH ABT AXP BA CVX COP SLB MCD F CAT HON UPS FDX LOW TGT MS GS USB BK MET ALL AAPL AMZN EBAY
ADBE AMAT MU HAL KMB CL GIS UNP NSC EMR ITW GD LMT RTX NKE SBUX COST CVS WBA BBY SPG DUK SO EXC D AEP NEM NVDA""".split()


def regime_returns(o, asset, rf, end=None):
    """Next-day return of every strategy, labelled with the regime at the decision close."""
    P = positions(o)
    nxt = pd.DataFrame({s: P[s].shift(1) * asset + (1 - P[s].shift(1)) * rf for s in STRATS}).shift(-1)
    return nxt.assign(reg=regimes(o["Close"])).loc[:end].dropna()


def apply_mapping(o, asset, rf, mapping):
    P = positions(o)
    choice = regimes(o["Close"]).map(mapping).dropna()
    return run(P, choice, asset, rf)


def main() -> None:
    d = load(); raw, rf = d["raw"], d["rf"]
    pd.set_option("display.width", 250)

    # ---- the deliberately overfit mapping: hindsight on two indices, 1980-2005 only
    pool = pd.concat([regime_returns(raw["^GSPC"].dropna(), d["sp"], rf, "2005"),
                      regime_returns(raw["^NDX"].dropna(), d["nas"], rf, "2005")])
    transfer_map = pool.groupby("reg")[STRATS].mean().idxmax(axis=1).to_dict()
    print("Overfit mapping learned on S&P 500 + Nasdaq-100, 1980-2005 (then frozen):", transfer_map)

    rows, curves = {}, {k: {} for k in ["Buy & hold", "Honest walk-forward", "Transfer (frozen overfit map)",
                                         "Best single strategy"]}
    for s in UNIVERSE:
        if s not in raw:
            continue
        o = raw[s].dropna()
        asset = o["Close"].pct_change(); r_ = rf.reindex(o.index).fillna(0)
        P = positions(o)
        honest, _ = walk_forward(P, regimes(o["Close"]), asset, r_)
        single, _ = walk_forward(P, regimes(o["Close"]), asset, r_, by_regime=False)
        trans = apply_mapping(o, asset, r_, transfer_map)
        bh = asset
        x = {"Buy & hold": bh, "Honest walk-forward": honest, "Transfer (frozen overfit map)": trans,
             "Best single strategy": single}
        x = {k: v.loc[EVAL:].dropna() for k, v in x.items()}
        if min(len(v) for v in x.values()) < 252 * 5:
            continue
        for k, v in x.items():
            curves[k][s] = v
        rows[s] = {k: stats(v, x["Buy & hold"]) for k, v in x.items()}
    n = len(rows)
    print(f"\n### {n} stocks, 2006-2026: how often each method beat buy & hold")
    agg = {}
    for k in ["Honest walk-forward", "Transfer (frozen overfit map)", "Best single strategy"]:
        ex = np.array([float(rows[s][k]["vs B&H"].rstrip("%")) for s in rows])
        sh = np.array([float(rows[s][k]["Sharpe"]) > float(rows[s]["Buy & hold"]["Sharpe"]) for s in rows])
        dd = np.array([float(rows[s][k]["maxDD"].rstrip("%")) > float(rows[s]["Buy & hold"]["maxDD"].rstrip("%")) for s in rows])
        agg[k] = {"avg excess/yr": f"{ex.mean():+.1f}%", "median excess": f"{np.median(ex):+.1f}%",
                  "beat B&H return": f"{(ex > 0).mean():.0%}", "better Sharpe": f"{sh.mean():.0%}",
                  "smaller max DD": f"{dd.mean():.0%}"}
    print(pd.DataFrame(agg).T.to_string())

    print(f"\n### Equal-weight portfolio of all {n} stocks, rebalanced daily, 2006-2026")
    port = {k: pd.DataFrame(v).mean(axis=1) for k, v in curves.items()}
    print(pd.DataFrame({k: stats(v, port["Buy & hold"]) for k, v in port.items()}).T.to_string())
    diff = port["Transfer (frozen overfit map)"] - port["Buy & hold"]
    diffh = port["Honest walk-forward"] - port["Buy & hold"]
    for lab, dfx in [("transfer", diff), ("honest", diffh)]:
        t = dfx.mean() / dfx.std() * np.sqrt(len(dfx))
        print(f"t-stat of daily return difference ({lab} - buy&hold): {t:.2f}  (|t|>2 ~ unlikely to be luck)")
    yr = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in port.items()})
    print("\nCalendar years (%):\n" + (yr * 100).round(1).to_string())

    # ---- leverage on the index versions
    print("\n### Leverage on the index versions (borrowing at T-bill + 1.5%), 2006-2026 and full history")
    for name, o, asset in [("S&P 500", raw["^GSPC"].dropna(), d["sp"]), ("Nasdaq-100", raw["^NDX"].dropna(), d["nas"])]:
        asset = asset.reindex(o.index); r_ = rf.reindex(o.index).fillna(0)
        P = positions(o)
        sysr, _ = walk_forward(P, regimes(o["Close"]), asset, r_)
        tr = apply_mapping(o, asset, r_, transfer_map).loc[EVAL:]
        out = {}
        for per, base in [("full", sysr), ("2006+", sysr.loc[EVAL:])]:
            bh = asset.reindex(base.index)
            out[f"buy & hold ({per})"] = stats(bh, bh)
            for L in (1.0, 1.25, 1.5, 2.0):
                lev = L * base - (L - 1) * (r_.reindex(base.index) + 0.015 / 252)
                out[f"switching x{L} ({per})"] = stats(lev, bh)
        print(f"\n{name}\n" + pd.DataFrame(out).T.to_string())
    pd.DataFrame(port).to_pickle(DATA / "results" / "breadth_portfolios.pkl")


if __name__ == "__main__":
    main()
