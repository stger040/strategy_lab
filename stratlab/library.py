"""A TradingView-style strategy library on the S&P 500, scored overall and regime by regime.

    python -m stratlab.library            # S&P 500 (signals on ^GSPC, returns = VFINX incl. dividends)
    python -m stratlab.library nasdaq     # Nasdaq-100 (signals on ^NDX/QQQ, returns = QQQ/NDX)

Every strategy decides its position (0..1, long or cash) at the close of day t from data up to t and
earns day t+1; cash earns T-bills; costs 0.05% per side on every change in position.
Regime at close t (same definition as switching.py): 20-day vol above/below its 1-year median ("volatile"/
"calm") x close above/below its 200-day average ("bull"/"bear").

Scoring
  1. whole-period table: CAGR, Sharpe, max drawdown, time invested - TRAIN 1985-2005 and TEST 2006-2026
  2. per regime: annualised return of each strategy on days that follow a close in that regime, minus buy &
     hold on the same days, with t-stat.  "Persistent" = beat buy & hold in that regime in BOTH periods.
  3. regime switching with the whole library: (a) walk-forward (each Jan 1 pick, per regime, the strategy
     with the highest past average return in that regime); (b) the PRIOR map below, fixed from the literature before
     running anything (no data mining).
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from .replicate import load
from .switching import _stateful, regimes

COST, D = 0.0005, 252
TRAIN, TEST = ("1985", "2005"), ("2006", "2026")

# Written down BEFORE the first run (literature: trend-following is a crash/bear-market hedge; short-term
# mean reversion is strongest when volatility is high; in calm bull markets nothing beats being invested).
PRIOR = {"bull calm": "buy & hold", "bull volatile": "RSI(2)<10, exit >SMA5",
         "bear calm": "SMA200 trend", "bear volatile": "RSI(2)<10, exit >SMA5"}


# ---------------- indicators ----------------------------------------------------------------------
def rsi(c: pd.Series, n: int) -> pd.Series:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def atr(o: pd.DataFrame, n: int) -> pd.Series:
    h, l, c = o["High"], o["Low"], o["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def st(enter, leave) -> np.ndarray:
    return _stateful(np.asarray(enter, bool), np.asarray(leave, bool))


def supertrend(o: pd.DataFrame, n: int = 10, m: float = 3.0) -> np.ndarray:
    h, l, c = o["High"].values, o["Low"].values, o["Close"].values
    a = atr(o, n).values
    mid = (h + l) / 2
    ub, lb = mid + m * a, mid - m * a
    fu, fl, trend = ub.copy(), lb.copy(), np.ones(len(c))
    for t in range(1, len(c)):
        fu[t] = ub[t] if (ub[t] < fu[t - 1] or c[t - 1] > fu[t - 1]) else fu[t - 1]
        fl[t] = lb[t] if (lb[t] > fl[t - 1] or c[t - 1] < fl[t - 1]) else fl[t - 1]
        trend[t] = 1 if c[t] > fu[t - 1] else 0 if c[t] < fl[t - 1] else trend[t - 1]
    return trend


# ---------------- the library ---------------------------------------------------------------------
def library(o: pd.DataFrame) -> pd.DataFrame:
    h, l, c = o["High"], o["Low"], o["Close"]
    sma = lambda n: c.rolling(n).mean()
    ema = lambda n: c.ewm(span=n, adjust=False).mean()
    r2, r14 = rsi(c, 2), rsi(c, 14)
    ibs = ((c - l) / (h - l)).replace([np.inf, -np.inf], np.nan).fillna(0.5)
    bb_mid, bb_sd = sma(20), c.rolling(20).std()
    vol20 = np.log(c).diff().rolling(20).std() * np.sqrt(D)
    macd = ema(12) - ema(26)
    month = pd.Series(c.index.month, index=c.index)
    last_day = month != month.shift(-1)                  # last trading day of the month (calendar is known)
    nth = c.groupby([c.index.year, c.index.month]).cumcount()
    P = {
        # --- always / never
        "buy & hold": 1.0,
        # --- trend following
        "SMA200 trend": (c > sma(200)),
        "Golden cross 50/200": (sma(50) > sma(200)),
        "EMA 12/26 cross": (ema(12) > ema(26)),
        "MACD > signal": (macd > macd.ewm(span=9, adjust=False).mean()),
        "Donchian 55/20 (Turtle)": st(c >= h.rolling(55).max(), c <= l.rolling(20).min()),
        "12-month momentum": (c > c.shift(252)),
        "Supertrend 10/3": supertrend(o),
        "Keltner breakout": st(c > ema(20) + 2 * atr(o, 10), c < ema(20)),
        # --- mean reversion (short term)
        "RSI(2)<10, exit >SMA5": st(r2 < 10, c > sma(5)),
        "RSI(2)<10 above SMA200": st((r2 < 10) & (c > sma(200)), c > sma(5)),
        "RSI(14) 30/70": st(r14 < 30, r14 > 70),
        "Bollinger lower band -> mid": st(c < bb_mid - 2 * bb_sd, c > bb_mid),
        "IBS 0.2/0.7": st(ibs < 0.2, ibs > 0.7),
        "Double 7s above SMA200": st((c <= c.rolling(7).min()) & (c > sma(200)), c >= c.rolling(7).max()),
        "3 down days, exit up day": st((c < c.shift()) & (c.shift() < c.shift(2)) & (c.shift(2) < c.shift(3)),
                                       c > c.shift()),
        "Williams %R(2) < -90": st((h.rolling(2).max() - c) / (h.rolling(2).max() - l.rolling(2).min())
                                   .replace(0, np.nan) > 0.9, c > h.shift()),
        # --- risk / volatility rules
        "Vol target 15%": (0.15 / vol20).clip(upper=1.0),
        "Low-vol only (20d vol < 1y median)": (vol20 < vol20.rolling(252).median()),
        # --- calendar
        "Turn of month (last day + 3)": (last_day | (nth <= 2)),
    }
    out = pd.DataFrame({k: (v.astype(float) if isinstance(v, pd.Series) else
                            pd.Series(v, index=c.index, dtype=float)) for k, v in P.items()}, index=c.index)
    return out.fillna(0.0)


# ---------------- evaluation ----------------------------------------------------------------------
def run(pos: pd.Series, asset: pd.Series, rf: pd.Series) -> pd.Series:
    p = pos.shift(1)
    return (p * asset + (1 - p) * rf - p.diff().abs().fillna(0) * COST).dropna()


def stats(x: pd.Series, inv: pd.Series) -> dict:
    eq = (1 + x).cumprod()
    return {"CAGR": f"{eq.iloc[-1] ** (D / len(x)) - 1:.1%}", "Sharpe": f"{x.mean() / x.std() * D ** .5:.2f}",
            "maxDD": f"{(eq / eq.cummax() - 1).min():.0%}", "invested": f"{inv.reindex(x.index).mean():.0%}"}


def by_regime(R: pd.DataFrame, reg_next: pd.Series, a: str, b: str) -> pd.DataFrame:
    """Annualised mean return minus buy & hold on days following a close in each regime, plus t-stat."""
    rows = {}
    Rp, g = R.loc[a:b], reg_next.loc[a:b]
    for k in R.columns:
        diff = Rp[k] - Rp["buy & hold"]
        for rg, d in diff.groupby(g):
            n = len(d)
            rows.setdefault(k, {})[rg] = (d.mean() * D, d.mean() / d.std() * np.sqrt(n) if d.std() > 0 else 0)
    return rows


def walk_forward(R: pd.DataFrame, reg_next: pd.Series, start: int, min_years: int = 8) -> tuple[pd.Series, dict]:
    df = R.assign(reg=reg_next).dropna()
    out, maps = [], {}
    first = max(start, df.index[0].year + min_years)
    for y in range(first, df.index[-1].year + 1):
        hist = df[df.index.year < y]
        sh = hist.groupby("reg")[list(R.columns)].mean()       # highest past average return (Sharpe would pick cash)
        best = sh.idxmax(axis=1).to_dict()
        maps[y] = best
        cur = df[df.index.year == y]
        out.append(pd.Series([cur.at[t, best.get(rg, "buy & hold")] for t, rg in cur["reg"].items()],
                             index=cur.index))
    return pd.concat(out), maps


def main(which: str = "sp") -> None:
    d = load()
    raw = d["raw"]
    if which == "nasdaq":
        o, asset, name = raw["^NDX"].dropna(), d["nas"], "Nasdaq-100"
    else:
        o, asset, name = raw["^GSPC"].dropna(), d["sp"], "S&P 500"
    asset = asset.reindex(o.index)
    rf = d["rf"].reindex(o.index).fillna(0)
    P = library(o)
    R = pd.DataFrame({k: run(P[k], asset, rf) for k in P.columns}).loc["1985":]
    R = R.dropna()
    reg = regimes(o["Close"])
    reg_next = reg.shift(1).reindex(R.index)          # regime at the decision close that set day t's position
    R = R[reg_next.notna()]; reg_next = reg_next.dropna()
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)

    print(f"\n######## {name}: {len(P.columns)} strategies, long or cash, costs 0.05%/side ########")
    for lab, (a, b) in [("TRAIN", TRAIN), ("TEST", TEST)]:
        t = pd.DataFrame({k: stats(R[k].loc[a:b], P[k]) for k in R.columns}).T
        print(f"\n--- {lab} {a}-{b}: whole period\n" + t.to_string())

    tr, te = by_regime(R, reg_next, *TRAIN), by_regime(R, reg_next, *TEST)
    regs = ["bull calm", "bull volatile", "bear calm", "bear volatile"]
    share = reg_next.loc[TEST[0]:].value_counts(normalize=True)
    bh = {p: R["buy & hold"].loc[a:b].groupby(reg_next.loc[a:b]).mean() * D for p, (a, b) in [("tr", TRAIN), ("te", TEST)]}
    print("\n--- Buy & hold annualised return by regime: TRAIN "
          + ", ".join(f"{r} {bh['tr'][r]:+.0%}" for r in regs) + " | TEST "
          + ", ".join(f"{r} {bh['te'][r]:+.0%}" for r in regs))
    print("    share of days 2006-2026: " + ", ".join(f"{r} {share[r]:.0%}" for r in regs))
    print("\n--- Excess return vs buy & hold BY REGIME (annualised, t-stat), TRAIN -> TEST   [* = beat in both]")
    rows = {}
    for k in R.columns:
        if k == "buy & hold":
            continue
        rows[k] = {}
        for rg in regs:
            (m1, t1), (m2, t2) = tr[k][rg], te[k][rg]
            flag = "*" if (m1 > 0 and m2 > 0) else " "
            rows[k][rg] = f"{m1:+5.0%} ({t1:+.1f}) -> {m2:+5.0%} ({t2:+.1f}){flag}"
    print(pd.DataFrame(rows).T.to_string())

    # ---- regime switching with the whole library
    wf, maps = walk_forward(R, reg_next, 1993)
    prior = pd.Series([R.at[t, PRIOR[rg]] for t, rg in reg_next.items()], index=R.index)
    S = {"buy & hold": R["buy & hold"], "walk-forward switching (20 strategies)": wf,
         "PRIOR map (fixed from literature)": prior}
    inv = pd.Series(1.0, index=R.index)
    for lab, (a, b) in [("TRAIN 1993-2005", ("1993", TRAIN[1])), ("TEST", TEST)]:
        t = pd.DataFrame({k: stats(v.loc[a:b], inv) for k, v in S.items()}).T.drop(columns="invested")
        print(f"\n--- Regime switching, {lab}\n" + t.to_string())
    for lab, (a, b) in [("TEST", TEST)]:
        for k in ["walk-forward switching (20 strategies)", "PRIOR map (fixed from literature)"]:
            dd = (S[k] - S["buy & hold"]).loc[a:b]
            print(f"  t-stat of daily excess vs buy & hold, {k}: {dd.mean() / dd.std() * np.sqrt(len(dd)):+.2f}")
    print("\nWalk-forward picks (every 4th year):")
    print(pd.DataFrame(maps).T.iloc[::4].to_string())
    print("PRIOR:", PRIOR)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "sp")
