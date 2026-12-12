"""Do news-based signals beat buying and holding the S&P 500?

    python -m stratlab.news

News data with decades of history (free headline APIs only cover recent months or are paywalled):
  1. SF Fed Daily News Sentiment Index (Shapiro, Sudhof & Wilson): tone of economic articles in 24 US
     newspapers, 1980-today.  NOTE: the model's newspaper effects are re-estimated on the full sample and
     the series is published ~1 week late, so it is tested with a 1-day lag (as if you scored the papers
     yourself) and a 5-day lag (as published).
  2. Daily Economic Policy Uncertainty index (Baker, Bloom & Davis; FRED USEPUINDXD): share of newspaper
     articles about economic policy uncertainty, 1985-today, 1-day lag.
  3. Scheduled news: FOMC announcement days (federalreserve.gov, 1994+; dates are announced in advance,
     so holding the day before is legitimate) and jobs-report Fridays (first Friday of the month).
Same rules as stratlab.library: long or cash, signal at close t, earn day t+1, cash at T-bills,
0.05% per side; TRAIN 1985-2005 vs TEST 2006-2026; per-regime excess vs buy & hold.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
import requests

from .data import DATA, fred
from .library import TEST, TRAIN, by_regime, run, stats
from .replicate import load
from .switching import _stateful, regimes

UA = {"User-Agent": "Mozilla/5.0 (strategy-lab research)"}
D = 252
MONTHS = {m: i + 1 for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                          "August", "September", "October", "November", "December"])}


# ---------------- data ----------------------------------------------------------------------------
def sentiment() -> pd.Series:
    p = DATA / "news" / "news_sentiment_data.xlsx"
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(requests.get("https://www.frbsf.org/wp-content/uploads/news_sentiment_data.xlsx",
                                   headers=UA, timeout=60).content)
    d = pd.read_excel(p, "Data")
    return d.set_index("date")["News Sentiment"].astype(float)


def fomc_dates() -> pd.DatetimeIndex:
    """Announcement (last) day of every SCHEDULED FOMC meeting, 1994+ (unscheduled calls excluded)."""
    p = DATA / "news" / "fomc.csv"
    if p.exists():
        return pd.DatetimeIndex(pd.read_csv(p, parse_dates=["date"])["date"])
    out = []
    for y in range(1994, 2021):
        h = requests.get(f"https://www.federalreserve.gov/monetarypolicy/fomchistorical{y}.htm",
                         headers=UA, timeout=60).text
        for title in re.findall(r"<h5[^>]*>([^<]*Meeting[^<]*)</h5>", h):
            m = re.match(r"\s*(?:\w+ \d+-)?(\w+) (?:\d+-)?(\d+) Meeting", title)
            if m and m.group(1) in MONTHS:
                out.append(pd.Timestamp(y, MONTHS[m.group(1)], int(m.group(2))))
    h = requests.get("https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm", headers=UA, timeout=60).text
    heads = [(mm.start(), int(mm.group(1))) for mm in re.finditer(r"(\d{4}) FOMC Meetings", h)]
    for mm in re.finditer(r'fomc-meeting__month[^>]*>(?:<strong>)?([A-Za-z/]+).*?fomc-meeting__date[^>]*>([^<]*)<',
                          h, re.S):
        year = max((y for pos, y in heads if pos < mm.start()), default=None)
        mon, day = mm.group(1).split("/")[-1], mm.group(2).strip().rstrip("*")
        if year is None or not re.fullmatch(r"\d+(-\d+)?", day):
            continue                                        # notation votes / unscheduled
        mon = {k[:3]: v for k, v in MONTHS.items()}.get(mon[:3])
        if mon:
            out.append(pd.Timestamp(year, mon, int(day.split("-")[-1])))
    s = pd.Series(sorted(set(out)), name="date")
    s.to_frame().to_csv(p, index=False)
    return pd.DatetimeIndex(s)


# ---------------- strategies ----------------------------------------------------------------------
def signals(idx: pd.DatetimeIndex, sent: pd.Series, epu: pd.Series, fomc: pd.DatetimeIndex) -> pd.DataFrame:
    def on_days(x: pd.Series, lag: int) -> pd.Series:      # calendar-day series -> known at close t
        return x.sort_index().reindex(idx.union(x.index)).ffill().reindex(idx).shift(lag)

    P = {"buy & hold": pd.Series(1.0, index=idx)}
    for lag, tag in [(1, "1d lag"), (5, "5d lag")]:
        s = on_days(sent, lag)
        P[f"Sentiment above 60d avg ({tag})"] = s > s.rolling(60).mean()
        P[f"Sentiment above 1y median ({tag})"] = s > s.rolling(252).median()
        P[f"Sentiment rising 20d ({tag})"] = s > s.shift(20)
        lo, med = s.rolling(756).quantile(0.10), s.rolling(756).median()
        P[f"Contrarian: buy news bottom 10%, exit at median ({tag})"] = _stateful((s < lo).values, (s > med).values)
    e = on_days(epu, 1)
    e30, e5 = e.rolling(30).mean(), e.rolling(5).mean()
    P["Risk-off when policy uncertainty (30d) > 1y 80th pct"] = e30 <= e30.rolling(252).quantile(0.80)
    spike = (e5 > e5.rolling(252).quantile(0.95)).astype(float)
    P["Contrarian: hold 20d after uncertainty spike"] = spike.rolling(20).max() > 0
    # scheduled news: position at close t applies to day t+1, so "hold on day X" = position 1 at close of X-1
    nxt = pd.Series(idx[1:].append(pd.DatetimeIndex([idx[-1] + pd.Timedelta(days=1)])), index=idx)
    is_fomc = pd.Series(idx.isin(fomc), index=idx)
    P["FOMC announcement days only"] = nxt.isin(fomc)
    P["Day before + FOMC day only"] = nxt.isin(fomc) | is_fomc.shift(-2, fill_value=False)
    first_fri = (idx.weekday == 4) & (idx.day <= 7)
    P["Jobs-report Fridays only"] = nxt.isin(idx[first_fri])
    P["Buy & hold except FOMC days"] = ~nxt.isin(fomc)
    out = pd.DataFrame({k: pd.Series(v, index=idx).astype(float) for k, v in P.items()})
    return out.fillna(0.0)


def event_study(ret: pd.Series, days: pd.DatetimeIndex, label: str) -> pd.DataFrame:
    rows = {}
    for a, b in [("1994", "2005"), ("2006", "2014"), ("2015", "2026"), ("1994", "2026")]:
        r = ret.loc[a:b]
        ev, other = r[r.index.isin(days)], r[~r.index.isin(days)]
        diff = ev.mean() - other.mean()
        se = np.sqrt(ev.var() / len(ev) + other.var() / len(other))
        rows[f"{a}-{b}"] = {"events": len(ev), f"avg return on {label}": f"{ev.mean():+.2%}",
                            "avg other days": f"{other.mean():+.3%}", "difference t-stat": f"{diff / se:+.1f}",
                            "share of all gains": f"{ev.sum() / r.sum():.0%}" if r.sum() > 0 else "-"}
    return pd.DataFrame(rows).T


def main() -> None:
    d = load()
    o = d["raw"]["^GSPC"].dropna()
    idx = o.index
    asset, rf = d["sp"].reindex(idx), d["rf"].reindex(idx).fillna(0)
    sent, epu, fomc = sentiment(), fred("USEPUINDXD").dropna(), fomc_dates()
    print(f"FOMC scheduled announcement days: {len(fomc)} ({fomc[0]:%Y-%m-%d} .. {fomc[-1]:%Y-%m-%d}); "
          f"sentiment {sent.index[0]:%Y}-{sent.index[-1]:%Y-%m-%d}; EPU {epu.index[0]:%Y}-{epu.index[-1]:%Y-%m-%d}")
    P = signals(idx, sent, epu, fomc)
    R = pd.DataFrame({k: run(P[k], asset, rf) for k in P.columns}).loc["1985":].dropna()
    reg_next = regimes(o["Close"]).shift(1).reindex(R.index)
    R, reg_next = R[reg_next.notna()], reg_next.dropna()
    pd.set_option("display.width", 250)

    for lab, (a, b) in [("TRAIN", TRAIN), ("TEST", TEST)]:
        t = pd.DataFrame({k: stats(R[k].loc[a:b], P[k]) for k in R.columns}).T
        print(f"\n--- {lab} {a}-{b}  (S&P 500 incl. dividends)\n" + t.to_string())
    print("\n--- t-stat of daily return vs buy & hold, TEST 2006-2026 (positive = beat B&H)")
    for k in R.columns[1:]:
        dd = (R[k] - R["buy & hold"]).loc[TEST[0]:]
        print(f"  {k:58s} {dd.mean() / dd.std() * np.sqrt(len(dd)):+.2f}")

    tr, te = by_regime(R, reg_next, *TRAIN), by_regime(R, reg_next, *TEST)
    regs = ["bull calm", "bull volatile", "bear calm", "bear volatile"]
    rows = {k: {rg: f"{tr[k][rg][0]:+5.0%} ({tr[k][rg][1]:+.1f}) -> {te[k][rg][0]:+5.0%} ({te[k][rg][1]:+.1f})"
                + ("*" if tr[k][rg][0] > 0 and te[k][rg][0] > 0 else " ") for rg in regs} for k in R.columns[1:]}
    print("\n--- Excess vs buy & hold BY REGIME, annualised (t-stat), TRAIN -> TEST  [* = beat in both]")
    print(pd.DataFrame(rows).T.to_string())

    sp_r = asset.dropna()
    print("\n--- Event study: S&P 500 return ON the FOMC announcement day (close to close)")
    print(event_study(sp_r, fomc, "FOMC day").to_string())
    jobs = idx[(idx.weekday == 4) & (idx.day <= 7)]
    print("\n--- Event study: jobs-report Fridays")
    print(event_study(sp_r, jobs, "jobs Friday").to_string())
    # does news sentiment predict next-month returns at all?
    s1 = sent.sort_index().reindex(idx.union(sent.index)).ffill().reindex(idx).shift(1)
    fwd = (1 + asset).rolling(21).apply(np.prod, raw=True).shift(-21) - 1
    df = pd.DataFrame({"s": s1, "chg": s1 - s1.shift(21), "fwd": fwd}).dropna()
    for a, b in [TRAIN, TEST]:
        x = df.loc[a:b].iloc[::21]                            # non-overlapping months
        print(f"\nCorrelation with NEXT month's S&P return ({a}-{b}, {len(x)} months): "
              f"sentiment level {x.s.corr(x.fwd):+.2f}, 1-month change in sentiment {x.chg.corr(x.fwd):+.2f}")


if __name__ == "__main__":
    main()
