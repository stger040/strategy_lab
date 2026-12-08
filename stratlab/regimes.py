"""Regime detector test bench: how well does a REAL-TIME detector recover the regime that HINDSIGHT says
the market was in?

    python -m stratlab.regimes

1. Hindsight "truth" (uses future prices, so it is only a yardstick, never a trading signal):
   - Trend: classic bull/bear dating. A bear market runs from a peak to the trough of a >= 20% decline,
     a bull market from a trough to the peak of a >= 20% rise.
   - Volatility: 21-day realized vol centered on each day (10 days before + 10 after) vs the centered
     2-year median -> "volatile" or "calm".
2. Real-time detectors (only data up to day t):
   - SMA: close vs N-day moving average, switch only after K days in a row (N, K tuned walk-forward).
   - Drawdown20: real-time version of the 20% rule (call a bear once price is 20% off its high, etc.).
   - HMM: 2-state Gaussian hidden Markov model on daily returns, refit each year on past data only,
     read with the forward (filtering) recursion so day t never sees day t+1.
   - Vol: 20-day realized vol vs its trailing 1-year median.
3. Scores, on the TEST period only (settings chosen on the TRAIN period = walk-forward):
   agreement with hindsight, recall/precision for bear days, detection lag in trading days, the price move
   that happened before detection, and false switches per year.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from .data import DATA

TRAIN_END = "2005-12-31"
ASSETS = ["^GSPC", "^NDX", "AAPL", "MSFT", "JPM", "XOM", "NVDA"]


# ---------------- hindsight truth ----------------------------------------------------------------

def trend_truth(p: pd.Series, th: float = 0.20) -> pd.Series:
    """1 = bull, 0 = bear, dated at the actual peaks/troughs (needs the future to know them)."""
    v = p.values
    switches = []                               # (index, new_state)
    state, ext, ext_i = 1, v[0], 0
    for t in range(1, len(v)):
        if state == 1:
            if v[t] > ext: ext, ext_i = v[t], t
            elif v[t] <= ext * (1 - th):
                switches.append((ext_i, 0)); state, ext, ext_i = 0, v[t], t
        else:
            if v[t] < ext: ext, ext_i = v[t], t
            elif v[t] >= ext * (1 + th):
                switches.append((ext_i, 1)); state, ext, ext_i = 1, v[t], t
    lab = np.ones(len(v)); cur = 1; last = 0
    for i, s in switches:
        lab[last:i + 1] = cur; cur, last = s, i + 1
    lab[last:] = cur
    # the final segment is unconfirmed (no 20% reversal yet) -> leave as provisional label
    return pd.Series(lab, index=p.index)


def vol_truth(p: pd.Series) -> pd.Series:
    """1 = volatile, 0 = calm, using a centered window (looks 10 days ahead)."""
    r = np.log(p).diff()
    v = r.rolling(21, center=True).std()
    med = v.rolling(504, center=True, min_periods=126).median()
    return (v > med).astype(float).where(v.notna() & med.notna())


# ---------------- real-time detectors ------------------------------------------------------------

def confirm(raw: pd.Series, k: int) -> pd.Series:
    """Switch only after k consecutive days agreeing with the new state (cuts whipsaws, adds lag)."""
    if k <= 1:
        return raw
    out = np.empty(len(raw)); cur = raw.iloc[0]; run = 0; vals = raw.values
    for t, x in enumerate(vals):
        if x != cur:
            run += 1
            if run >= k: cur, run = x, 0
        else:
            run = 0
        out[t] = cur
    return pd.Series(out, index=raw.index)


def sma_detector(p: pd.Series, n: int = 200, k: int = 1) -> pd.Series:
    return confirm((p > p.rolling(n).mean()).astype(float), k).where(p.rolling(n).count() >= n)


def drawdown_detector(p: pd.Series, th: float = 0.20) -> pd.Series:
    """Real-time 20% rule: call bear when 20% off the high, bull when 20% off the low."""
    v = p.values; lab = np.empty(len(v)); state, ext = 1, v[0]
    for t in range(len(v)):
        if state == 1:
            ext = max(ext, v[t])
            if v[t] <= ext * (1 - th): state, ext = 0, v[t]
        else:
            ext = min(ext, v[t])
            if v[t] >= ext * (1 + th): state, ext = 1, v[t]
        lab[t] = state
    return pd.Series(lab, index=p.index)


def vol_detector(p: pd.Series, k: int = 1) -> pd.Series:
    r = np.log(p).diff()
    v = r.rolling(20).std()
    return confirm((v > v.rolling(252).median()).astype(float), k).where(v.rolling(252).count() >= 252)


def hmm_detector(p: pd.Series, k: int = 1) -> tuple[pd.Series, pd.Series]:
    """2-state Gaussian HMM, refit every Jan 1 on all PAST returns, filtered forward through that year.
    Returns (bull=1 label, P(volatile state))."""
    from hmmlearn.hmm import GaussianHMM
    from scipy.stats import norm
    r = (np.log(p).diff() * 100).dropna()
    years = sorted(set(r.index.year))
    lab, pvol = pd.Series(np.nan, index=r.index), pd.Series(np.nan, index=r.index)
    alpha = None
    for y in years:
        past = r[r.index.year < y]
        if len(past) < 750:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = GaussianHMM(n_components=2, covariance_type="diag", n_iter=200, random_state=0).fit(past.values[:, None])
        mu, sd, A = m.means_.ravel(), np.sqrt(m.covars_.ravel()), m.transmat_
        hi = int(np.argmax(sd))                                  # high-variance state = volatile/bear
        if alpha is None:
            alpha = m.predict_proba(past.values[:, None])[-1]
        cur = r[r.index.year == y]
        for t, x in zip(cur.index, cur.values):
            alpha = (alpha @ A) * norm.pdf(x, mu, sd)
            alpha = alpha / alpha.sum()
            pvol[t] = alpha[hi]
            lab[t] = 0.0 if alpha[hi] > 0.5 else 1.0
    return confirm(lab.dropna(), k).reindex(p.index), pvol.reindex(p.index)


# ---------------- scoring ------------------------------------------------------------------------

def score(det: pd.Series, truth: pd.Series, p: pd.Series, a: str, b: str | None = None, neg: float = 0) -> dict:
    """Agreement plus event-level lag. `neg` = the label value of the regime of interest (bear/volatile)."""
    j = pd.concat([det, truth, p], axis=1, keys=["d", "t", "p"]).loc[a:b].dropna()
    if len(j) < 100:
        return {}
    d, t = j.d, j.t
    yrs = len(j) / 252
    is_neg, said_neg = t == neg, d == neg
    lags, missed = [], []
    for i in np.flatnonzero(t.diff().fillna(0) != 0):          # each true regime change in the window
        new = t.iloc[i]
        after = np.flatnonzero(d.iloc[i:].values == new)
        if len(after) == 0:
            continue
        L = after[0]
        if L > 252:
            continue
        lags.append(L)
        missed.append(j.p.iloc[i + L] / j.p.iloc[i] - 1)
    return {"agree": f"{(d == t).mean():.0%}",
            "regime days caught": f"{said_neg[is_neg].mean():.0%}" if is_neg.any() else "-",
            "right when it says so": f"{is_neg[said_neg].mean():.0%}" if said_neg.any() else "-",
            "true changes": len(lags),
            "median lag (days)": f"{np.median(lags):.0f}" if lags else "-",
            "move before detected": f"{np.median(np.abs(missed)):.0%}" if missed else "-",
            "switches/yr (truth)": f"{(d.diff().abs() > 0).sum() / yrs:.1f} ({(t.diff().abs() > 0).sum() / yrs:.1f})"}


def tune_sma(p: pd.Series, truth: pd.Series) -> tuple[int, int]:
    """Walk-forward: pick N, K on the TRAIN period only (best agreement, penalising whipsaw)."""
    best, arg = -1e9, (200, 1)
    tr = truth.loc[:TRAIN_END]
    for n in (50, 100, 150, 200, 250):
        for k in (1, 3, 5, 10):
            d = sma_detector(p, n, k).loc[:TRAIN_END]
            j = pd.concat([d, tr], axis=1).dropna()
            if len(j) < 500:
                continue
            acc = (j.iloc[:, 0] == j.iloc[:, 1]).mean()
            sw = (j.iloc[:, 0].diff().abs() > 0).sum() / (len(j) / 252)
            obj = acc - 0.01 * sw
            if obj > best:
                best, arg = obj, (n, k)
    return arg


def main() -> None:
    raw = pd.read_pickle(DATA / "prices" / "ohlc.pkl")
    trend_rows, vol_rows = {}, {}
    for s in ASSETS:
        p = raw[s]["Close"].dropna()
        tt, vt = trend_truth(p), vol_truth(p)
        n, k = tune_sma(p, tt)
        hmm_lab, _ = hmm_detector(p)
        dets = {f"SMA {n}d, confirm {k}d (tuned on <=2005)": sma_detector(p, n, k),
                "SMA 200d (textbook)": sma_detector(p, 200, 1),
                "Real-time 20% rule": drawdown_detector(p),
                "HMM (refit yearly)": hmm_lab}
        for name, d in dets.items():
            trend_rows[(s, name)] = score(d, tt, p, "2006", neg=0)
        for name, d in {"20d vol vs 1y median": vol_detector(p), "same, confirm 5d": vol_detector(p, 5),
                        "HMM volatile state": 1 - hmm_lab}.items():
            vol_rows[(s, name)] = score(d, vt, p, "2006", neg=1)
        print(f"done {s}", flush=True)
    pd.set_option("display.width", 250)
    print("\n### BULL vs BEAR - real-time detector vs hindsight truth, TEST period 2006-2026")
    print("('regime days caught' / 'right when it says so' refer to BEAR days)")
    print(pd.DataFrame(trend_rows).T.to_string())
    print("\n### CALM vs VOLATILE - real-time detector vs hindsight truth, TEST period 2006-2026")
    print("('regime days caught' / 'right when it says so' refer to VOLATILE days)")
    print(pd.DataFrame(vol_rows).T.to_string())

    # event table: every S&P 500 bear market since 1980, when each detector noticed it
    p = raw["^GSPC"]["Close"].dropna(); tt = trend_truth(p)
    n, k = tune_sma(p, tt)
    dets = {"SMA tuned": sma_detector(p, n, k), "SMA 200": sma_detector(p), "20% rule": drawdown_detector(p),
            "HMM": hmm_detector(p)[0]}
    rows = []
    for i in np.flatnonzero(tt.diff().fillna(0) != 0):
        day, new = tt.index[i], tt.iloc[i]
        row = {"true turn": f"{day:%Y-%m-%d}", "to": "BEAR" if new == 0 else "BULL"}
        for name, d in dets.items():
            after = d.loc[day:]
            hit = after[after == new]
            if len(hit) and len(d.loc[day:hit.index[0]]) <= 400:
                h = hit.index[0]
                row[name] = f"+{len(p.loc[day:h]) - 1}d ({p[h] / p[day] - 1:+.0%})"
            else:
                row[name] = "missed"
        rows.append(row)
    print(f"\n### Every S&P 500 bull/bear turn since 1980: days until each detector agreed (price move by then)")
    print(f"(SMA tuned = {n}-day average, confirm {k} days; chosen on 1980-2005 data)")
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
