from __future__ import annotations

import numpy as np
import pandas as pd


def summarize(ret: pd.Series, bench: pd.Series, rf: pd.Series, periods_per_year: int = 12) -> dict:
    """CAGR, excess CAGR vs benchmark, volatility, Sharpe, max drawdown, and the share of
    rolling 10-year windows in which the strategy beat the benchmark."""
    d = pd.concat([ret, bench, rf], axis=1).dropna()
    r, b, f = d.iloc[:, 0], d.iloc[:, 1], d.iloc[:, 2]
    yrs = len(r) / periods_per_year
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    bcagr = (1 + b).prod() ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(periods_per_year)
    roll = (np.log1p(r) - np.log1p(b)).rolling(10 * periods_per_year).sum().dropna()
    return {
        "CAGR": f"{cagr:.1%}",
        "vs bench/yr": f"{cagr - bcagr:+.1%}",
        "vol": f"{vol:.1%}",
        "Sharpe": f"{(r - f).mean() * periods_per_year / vol:.2f}",
        "maxDD": f"{(eq / eq.cummax() - 1).min():.0%}",
        "10y windows beating bench": f"{(roll > 0).mean():.0%}" if len(roll) else "n/a",
    }
