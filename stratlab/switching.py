"""Regime-switching system: in each regime, trade whichever strategy did best in that regime in the PAST.

    python -m stratlab.switching

Regime at the close of day t (real-time, from regimes.py ideas):
  vol  = 20-day realized vol above its trailing 1-year median ("volatile") or not ("calm")
  trend= close above its 200-day average ("bull") or not ("bear")
Strategies (unlevered, position decided at the close of t, earns day t+1; cash earns T-bills):
  hold     always invested
  trend50  invested while close > 50-day average
  dip      buy after 2 lower closes, sell on the first close above the prior day's high
  ibs      buy when IBS < 0.2, sell when IBS > 0.7   (IBS = (close-low)/(high-low))
  cash     T-bills
Walk-forward: every Jan 1, for each regime, pick the strategy with the highest average next-day return
on past days in that regime (expanding window, >= 8 years of history). Trade that mapping all year.
Costs 0.05% per position change.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import DATA

COST, D, MIN_YEARS = 0.0005, 252, 8
STRATS = ["hold", "trend50", "dip", "ibs", "cash"]


def _stateful(enter: np.ndarray, leave: np.ndarray) -> np.ndarray:
    out = np.zeros(len(enter)); st = 0
    for t in range(len(enter)):
        if st and leave[t]: st = 0
        elif not st and enter[t]: st = 1
        out[t] = st
    return out


def positions(o: pd.DataFrame) -> pd.DataFrame:
    """Position of each strategy at the close of each day (0/1)."""
    h, l, c = o["High"], o["Low"], o["Close"]
    ibs = ((c - l) / (h - l)).replace([np.inf, -np.inf], np.nan).fillna(0.5)
    P = pd.DataFrame(index=c.index)
    P["hold"] = 1.0
    P["trend50"] = (c > c.rolling(50).mean()).astype(float)
    P["dip"] = _stateful(((c < c.shift(1)) & (c.shift(1) < c.shift(2))).values, (c > h.shift(1)).values)
    P["ibs"] = _stateful((ibs < 0.2).values, (ibs > 0.7).values)
    P["cash"] = 0.0
    return P


def regimes(c: pd.Series, use_trend: bool = True) -> pd.Series:
    r = np.log(c).diff()
    v = r.rolling(20).std()
    vol = np.where(v > v.rolling(252).median(), "volatile", "calm")
    lab = pd.Series(vol, index=c.index)
    if use_trend:
        lab = np.where(c > c.rolling(200).mean(), "bull ", "bear ") + lab
        lab = pd.Series(lab, index=c.index)
    return lab.where(c.rolling(252).count() >= 252)


def run(P: pd.DataFrame, choice: pd.Series, asset: pd.Series, rf: pd.Series) -> pd.Series:
    """choice[t] = strategy name used at close t. Returns daily returns (earned on t+1), net of costs."""
    pos = pd.Series([P.at[t, s] if isinstance(s, str) else np.nan for t, s in choice.items()], index=choice.index)
    pos = pos.shift(1)
    out = pos * asset + (1 - pos) * rf - pos.diff().abs().fillna(0) * COST
    return out.dropna()


def walk_forward(P, reg, asset, rf, by_regime=True, hindsight=False):
    """Returns (daily returns, mapping table {year: {regime: strategy}})."""
    nxt = pd.DataFrame({s: P[s].shift(1) * asset + (1 - P[s].shift(1)) * rf for s in STRATS})  # earned on t
    nxt = nxt.shift(-1)                                       # attribute to the decision day t
    df = nxt.assign(reg=reg if by_regime else "all").dropna()
    years = sorted(set(df.index.year))
    first = years[0] + MIN_YEARS
    choice = pd.Series(np.nan, index=P.index, dtype=object)
    maps = {}
    for y in range(first, years[-1] + 1):
        hist = df if hindsight else df[df.index.year < y]
        best = hist.groupby("reg")[STRATS].mean().idxmax(axis=1).to_dict()
        maps[y] = best
        days = df.index[df.index.year == y]
        lab = (reg if by_regime else pd.Series("all", index=P.index)).reindex(days)
        choice.loc[days] = lab.map(best).fillna("hold").values
    return run(P, choice.dropna(), asset, rf), maps


def stats(x: pd.Series, bench: pd.Series) -> dict:
    b = bench.reindex(x.index)
    cg = lambda s: (1 + s).prod() ** (D / len(s)) - 1
    eq = (1 + x).cumprod()
    yx, yb = (1 + x).groupby(x.index.year).prod(), (1 + b).groupby(b.index.year).prod()
    return {"CAGR": f"{cg(x):.1%}", "buy&hold": f"{cg(b):.1%}", "vs B&H": f"{cg(x) - cg(b):+.1%}",
            "vol": f"{x.std() * D ** .5:.0%}", "Sharpe": f"{(x.mean() / x.std()) * D ** .5:.2f}",
            "maxDD": f"{(eq / eq.cummax() - 1).min():.0%}", "yrs beat B&H": f"{(yx > yb).mean():.0%}"}


def load_assets():
    from .replicate import load
    d = load(); raw = d["raw"]
    rf = d["rf"]
    A = {"S&P 500": (raw["^GSPC"], d["sp"]), "Nasdaq-100": (raw["^NDX"], d["nas"])}
    for s in ["AAPL", "MSFT", "JPM", "XOM", "NVDA"]:
        A[s] = (raw[s], raw[s]["Close"].pct_change())
    return A, rf


def main() -> None:
    A, rf = load_assets()
    pd.set_option("display.width", 250)
    summary, maps_out = {}, {}
    for name, (o, asset) in A.items():
        o = o.dropna(); asset = asset.reindex(o.index); r_ = rf.reindex(o.index).fillna(0)
        P = positions(o)
        sysA, mA = walk_forward(P, regimes(o["Close"]), asset, r_)
        sysV, _ = walk_forward(P, regimes(o["Close"], use_trend=False), asset, r_)
        best1, m1 = walk_forward(P, regimes(o["Close"]), asset, r_, by_regime=False)
        cheat, mC = walk_forward(P, regimes(o["Close"]), asset, r_, hindsight=True)
        start = sysA.index[0]
        rows = {"Regime switching: vol x trend (4 regimes)": sysA,
                "Regime switching: vol only (2 regimes)": sysV,
                "Best single strategy (walk-forward, no regimes)": best1,
                "[hindsight cheat] regime switching": cheat}
        fixed = {s: run(P, pd.Series(s, index=P.index), asset, r_).loc[start:] for s in STRATS[:-1]}
        for s, x in fixed.items():
            rows[f"fixed: {s}"] = x
        bench = asset.loc[start:].dropna()
        summary[name] = {k: stats(v.loc[start:].dropna(), bench) for k, v in rows.items()}
        maps_out[name] = (mA, mC)
        print(f"\n### {name}: evaluated {start:%Y}-2026 (strategies picked each year from past data only)")
        print(pd.DataFrame(summary[name]).T.to_string())
    # Show what the system actually chose over time, for the two indices
    for name in ["S&P 500", "Nasdaq-100"]:
        mA, mC = maps_out[name]
        t = pd.DataFrame(mA).T
        print(f"\n{name}: strategy chosen per regime at the start of each year (walk-forward)")
        print(t.iloc[::3].to_string())
        print("hindsight cheat mapping:", mC[max(mC)])
    rows = []
    for name, s in summary.items():
        a = s["Regime switching: vol x trend (4 regimes)"]; v = s["Regime switching: vol only (2 regimes)"]
        b = s["Best single strategy (walk-forward, no regimes)"]
        rows.append({"asset": name, "B&H CAGR": a["buy&hold"], "4-regime": a["vs B&H"], "4-regime Sharpe": a["Sharpe"],
                     "vol-only": v["vs B&H"], "best single": b["vs B&H"], "B&H Sharpe": s["fixed: hold"]["Sharpe"],
                     "4-regime maxDD": a["maxDD"], "B&H maxDD": s["fixed: hold"]["maxDD"]})
    print("\n### Summary: excess CAGR vs buy & hold (walk-forward)\n" + pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()


def today(symbol: str = "QQQ", leverage: float = 1.25) -> None:
    """Paper-trading signal: refresh prices, show today's regime, this year's walk-forward mapping and the
    target exposure for the next session.  python -c "from stratlab.switching import today; today()" """
    import yfinance as yf
    from .replicate import load
    d = load()
    o = yf.download(symbol, start="1999-01-01", auto_adjust=True, progress=False)
    o.columns = o.columns.get_level_values(0)
    asset, rf = o["Close"].pct_change(), d["rf"].reindex(o.index).ffill().fillna(0)
    P, reg = positions(o), regimes(o["Close"])
    _, maps = walk_forward(P, reg, asset, rf)
    y = max(maps)
    strat = maps[y].get(reg.iloc[-1], "hold")
    pos = P[strat].iloc[-1]
    print(f"{symbol} close {o.index[-1]:%Y-%m-%d}: regime = {reg.iloc[-1]} -> strategy '{strat}' -> "
          f"position {pos:.0f} x leverage {leverage} = target exposure {pos * leverage:.2f}x")
    print(f"{y} mapping (learned from past data only): {maps[y]}")
