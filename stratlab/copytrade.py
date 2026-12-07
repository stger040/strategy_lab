"""Walk-forward test of "copy the top-N members of Congress".

    python -m stratlab.copytrade NVDA MSFT AAPL ...   [--top 3 --min-trades 8 --hold 6m]

Each January we rank members ONLY on trades whose outcome was already known (trade date at
least 12 months earlier), pick the top N by average 12-month edge vs SPY, then copy their
trades disclosed during that year, entering on the FILING date (the earliest a follower
could act). This is the honest version of "follow the best performers": no hindsight.
"""
from __future__ import annotations

import argparse

import pandas as pd

from .congress import score


def walk_forward(df: pd.DataFrame, top: int, min_trades: int, hold: str) -> pd.DataFrame:
    col = f"copy_{hold}"
    rows = []
    for y in range(2018, pd.Timestamp.today().year + 1):
        start = pd.Timestamp(f"{y}-01-01")
        known = df[df.trade_date < start - pd.DateOffset(years=1)]          # outcomes fully observed
        stats = known.groupby("member")["trade_12m"].agg(["mean", "count"])
        stats = stats[stats["count"] >= min_trades].sort_values("mean", ascending=False)
        if len(stats) < 2 * top:
            continue
        leaders, laggards = list(stats.index[:top]), list(stats.index[-top:])
        yr = df[(df.filed_date >= start) & (df.filed_date < start + pd.DateOffset(years=1))].dropna(subset=[col])
        f = lambda who: yr[yr.member.isin(who)][col]
        rows.append({"year": y, "leaders (ranked on past data)": ", ".join(leaders),
                     "leaders' trades": len(f(leaders)), "copy leaders": f(leaders).mean(),
                     "copy everyone": yr[col].mean(), "copy laggards": f(laggards).mean()})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("symbols", nargs="+")
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--min-trades", type=int, default=8)
    ap.add_argument("--hold", default="6m", choices=["3m", "6m", "12m"])
    a = ap.parse_args()
    df = score([s.upper() for s in a.symbols])
    out = walk_forward(df, a.top, a.min_trades, a.hold)
    pd.set_option("display.max_colwidth", 70, "display.width", 250)
    fmt = out.copy()
    for c in ["copy leaders", "copy everyone", "copy laggards"]:
        fmt[c] = fmt[c].map(lambda v: f"{v*100:+.1f}%" if pd.notna(v) else "n/a")
    print(f"Avg edge vs SPY per copied trade, {a.hold} after the FILING date "
          f"({len(df)} trades, {df.symbol.nunique()} stocks)\n" + fmt.to_string(index=False))
    w = lambda c: (out[c] * out["leaders' trades"]).sum() / out["leaders' trades"].sum()
    print(f"\nAll years: copy leaders {out['copy leaders'].mean()*100:+.1f}%/trade (yearly avg) | "
          f"copy everyone {out['copy everyone'].mean()*100:+.1f}% | copy laggards {out['copy laggards'].mean()*100:+.1f}%")
    print(f"Leaders beat 'copy everyone' in {(out['copy leaders'] > out['copy everyone']).sum()} of {len(out)} years")
