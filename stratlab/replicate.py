"""Replications of return claims found in public GitHub repos (Dec 2026 sweep).

    python -m stratlab.replicate

Every strategy acts on information available at the time (signal on bar t -> position from bar t+1,
or at t's close only where the original rule says so). Costs: 0.05% per side on every switch.
Leveraged ETFs are simulated back to the 1980s/90s as L x daily index return - (L-1) x T-bill - expense,
and checked against the real TQQQ/UPRO/TMF since 2010.

Sources (claims as stated in each README):
  LRS 200-day SMA on TQQQ  whiplash9102/Long-run-signal-LRS-strategy ("~33% CAGR")   [Gayed & Bilello 2016]
  IBS mean reversion TQQQ  CazSyd/IBS-Strategy ("31.3% CAGR" extended TQQQ)          [Reddit 2025]
  Tuesday/Wednesday TQQQ   Ryan-Kung/Tuesday-TQQQ-Trading-Strategy ("~30% since 2000")
  GEM dual momentum        alexjansenhome/GEM                                         [Antonacci 2014]
  VAA-G4                   sk1nny1egend/vigilant-asset-allocation                    [Keller 2017]
  55/45 UPRO/TMF           brandonros/hedgefundies-adventure                         [Bogleheads 2019]
  QQQ 250/50 SMA -> TQQQ   japan733/QQQ_SPY_Trading_Bot
  Sell in May              Backtesting-lab/sell-in-may-backtest (control; no claim)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import DATA

COST = 0.0005
D = 252


def load() -> dict:
    raw = pd.read_pickle(DATA / "prices" / "ohlc.pkl")
    c = pd.DataFrame({k: v["Close"] for k, v in raw.items()}).sort_index()
    rf = (c["^IRX"].ffill() / 100 / D).shift(1).fillna(0)                 # yesterday's T-bill yield, daily
    r = c.pct_change(fill_method=None)
    nas = r["^NDX"].where(r.index < r["QQQ"].first_valid_index(), r["QQQ"])  # NDX price before QQQ, QQQ after
    sp = r["VFINX"]
    bond = r["VUSTX"]
    lev = lambda x, L, er: L * x - (L - 1) * rf - er / D
    return dict(raw=raw, c=c, r=r, rf=rf, sp=sp, nas=nas, bond=bond,
                tqqq=lev(nas, 3, 0.0095), upro=lev(sp, 3, 0.0091), tmf=lev(bond, 3, 0.0100),
                nas_px=c["^NDX"].where(c.index < c["QQQ"].first_valid_index(), np.nan).pipe(
                    lambda s: s.combine_first(c["QQQ"] * (c["^NDX"] / c["QQQ"]).dropna().iloc[0])))


def run(pos: pd.Series, asset: pd.Series, rf: pd.Series, cash: pd.Series | None = None) -> pd.Series:
    """pos in [0,1] held during the day (already lagged). Remainder earns T-bills (or `cash`)."""
    cash = rf if cash is None else cash
    pos = pos.reindex(asset.index).fillna(0)
    return (pos * asset + (1 - pos) * cash - pos.diff().abs().fillna(0) * COST).dropna()


def stats(x: pd.Series, bench: pd.Series, rf: pd.Series) -> dict:
    x = x.dropna()
    b = bench.reindex(x.index).fillna(0)
    yrs = len(x) / D
    cagr = (1 + x).prod() ** (1 / yrs) - 1
    bc = (1 + b).prod() ** (1 / yrs) - 1
    eq = (1 + x).cumprod()
    ex = x - rf.reindex(x.index).fillna(0)
    yr = (1 + x).groupby(x.index.year).prod() - 1
    return {"from": f"{x.index[0]:%Y}", "CAGR": f"{cagr:.1%}", "SPY": f"{bc:.1%}", "vs SPY": f"{cagr - bc:+.1%}",
            "vol": f"{x.std() * D ** .5:.0%}", "Sharpe": f"{ex.mean() / ex.std() * D ** .5:.2f}",
            "maxDD": f"{(eq / eq.cummax() - 1).min():.0%}", "worst yr": f"{yr.min():.0%}"}


# ---------- strategies -------------------------------------------------------------------------

def lrs(d, sig_px, asset, n=200):
    """Hold `asset` the day after sig_px closes above its n-day SMA, else T-bills."""
    on = (sig_px > sig_px.rolling(n).mean()).astype(float).shift(1)
    return run(on, asset, d["rf"])


def ibs(d, ohlc: pd.DataFrame, L: float = 3.0, er: float = 0.0095, entry=0.13, exit_=0.5):
    """Buy at next open when yesterday's IBS < entry; sell at next open when yesterday's IBS > exit.
    Returns are split into overnight (close->open) and intraday (open->close) legs, levered L x."""
    o, h, l, c = (ohlc[k] for k in ["Open", "High", "Low", "Close"])
    ibs_ = ((c - l) / (h - l)).replace([np.inf, -np.inf], np.nan)
    on_night = (c.shift(1) * 0 + o) / c.shift(1) - 1          # prev close -> today open
    intraday = c / o - 1
    rf = d["rf"].reindex(c.index).fillna(0)
    held = np.zeros(len(c)); state = 0
    sig = ibs_.values
    for t in range(1, len(c)):                               # state during day t, decided at t's open
        if state == 0 and sig[t - 1] < entry: state = 1
        elif state == 1 and sig[t - 1] > exit_: state = 0
        held[t] = state
    held = pd.Series(held, index=c.index)
    prev = held.shift(1).fillna(0)
    # overnight leg belongs to yesterday's holding, intraday leg to today's
    ret = (prev * L * on_night.fillna(0) + held * L * intraday.fillna(0)
           - (held.astype(bool) | prev.astype(bool)) * ((L - 1) * rf + er / D)
           + (1 - np.maximum(held, prev)) * rf
           - held.diff().abs().fillna(0) * COST)
    return ret.dropna()


def tuesday(d, ohlc: pd.DataFrame, asset: pd.Series):
    """Buy at the close on Tue/Wed after two consecutively lower closes; sell at the close when
    the day closes above the previous day's high. Held position earns `asset` from the next day."""
    h, c = ohlc["High"], ohlc["Close"]
    buy = (c.index.dayofweek.isin([1, 2])) & (c < c.shift(1)) & (c.shift(1) < c.shift(2))
    sell = c > h.shift(1)
    held = np.zeros(len(c)); state = 0
    b, s = buy.values, sell.values
    for t in range(len(c)):
        if state == 1 and s[t]: state = 0
        elif state == 0 and b[t]: state = 1
        held[t] = state
    pos = pd.Series(held, index=c.index).shift(1)
    return run(pos, asset.reindex(c.index), d["rf"].reindex(c.index))


def monthly_rotation(d, choose, tickers, start):
    """Pick one ticker each month-end with `choose(monthly_prices_up_to_t)`; hold it next month."""
    c = d["c"][tickers + ["BIL"]].loc[start:]
    m = c.resample("ME").last()
    picks = {}
    for i in range(12, len(m)):
        picks[m.index[i]] = choose(m.iloc[: i + 1], d)
    pick = pd.Series(picks)
    daily_pick = pick.reindex(c.index, method="ffill").shift(1)          # trade the first day after month end
    r = d["r"][tickers].reindex(c.index)
    out = pd.Series(np.nan, index=c.index)
    for t in tickers:
        mask = daily_pick == t
        out[mask] = r.loc[mask, t]
    switch = (daily_pick != daily_pick.shift(1)) & daily_pick.notna()
    return (out - switch * 2 * COST).dropna()


def gem(m, d):
    r12 = m.iloc[-1] / m.iloc[-13] - 1
    tb = (1 + d["rf"]).loc[m.index[-13]:m.index[-1]].prod() - 1
    if r12["SPY"] > tb:
        return "SPY" if r12["SPY"] >= r12["EFA"] else "EFA"
    return "AGG"


def vaa_g4(m, d):
    p = m.iloc[-1]
    s = 12 * (p / m.iloc[-2] - 1) + 4 * (p / m.iloc[-4] - 1) + 2 * (p / m.iloc[-7] - 1) + (p / m.iloc[-13] - 1)
    off, dfn = ["SPY", "EFA", "EEM", "AGG"], ["LQD", "IEF", "SHY"]
    return s[off].idxmax() if (s[off] > 0).all() else s[dfn].idxmax()


def hfea(d, a, b, wa=0.55, every="QE"):
    x = pd.concat([a, b], axis=1).dropna()
    x.columns = ["a", "b"]
    w = pd.DataFrame(index=x.index, columns=["a", "b"], dtype=float)
    reb = x.index.isin(x.resample(every).last().index)
    va, vb, out = wa, 1 - wa, []
    for t, (ra, rb) in enumerate(x.values):
        va, vb = va * (1 + ra), vb * (1 + rb)
        tot = va + vb
        out.append(tot)
        if reb[t]:
            cost = (abs(va - wa * tot) + abs(vb - (1 - wa) * tot)) * COST
            tot -= cost
            va, vb = wa * tot, (1 - wa) * tot
    eq = pd.Series(out, index=x.index)
    return eq.pct_change().fillna(eq.iloc[0] - 1)


def sell_in_may(d):
    on = pd.Series(d["sp"].index.month.isin([11, 12, 1, 2, 3, 4]).astype(float), index=d["sp"].index)
    return run(on.shift(1), d["sp"], d["rf"])


def traffic_light(d, sig_px, asset):
    """japan733: below 250-SMA -> cash; else long `asset` (inverse leg omitted: it loses in back-tests)."""
    on = (sig_px > sig_px.rolling(250).mean()).astype(float).shift(1)
    return run(on, asset, d["rf"])


def main() -> None:
    d = load()
    raw, rf, sp = d["raw"], d["rf"], d["sp"]

    # 1) check the leveraged simulation against the real ETFs
    print("Simulated vs real leveraged ETFs (CAGR, overlapping period):")
    for name, sim in [("TQQQ", d["tqqq"]), ("UPRO", d["upro"]), ("TMF", d["tmf"])]:
        real = d["r"][name].dropna()
        s = sim.reindex(real.index).dropna(); real = real.reindex(s.index)
        cg = lambda x: (1 + x).prod() ** (D / len(x)) - 1
        print(f"  {name}: real {cg(real):.1%}  simulated {cg(s):.1%}  daily corr {real.corr(s):.3f}")

    S = {
        "SPY buy & hold": sp.dropna(),
        "QQQ (Nasdaq-100) buy & hold": d["nas"].dropna(),
        "TQQQ (3x Nasdaq) buy & hold": d["tqqq"].dropna(),
        "LRS: TQQQ above 200d SMA else cash": lrs(d, d["nas_px"], d["tqqq"]),
        "LRS: UPRO above 200d SMA else cash": lrs(d, d["c"]["^GSPC"], d["upro"]),
        "Traffic light: TQQQ above 250d SMA": traffic_light(d, d["nas_px"], d["tqqq"]),
        "IBS: real TQQQ OHLC": ibs(d, raw["TQQQ"], L=1.0, er=0.0),
        "IBS: QQQ OHLC x3 (simulated TQQQ)": ibs(d, raw["QQQ"]),
        "IBS: SPY OHLC x1 (no leverage)": ibs(d, raw["SPY"], L=1.0, er=0.0),
        "Tuesday rule on TQQQ (QQQ signal)": tuesday(d, raw["QQQ"], d["tqqq"]),
        "GEM dual momentum": monthly_rotation(d, gem, ["SPY", "EFA", "AGG"], "2003-09-29"),
        "VAA-G4": monthly_rotation(d, vaa_g4, ["SPY", "EFA", "EEM", "AGG", "LQD", "IEF", "SHY"], "2003-09-29"),
        "HFEA 55/45 UPRO/TMF (simulated)": hfea(d, d["upro"], d["tmf"]),
        "Sell in May (Nov-Apr SPY, else T-bills)": sell_in_may(d),
    }
    for label, a, b in [("Full history", None, None), ("2010-now (real leveraged ETFs exist)", "2010", None),
                        ("2018-now (after most of these were published)", "2018", None)]:
        tab = {k: stats(v.loc[a:b], sp, rf) for k, v in S.items() if len(v.loc[a:b]) > D}
        print(f"\n### {label}\n" + pd.DataFrame(tab).T.to_string())

    yr = pd.DataFrame({k: (1 + v).groupby(v.index.year).prod() - 1 for k, v in S.items()})
    keep = ["SPY buy & hold", "TQQQ (3x Nasdaq) buy & hold", "LRS: TQQQ above 200d SMA else cash",
            "IBS: real TQQQ OHLC", "Tuesday rule on TQQQ (QQQ signal)", "HFEA 55/45 UPRO/TMF (simulated)"]
    print("\nCalendar-year returns (%), 2000+:\n" + (yr.loc[2000:, keep] * 100).round(0).to_string())
    out = DATA / "results"; out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(S).to_pickle(out / "replicate_returns.pkl")


if __name__ == "__main__":
    main()
