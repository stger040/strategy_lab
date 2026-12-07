"""Corporate insider buying (SEC Form 4) vs SPY.

Source: SEC "Insider Transactions Data Sets" (free quarterly bulk files, 2006+).
Signal: open-market purchases (transaction code P) by officers/directors, >= $25k, price >= $5.
Entry: close of the first trading day AFTER the filing date (public by then). Returns vs SPY.

    python -m stratlab.insiders fetch 2010 2026     # download + extract purchases (cached)
    python -m stratlab.insiders test                # event study
"""
from __future__ import annotations

import io
import sys
import time
import zipfile

import numpy as np
import pandas as pd
import requests

from .data import DATA

SEC = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{q}_form345.zip"
UA = {"User-Agent": "strategy-lab research script admin@example.com"}   # SEC requires a UA with contact form
CACHE = DATA / "sec"
HOLD = {"1m": 21, "3m": 63, "6m": 126, "12m": 252}


def _quarter(q: str) -> pd.DataFrame:
    out = CACHE / f"{q}_purchases.csv"
    if out.exists():
        return pd.read_csv(out, dtype=str)
    r = requests.get(SEC.format(q=q), headers=UA, timeout=300)
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    rd = lambda n, cols: pd.read_csv(z.open(n), sep="\t", dtype=str, usecols=cols, quoting=3, on_bad_lines="skip")
    t = rd("NONDERIV_TRANS.tsv", ["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE", "TRANS_SHARES",
                                  "TRANS_PRICEPERSHARE", "TRANS_ACQUIRED_DISP_CD"])
    t = t[(t.TRANS_CODE == "P") & (t.TRANS_ACQUIRED_DISP_CD == "A")]
    s = rd("SUBMISSION.tsv", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK", "ISSUERTRADINGSYMBOL"])
    o = rd("REPORTINGOWNER.tsv", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP", "RPTOWNER_TITLE"])
    o = o.drop_duplicates("ACCESSION_NUMBER")
    df = t.merge(s, on="ACCESSION_NUMBER").merge(o, on="ACCESSION_NUMBER", how="left")
    CACHE.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    return df


def fetch(y0: int, y1: int) -> None:
    for y in range(y0, y1 + 1):
        for k in range(1, 5):
            q = f"{y}q{k}"
            if (CACHE / f"{q}_purchases.csv").exists():
                continue
            try:
                n = len(_quarter(q))
                print(q, n, "purchase rows", flush=True)
            except requests.HTTPError as e:
                print(q, "not available", e.response.status_code, flush=True)
            time.sleep(0.5)


def events(min_value: float = 25_000, min_price: float = 5.0) -> pd.DataFrame:
    """One row per purchase transaction, cleaned. Columns: symbol, filed, owner, role, value."""
    df = pd.concat([pd.read_csv(p, dtype=str) for p in sorted(CACHE.glob("*_purchases.csv"))])
    df["filed"] = pd.to_datetime(df.FILING_DATE, format="%d-%b-%Y", errors="coerce")
    df["traded"] = pd.to_datetime(df.TRANS_DATE, format="%d-%b-%Y", errors="coerce")
    df["price"] = pd.to_numeric(df.TRANS_PRICEPERSHARE, errors="coerce")
    df["value"] = df.price * pd.to_numeric(df.TRANS_SHARES, errors="coerce")
    rel = df.RPTOWNER_RELATIONSHIP.fillna("")
    title = df.RPTOWNER_TITLE.fillna("").str.upper()
    df["role"] = np.select([title.str.contains(r"\bCEO\b|CHIEF EXECUTIVE|\bCFO\b|CHIEF FINANCIAL"),
                            rel.str.contains("Officer"), rel.str.contains("Director")],
                           ["CEO/CFO", "Officer", "Director"], "Other")
    df["symbol"] = df.ISSUERTRADINGSYMBOL.str.upper().str.strip()
    df = df[(df.role != "Other") & (df.value >= min_value) & (df.price >= min_price)
            & df.symbol.str.fullmatch(r"[A-Z]{1,5}", na=False) & df.filed.notna()
            & (df.DOCUMENT_TYPE.isin(["4", "4/A"]))]
    return df[["symbol", "filed", "traded", "RPTOWNERCIK", "role", "value"]].rename(columns={"RPTOWNERCIK": "owner"})


def signals(ev: pd.DataFrame, cluster_days: int = 30, cluster_n: int = 3) -> pd.DataFrame:
    """One signal per (symbol, filing date): total value, distinct insiders, roles, and whether
    >= cluster_n distinct insiders bought in the trailing cluster_days (a 'cluster buy')."""
    g = ev.groupby(["symbol", "filed"]).agg(value=("value", "sum"), insiders=("owner", "nunique"),
                                            ceo_cfo=("role", lambda r: (r == "CEO/CFO").any())).reset_index()
    owners = ev.groupby(["symbol", "filed"]).owner.apply(set)
    clus = []
    for sym, sub in g.groupby("symbol"):
        o = owners.loc[sym]
        for d in sub.filed:
            win = o[(o.index > d - pd.Timedelta(days=cluster_days)) & (o.index <= d)]
            clus.append(len(set().union(*win.values)))
    g = g.sort_values(["symbol", "filed"])
    g["window_insiders"] = clus
    g["cluster"] = g.window_insiders >= cluster_n
    # only the FIRST filing that completes a cluster counts, so one episode = one signal
    first = g.cluster & ~g.groupby("symbol").cluster.shift(1, fill_value=False)
    g["cluster_start"] = first
    return g


def forward(sig: pd.DataFrame, px: pd.DataFrame) -> pd.DataFrame:
    """Add stock and SPY returns from the close of the first trading day after `filed`."""
    days = px.index
    spy = px["SPY"].values
    rows = []
    for s in sig.itertuples():
        if s.symbol not in px:
            continue
        i = days.searchsorted(s.filed + pd.Timedelta(days=1))
        col = px[s.symbol].values
        if i >= len(days) or np.isnan(col[i]):
            continue
        r = {"idx": s.Index}
        for k, h in HOLD.items():
            j = i + h
            if j < len(days) and not np.isnan(col[j]):
                r[k] = col[j] / col[i] - 1
                r[k + "_spy"] = spy[j] / spy[i] - 1
        rows.append(r)
    f = pd.DataFrame(rows).set_index("idx")
    return sig.join(f, how="inner")


def prices(symbols: list[str], start: str = "2009-12-01", chunk: int = 50, pause: float = 8.0) -> pd.DataFrame:
    """Daily adjusted closes from Yahoo for many tickers (batched + paced, cached to data/prices/insider_px.pkl).
    Tickers Yahoo returns nothing for (mostly delisted) are remembered in insider_px_missing.txt.
    NOTE: no delisted history -> survivorship bias; see the random-date control in test()."""
    import logging
    import yfinance as yf
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)
    path, miss_path = DATA / "prices" / "insider_px.pkl", DATA / "prices" / "insider_px_missing.txt"
    have = pd.read_pickle(path) if path.exists() else pd.DataFrame()
    missing = set(miss_path.read_text().split()) if miss_path.exists() else set()
    need = sorted((set(symbols) | {"SPY"}) - set(have.columns) - missing)
    k, wait = 0, pause
    while k < len(need):
        part = need[k:k + chunk]
        d = yf.download(" ".join(sorted(set(part) | {"SPY"})), start=start, auto_adjust=True,
                        progress=False, threads=False)
        d = d["Close"] if len(d) else pd.DataFrame()
        if "SPY" not in d or d["SPY"].dropna().empty:   # SPY is the canary: empty => rate-limited
            wait = min(wait * 2, 600)
            print(f"rate limited, sleeping {wait:.0f}s", flush=True)
            time.sleep(wait)
            continue
        d = d[[c for c in d.columns if c in part]]
        wait = pause
        got = d.dropna(axis=1, how="all")
        missing |= set(part) - set(got.columns)
        have = pd.concat([have, got], axis=1)
        have = have.loc[:, ~have.columns.duplicated()]
        have.to_pickle(path)
        miss_path.write_text("\n".join(sorted(missing)))
        k += chunk
        print(f"prices {min(k, len(need))}/{len(need)}  (have {have.shape[1]}, no data {len(missing)})", flush=True)
        time.sleep(pause)
    return have


def _summ(df: pd.DataFrame) -> dict:
    out = {"signals": len(df)}
    for k in HOLD:
        ex = (df[k] - df[k + "_spy"]).dropna()
        out[f"{k} mean"] = f"{ex.mean():+.1%}"
        out[f"{k} median"] = f"{ex.median():+.1%}"
        out[f"{k} beat"] = f"{(ex > 0).mean():.0%}"
    return out


def test(seed: int = 0) -> None:
    ev = events()
    sig = signals(ev)
    big_exec = sig.ceo_cfo & (sig.value >= 100_000)
    universe = sorted(set(sig[sig.cluster_start | big_exec].symbol))
    print(f"{len(ev):,} qualifying purchases, {len(sig):,} filings-days, {len(universe):,} tickers in test universe")
    px = prices(universe)
    px = px.loc[:, ~px.columns.duplicated()]
    s = sig[sig.symbol.isin(px.columns)]
    f = forward(s, px)
    # Control: same tickers, random dates in the same years (survivorship affects both equally)
    rng = np.random.default_rng(seed)
    ctl = s.copy()
    ctl["filed"] = ctl.filed + pd.to_timedelta(rng.integers(-365, 365, len(ctl)), unit="D")
    ctl = forward(ctl[(ctl.filed > "2010-01-01") & (ctl.filed < px.index[-1])], px)
    groups = {
        "Random dates, same stocks (control)": ctl,
        "All officer/director buys": f,
        "CEO/CFO buy >= $100k": f[f.ceo_cfo & (f.value >= 100_000)],
        "Cluster buy (3+ insiders / 30d)": f[f.cluster_start],
        "Cluster + CEO/CFO involved": f[f.cluster_start & f.ceo_cfo],
    }
    tab = pd.DataFrame({k: _summ(v) for k, v in groups.items()}).T
    print("\nExcess return vs SPY after the filing is public (mean / median / % of signals beating SPY):")
    print(tab.to_string())
    c = f[f.cluster_start].copy(); c["ex6"] = c["6m"] - c["6m_spy"]
    cc = ctl.copy(); cc["ex6"] = cc["6m"] - cc["6m_spy"]
    yr = pd.DataFrame({"cluster n": c.groupby(c.filed.dt.year).size(),
                       "cluster 6m median": c.groupby(c.filed.dt.year).ex6.median(),
                       "control 6m median": cc.groupby(cc.filed.dt.year).ex6.median()})
    print("\nBy year (6-month excess vs SPY, medians):\n" + yr.to_string(float_format="{:+.1%}".format))
    out = DATA / "results"; out.mkdir(parents=True, exist_ok=True)
    f.to_csv(out / "insider_signals.csv", index=False)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "test"
    fetch(int(sys.argv[2]), int(sys.argv[3])) if cmd == "fetch" else test()
