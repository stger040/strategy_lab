"""Live signal for the regime-switching system: exactly the backtest code path (stratlab.switching),
fed with Yahoo daily bars. During the session Yahoo's last daily bar is TODAY's partial bar, so running
this ~20 minutes before the close uses the current price as a stand-in for the close.

    python -m paper.signal_live            # print today's target
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

from stratlab.switching import positions, regimes, walk_forward


def _daily(sym: str) -> pd.DataFrame:
    o = yf.download(sym, start="1999-01-01", auto_adjust=True, progress=False, threads=False)
    if isinstance(o.columns, pd.MultiIndex):
        o.columns = o.columns.get_level_values(0)
    return o


def target(symbol: str = "QQQ", leverage: float = 1.25) -> dict:
    o = _daily(symbol)[["Open", "High", "Low", "Close"]].dropna()
    irx = _daily("^IRX")["Close"]
    rf = (irx.ffill() / 100 / 252).shift(1).reindex(o.index).ffill().fillna(0)
    asset = o["Close"].pct_change()
    P, reg = positions(o), regimes(o["Close"])
    _, maps = walk_forward(P, reg, asset, rf)
    y = max(maps)
    strat = maps[y].get(reg.iloc[-1], "hold")
    pos = float(P[strat].iloc[-1])
    return {"date": o.index[-1].date(), "price": float(o["Close"].iloc[-1]), "high": float(o["High"].iloc[-1]),
            "low": float(o["Low"].iloc[-1]), "regime": reg.iloc[-1], "strategy": strat, "position": pos,
            "exposure": pos * leverage, "mapping": maps[y]}


if __name__ == "__main__":
    print(target())
