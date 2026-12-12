"""IBS and Williams %R(2) on individual Nasdaq-100 stocks (does the index edge exist stock by stock?).

    python -m stratlab.nasdaq_stocks

Universe: current Nasdaq-100 members + earlier members that still trade (delisted/acquired names are not
on Yahoo -> survivorship bias: every stock here survived. The comparison against each stock's OWN buy &
hold is affected far less than absolute returns.)
Rules (same code as stratlab.library): IBS: buy close IBS < 0.2, sell close IBS > 0.7. Williams %R(2) < -90
(close in the bottom 10% of the 2-day range), sell on a close above the prior day's high. Signal at the
close, earn the next day, cash at T-bills.
Tests, TRAIN 1996-2005 vs TEST 2006-2026:
  1. per stock: strategy vs that stock's buy & hold (CAGR, Sharpe); return per invested day vs average day
  2. a tradeable portfolio: each day, equal weight in all stocks with an active signal (cash if none),
     costs on actual weight changes at 0.05% and 0.15% per side; vs equal-weight buy & hold of all stocks
"""
from __future__ import annotations

import logging
import time

import numpy as np
import pandas as pd

from .data import DATA
from .library import library
from .replicate import load

D = 252
TRAIN, TEST = ("1996", "2005"), ("2006", "2026")
CURRENT = """AAPL MSFT NVDA AMZN META GOOGL AVGO TSLA COST NFLX AMD PEP ADBE CSCO TMUS INTC QCOM TXN AMGN INTU ISRG
CMCSA HON AMAT BKNG VRTX ADP PANW SBUX GILD MU ADI LRCX MDLZ REGN KLAC MELI SNPS CDNS PYPL MAR CSX ORLY CRWD ASML
CTAS ABNB MRVL FTNT NXPI PCAR ROP WDAY MNST CPRT ADSK CHTR PAYX AEP KDP ODFL FAST ROST DDOG KHC EA EXC TTD BKR XEL
VRSK CTSH GEHC IDXX LULU CSGP ON CCEP DXCM ZS TEAM MCHP BIIB WBD GFS MDB ILMN DLTR AZN ARM PLTR APP AXON MSTR LIN
DASH SHOP""".split()
LEGACY = """ORCL CIEN VIAV EBAY CHKP NTAP CHRW EXPD EXPE VRSN AKAM LOGI SWKS FLEX SANM ERIC TEVA JBHT HOLX HSIC PTC AMKR
SSNC STX WDC NWSA TSCO ULTA DISH QRVO GRMN TRMB BIDU JD NTES""".split()
ALL = sorted(set(CURRENT + LEGACY))
RULES = ["IBS 0.2/0.7", "Williams %R(2) < -90"]


def ohlc(symbols: list[str], chunk: int = 40, pause: float = 6.0) -> dict[str, pd.DataFrame]:
    """Daily split/dividend-adjusted OHLC from Yahoo, batched + paced, cached in data/prices/ndx_ohlc.pkl."""
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    path = DATA / "prices" / "ndx_ohlc.pkl"
    have = pd.read_pickle(path) if path.exists() else {}
    need = [s for s in symbols if s not in have]
    k, wait = 0, pause
    while k < len(need):
        part = need[k:k + chunk]
        d = yf.download(" ".join(part + ["SPY"]), start="1995-01-01", auto_adjust=True, progress=False,
                        threads=False, group_by="ticker")
        if "SPY" not in d.columns.get_level_values(0) or d["SPY"]["Close"].dropna().empty:
            wait = min(wait * 2, 600); print(f"rate limited, sleeping {wait:.0f}s", flush=True); time.sleep(wait)
            continue
        for s in part:
            x = d[s][["Open", "High", "Low", "Close"]].dropna() if s in d.columns.get_level_values(0) else None
            have[s] = x if x is not None and len(x) > 252 else None
        pd.to_pickle(have, path)
        k += chunk; wait = pause
        print(f"prices {min(k, len(need))}/{len(need)}", flush=True)
        time.sleep(pause)
    return {s: v for s, v in have.items() if s in symbols and v is not None}


def per_stock(o: pd.DataFrame, rf: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Positions (decided at close t) and the stock's next-day return, aligned on decision day t."""
    P = library(o)[RULES]
    nxt = o["Close"].pct_change().shift(-1)
    return P, nxt


def stats(x: pd.Series) -> tuple[float, float]:
    x = x.dropna()
    if len(x) < D * 3:
        return np.nan, np.nan
    return (1 + x).prod() ** (D / len(x)) - 1, x.mean() / x.std() * np.sqrt(D)


def main() -> None:
    d = load()
    rf = d["rf"]
    data = ohlc(ALL)
    print(f"{len(data)} of {len(ALL)} tickers with data")
    pos, nxt = {r: {} for r in RULES}, {}
    for s, o in data.items():
        P, n = per_stock(o, rf)
        nxt[s] = n
        for r in RULES:
            pos[r][s] = P[r]
    N = pd.DataFrame(nxt).sort_index()
    rfa = rf.reindex(N.index).ffill().fillna(0)
    pd.set_option("display.width", 250)

    # ---- 1. stock by stock (unlevered, 0.05%/side, vs the stock's own buy & hold)
    rows = []
    for r in RULES:
        Pr = pd.DataFrame(pos[r]).reindex(N.index)
        strat = Pr * N + (1 - Pr) * rfa.values[:, None] - Pr.diff().abs().fillna(0) * 0.0005
        for lab, (a, b) in [("TRAIN", TRAIN), ("TEST", TEST)]:
            res = []
            for s in N.columns:
                bh_c, bh_s = stats(N[s].loc[a:b])
                st_c, st_s = stats(strat[s].loc[a:b].where(N[s].loc[a:b].notna()))
                if np.isnan(bh_c) or np.isnan(st_c):
                    continue
                inv = Pr[s].loc[a:b].astype(bool) & N[s].loc[a:b].notna()
                res.append({"cagr_x": st_c - bh_c, "sh_x": st_s - bh_s,
                            "edge": N[s].loc[a:b][inv].mean() / N[s].loc[a:b].mean() if N[s].loc[a:b].mean() > 0 else np.nan,
                            "inv": inv.mean() / N[s].loc[a:b].notna().mean(),
                            "invday": N[s].loc[a:b][inv].mean(), "allday": N[s].loc[a:b].mean()})
            x = pd.DataFrame(res)
            rows.append({"rule": r, "period": f"{lab} {a}-{b}", "stocks": len(x),
                         "beat own B&H CAGR": f"{(x.cagr_x > 0).mean():.0%}",
                         "median CAGR diff": f"{x.cagr_x.median():+.1%}",
                         "better Sharpe": f"{(x.sh_x > 0).mean():.0%}",
                         "time invested": f"{x.inv.median():.0%}",
                         "avg return / invested day": f"{x.invday.mean():+.3%}",
                         "avg return / any day": f"{x.allday.mean():+.3%}",
                         "stocks where invested days > avg day": f"{(x.invday > x.allday).mean():.0%}"})
    print("\n### 1. Stock by stock, vs each stock's own buy & hold (costs 0.05%/side)")
    print(pd.DataFrame(rows).set_index(["rule", "period"]).to_string())

    # ---- 2. tradeable portfolio: equal weight across stocks with an active signal
    bh = N.mean(axis=1)                                         # equal-weight buy & hold, daily rebalanced
    out = {"Equal-weight buy & hold (all stocks)": bh}
    for r in RULES:
        Pr = pd.DataFrame(pos[r]).reindex(N.index).where(N.notna()).fillna(0)
        n = Pr.sum(axis=1)
        W = Pr.div(n.replace(0, np.nan), axis=0).fillna(0)
        gross = (W * N.fillna(0)).sum(axis=1) + (n == 0) * rfa
        turn = W.diff().abs().sum(axis=1).fillna(0)
        for c in (0.0, 0.0005, 0.0015):
            out[f"{r}: signal portfolio, {c:.2%}/side"] = gross - turn * c
        out[f"{r}: avg stocks held"] = n
        out[f"{r}: turnover/day"] = turn
    print("\n### 2. Tradeable portfolio: each day equal weight in every stock with an active signal")
    for lab, (a, b) in [("TRAIN", TRAIN), ("TEST", TEST), ("2015-2026", ("2015", "2026"))]:
        t = {}
        for k, v in out.items():
            if "avg stocks" in k or "turnover" in k:
                continue
            x = v.loc[a:b].dropna()
            eq = (1 + x).cumprod()
            t[k] = {"CAGR": f"{eq.iloc[-1] ** (D / len(x)) - 1:.1%}", "Sharpe": f"{x.mean() / x.std() * D ** .5:.2f}",
                    "maxDD": f"{(eq / eq.cummax() - 1).min():.0%}"}
            if k != "Equal-weight buy & hold (all stocks)":
                dd = x - bh.loc[x.index]
                t[k]["t vs B&H"] = f"{dd.mean() / dd.std() * np.sqrt(len(dd)):+.1f}"
        extra = ", ".join(f"{r}: {out[f'{r}: avg stocks held'].loc[a:b].mean():.0f} stocks held, "
                          f"turnover {out[f'{r}: turnover/day'].loc[a:b].mean():.0%}/day" for r in RULES)
        print(f"\n--- {lab} {a}-{b}   ({extra}; stocks available {N.loc[a:b].notna().sum(axis=1).mean():.0f})")
        print(pd.DataFrame(t).T.to_string())
    yr = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in out.items()
                       if "0.15%" in k or k.startswith("Equal")}).loc["1996":]
    print("\nCalendar years (%):\n" + (yr * 100).round(1).to_string())


if __name__ == "__main__":
    main()
