# Results (Ken French data through Sep 2026; ETF prices through Dec 2026; run 2026-12-07)

Not investment advice. Backtests are hypothetical; past performance doesn't guarantee future results.

## 1. Rules-based strategies vs the US stock market (Ken French data, net of costs)

Excess return = strategy CAGR minus market CAGR per year. "10y wins" = share of rolling
10-year windows in which the strategy beat the market.

| Strategy | 1964–2026 | 1994–2026 (post-publication) | 2010–2026 | Max drawdown | 10y wins (1994+) |
|---|---|---|---|---|---|
| Market (index fund) | 10.8%/yr | 10.9%/yr | 14.1%/yr | −50% | — |
| Momentum, top 10% of stocks | +4.6% | +1.9% | +1.9% | −52% | 46% |
| Profitability, top 20% | +0.9% | +1.0% | +0.6% | −43% to −50% | 95% |
| Value, cheapest 20% | +3.5% | +1.6% | −0.2% | −58% | 47% |
| Blend of the three | +3.4% | +2.0% | +1.3% | −50% | 65% |
| **Industry momentum (top 3 of 10, 12-mo lookback, monthly)** | **+1.8%** | **+2.3%** | **+1.3%** | **−40%** | **99%** |
| Market + 10-month trend filter (→ T-bills) | −0.8% | −0.8% | −5.0% | **−18% to −24%** | 64% |

**Robustness (industry momentum, excess %/yr):** with a 12-month lookback every variant
tested was positive in every period — 10 industries/top 2–4: +0.8 to +2.6; 49 industries/top
5–12: +1.1 to +5.3. Shorter (6- and 9-month) lookbacks were fragile and often negative after 2010.

**Takeaways**
* Single factors decayed after publication; momentum and value alone beat the market in only
  ~half of post-1994 10-year windows.
* 12-month industry momentum was the most consistent edge found: modest (+1–2.5%/yr) but robust.
  Implementable with the 11 Select Sector SPDR ETFs — **not yet validated on actual ETF prices**.
* The trend filter is insurance: it roughly halves the worst drawdown but cost ~5%/yr in the
  2010–2026 bull market.
* Expect multi-year stretches of underperformance (e.g. industry momentum +8% vs market +27% in 2023).
* Monthly rotation creates short-term gains: better suited to a tax-advantaged account.

## 2. Simple SPY trend-following (Alpha Vantage weekly data, 2003–2026)

SPY above its 10-month average → hold SPY, else IEF (7–10y Treasuries): 9.9%/yr vs 10.9% buy-and-hold,
max drawdown −25% vs −51%. It failed in 2022 (−24%) because bonds fell too — T-bills are the better
fallback (used in section 1).

## 3. Congress vs SPY — pilot on NVDA (485 trades, 71 members, 2016–2026)

| | Trades | Beat SPY over 12m | Avg 12m edge | Copycat 12m edge (from filing date) |
|---|---|---|---|---|
| All | 485 | 53% | +8.6% | +3.7% |
| Democrats / Republicans | 309 / 175 | 50% / 59% | +10.4% / +5.1% | +3.4% / +4.3% |
| House / Senate | 390 / 95 | 51% / 65% | +4.0% / +28.2% | −1.8% / +27.2% |

**Caution:** NVDA rose enormously, so buyers look brilliant and sellers look foolish. Per-member
rankings need trades across hundreds of stocks before they say anything about skill.

**Real-money check:** NANC (ETF copying Democrats' disclosed trades) returned +95.6% from launch
(Feb 2023) to 2026-12-04 vs +87.4% for SPY, about +2%/yr after fees, largely explained by its heavy
tech weighting. KRUZ (the Republican version) stopped trading in March 2025.

## 4. Can you pick the "top 3" members in advance and profit by copying them? (walk-forward)

`python -m stratlab.copytrade NVDA MSFT AAPL AMZN GOOGL META TSLA` - each January, rank members
only on trades whose 12-month outcome was already known (min 8 trades), take the top 3, then copy
their trades disclosed that year, entering on the **filing date**. 2,849 trades, 7 stocks, 2020-2026.

| Edge vs SPY per copied trade | Hold 6 months | Hold 12 months |
|---|---|---|
| Copy the past top-3 | -7.7% | -21.1% |
| Copy every member | -1.9% | -1.8% |
| Copy the past bottom-3 | -1.2% | +4.8% |

Past "leaders" beat copy-everyone in only 2 of 7 years. Last year's best performers did not stay
best: their good results looked more like luck (or one stock's run) than repeatable skill. The leaders
also make few trades per year in these 7 stocks (1-36), so samples are small - **re-run as more stocks
are added before drawing a final conclusion.**

## 5. Congress filing speed: does copying fast filers help? (7 stocks, 2,668 trades)

Median delay from trade to public filing is **25 days**; only 10% are filed within 7 days, 13% after
the 45-day deadline. Seeing trades earlier than the filing is not legally possible.

| Filed within | Trades | Copy edge 3m | 6m | 12m |
|---|---|---|---|---|
| 7 days | 275 | +1.9% | +2.9% | +1.6% |
| 8-30 days | 1,472 | -0.6% | -1.3% | -1.1% |
| >30 days | 921 | -1.3% | -2.4% | -2.3% |

Speed helps, but even the fastest filers give only ~2%/yr on a thin sample. Not worth automating.

## 6. Industry momentum on the actual sector ETFs (`python -m stratlab.sectors`)

Same rule (hold the top 3 sectors by 12-month return, skip latest month, monthly) on Ken French's
12 industries vs on the SPDR sector ETFs you can actually buy (Yahoo prices, 2000-2026):

| | CAGR | vs SPY/yr | 10y windows ahead |
|---|---|---|---|
| SPY | 8.0% | - | - |
| Equal-weight all 11 sector ETFs | 8.6% | +0.6% | - |
| **Top 3 sector ETFs (real, tradable)** | **8.5%** | **+0.5%** | **26%** |
| Top 3 French industries (same years) | 10.9% | +2.9% | 100% |

**The edge does not transfer to the ETFs.** French industry portfolios are built differently (SIC codes,
all listed firms incl. small/mid caps, no weight caps) and their big wins (e.g. 2020 business equipment
+53% vs XLK-led top-3 +20%) are not available in the SPDR products. Top-2 / quarterly variants range
-0.8% to +1.3%/yr - noise around zero. **Do not trade sector rotation with real money on this evidence.**

## 7. Corporate insider buying (SEC Form 4, 2010-2026; `python -m stratlab.insiders test`)

29,179 open-market purchases (officers/directors, >= $25k, price >= $5) in 2,264 stocks with Yahoo prices.
Entry the trading day after the filing is public. Control = the same stocks bought on random dates
(Yahoo lacks 1,725 mostly-delisted tickers; the control carries the same survivorship bias).

| 12-month excess return | vs SPY mean | vs SPY median | beat SPY | vs IWM mean | vs IWM median |
|---|---|---|---|---|---|
| Control: same stocks, random dates | -1.9% | -7.8% | 39% | +1.5% | -3.7% |
| All officer/director buys | +1.9% | -4.1% | 44% | +3.1% | -1.4% |
| CEO/CFO buy >= $100k | +0.7% | -5.7% | 43% | - | - |
| Cluster (3+ insiders in 30 days) | +2.8% | -4.2% | 45% | +2.9% | -1.9% |
| Cluster incl. CEO/CFO | +3.9% | -4.5% | 44% | +3.8% | -2.3% |

Insider buys do carry information (~2-4 pts/yr better than random dates in the same stocks), but:
- **Long-only, they lose to SPY**: the typical (median) signal trails SPY by ~4% over 12 months.
- **Hedged against small caps (IWM) the typical signal is still negative**; the mean is lifted by a few big winners.
- **The edge has faded**: cluster buys beat IWM by +1.4% (6m median) in 2010-18 but trailed by -4.7% in 2019-26.

Not tradeable as a standalone strategy.

## 8. Replicating return claims found on GitHub (`python -m stratlab.replicate`)

Swept GitHub for repos claiming market-beating returns, replicated 9 rules with Yahoo daily data
(leveraged ETFs simulated back to 1985 as 3x index - T-bill financing - expense; simulation matches real
TQQQ/UPRO since 2010 with 0.999 daily correlation). No hindsight, 0.05% per trade.

| Strategy (source repo) | Claim | Full history | 2010+ | 2018+ | Max drawdown |
|---|---|---|---|---|---|
| SPY buy & hold | - | 11.3% (1980+) | 13.7% | 13.6% | -55% |
| LRS: TQQQ above 200d SMA (whiplash9102) | ~33% | 19.3% (1985+) | 26.9% | 28.6% | **-95%** |
| Traffic light 250d SMA (japan733) | - | 20.9% | 27.8% | 24.3% | -87% |
| IBS mean reversion TQQQ (CazSyd) | 31% | 23.2% (1999+, sim) | 17.5% (real) | 23.7% | -71% (sim) / -39% (real) |
| **Tuesday/Wednesday dip rule TQQQ (Ryan-Kung)** | ~30% | **28.5% (1999+)** | 28.0% | 37.6% | -76% (sim) / -39% (real) |
| GEM dual momentum (alexjansenhome) | ~15-17% | 8.9% (2004+) | 7.7% | 7.8% | -34% |
| VAA-G4 (sk1nny1egend) | high, low DD | 9.5% (2004+) | 4.4% | 4.9% | -26% |
| HFEA 55/45 UPRO/TMF (brandonros) | very high | 17.5% (1986+) | 21.4% | 10.3% | -69% (2022: -63%) |
| Sell in May (control) | none | 8.9% | 8.2% | 6.2% | -34% |

- **Trend-filtered leverage (LRS, traffic light, HFEA) beats SPY on paper only by accepting -70% to -95% crashes.** The ~33% claim relies on starting in 2010; from 1985 it is 19% with a -95% drawdown.
- **Asset-allocation rotations (GEM, VAA) underperform SPY in every window since 2004.**
- **The one real effect: short-term mean reversion in the Nasdaq-100** (buy at the close after down days / weak closes, exit on the first strong day). It is the same effect behind the Tuesday rule and IBS.

Stress tests of the Tuesday rule (CAGR 1999+ / 2010+ / 2018+):

| Variant | 1999+ | 2010+ | 2018+ | Max DD |
|---|---|---|---|---|
| Original (Tue/Wed, 2 down days, 3x) | 28.5% | 28.0% | 37.6% | -76% |
| Any weekday | 25.5% | 25.9% | 26.0% | -89% |
| **Enter one day late** | **9.8%** | 12.1% | 9.6% | -85% |
| Costs 0.20%/side | 23.1% | 22.9% | 31.7% | -78% |
| No leverage (QQQ), in market 19% of days | 11.8% | 10.0% | 13.7% | -34% |
| QQQ buy & hold | 10.3% | 17.9% | 18.0% | -83% |
| S&P 500 3x, 1980-1998 (untested era) | 14.1% vs SPY 15.7% | | | -63% |
| After publication (Sep 2024+), real TQQQ | 23.2% (TQQQ hold 16.1%) | | | -27% |

Verdict: the edge is real since ~2000, survives costs and publication, but (1) it **only exists if you buy
at the same day's close** (MOC order placed minutes before 4pm) - one day late it is gone; (2) it did **not
work before 2000** on the S&P 500; (3) leveraged versions carry -40% to -76% drawdowns. Candidate for
**paper trading**, not real money yet.

## 9. Regime detector test bench (`python -m stratlab.regimes`)

Real-time detectors (only past data) scored against hindsight "truth" labels (20% peak/trough bull/bear
dating; centered-window volatility). Settings tuned on <=2005, scored on 2006-2026 (walk-forward).
S&P 500, Nasdaq-100, AAPL, MSFT, JPM, XOM, NVDA.

**Calm vs volatile: detectable, fast, reliable.**
- 20-day vol vs its 1-year median agrees with hindsight ~74% of days on every asset, notices a change in
  ~3-9 trading days, with ~1% price move before detection.
- HMM "volatile" calls are right 87-100% of the time when made, but catch only 10-44% of volatile days.

**Bull vs bear: detectable only late, with many false alarms.**
- "Always say bull" already agrees 68-90% of days, so raw agreement is not the measure. What matters:
  - 200-day average catches 51-87% of bear days, but is right only 38-55% when it says bear (most dips
    are corrections, not bear markets).
  - It notices a turn after a median 10-43 trading days, by which point price has moved 10-17%.
- The real-time 20% rule makes the fewest false switches but is the slowest (median move before detection 17-20%).
- HMM reacts in 3-16 days but flips 8-15 times a year (it is really a volatility detector).

Implication: build strategies around the volatility regime (fast and reliable) and treat trend as a slow
background filter. No detector predicted a regime change before it started.

## 10. Regime switching: regimes connected to strategies (`python -m stratlab.switching`)

Regime at each close = volatility (20d vol vs 1y median) x trend (200-day average) -> 4 regimes.
Strategy library (unlevered): hold, trend50, dip, IBS, cash. Every January the system picks, for each
regime, the strategy with the best past average return in that regime (past data only), then trades it
all year. Costs 0.05%/switch.

| Asset (eval period) | Buy & hold CAGR | 4-regime switching | Vol-only switching | Best single strategy | Sharpe (switch / B&H) | Max DD (switch / B&H) |
|---|---|---|---|---|---|---|
| S&P 500 (1988-) | 11.2% | -0.4% | -2.0% | -0.9% | 0.70 / 0.68 | -47% / -55% |
| Nasdaq-100 (1994-) | 14.2% | +0.3% | +1.7% | -1.9% | 0.70 / 0.63 | -72% / -83% |
| AAPL (1989-) | 20.7% | +1.8% | +8.5% | -1.0% | 0.78 / 0.66 | -67% / -82% |
| MSFT (1995-) | 18.1% | +1.4% | +1.9% | +0.0% | 0.79 / 0.69 | -65% / -69% |
| JPM (1989-) | 13.1% | -2.6% | -4.3% | -0.4% | 0.47 / 0.52 | -72% / -74% |
| XOM (1988-) | 11.1% | +6.6% | +3.7% | +3.0% | 1.05 / 0.55 | -43% / -62% |
| NVDA (2008-) | 31.4% | +5.5% | -1.8% | -5.4% | 0.92 / 0.80 | -78% / -82% |

- 4-regime switching beat buy & hold in 5/7 assets (avg +1.8%/yr), had a better Sharpe in 6/7 and a
  smaller max drawdown in 7/7. It beat "best single strategy" in 6/7, so the regimes add value.
- The learned mapping is stable and intuitive: **hold in bull regimes; switch to dip-buying/IBS or cash in
  bear regimes** (Nasdaq: dip/IBS in bear-volatile since 2003).
- The hindsight-cheat version looks 1.5-22 pts/yr better than the honest one: the gap a peeking backtest adds.
- Gains on the two indices are small (-0.4% / +0.3%); most of the benefit is lower drawdown, not higher return.
  7 assets is a small sample; single-stock wins (XOM, NVDA) may be luck.

## 11. Breadth, transfer and leverage tests (`python -m stratlab.breadth`)

83 large US stocks (large caps circa 2000-2005, incl. later laggards), all scored 2006-2026.

| Method | Avg excess/yr vs B&H | Beat B&H return | Better Sharpe | Smaller max DD |
|---|---|---|---|---|
| Honest walk-forward regime switching | -1.0% | 33% | 41% | 82% |
| Transfer: mapping overfit on S&P+Nasdaq 1980-2005, frozen | -1.5% | 18% | 19% | 47% |
| Best single strategy | -0.6% | 17% | 23% | 47% |

Equal-weight portfolio of all 83: buy & hold 13.5%/yr (Sharpe 0.76, max DD -51%) vs honest switching
11.6%/yr (Sharpe 0.87, max DD -28%; 2008: -9.6% vs -29.9%). The transfer version lagged significantly
(t = -3.8). **The 7-asset gains in section 10 did not generalize: on individual stocks, regime switching
is a drawdown reducer that costs ~2%/yr of return, and the deliberately overfit mapping did not transfer.**

Leverage on the index versions (borrow at T-bill + 1.5%):

| | CAGR | vs B&H | max DD | B&H max DD |
|---|---|---|---|---|
| S&P 500 switching x1.25, 1988- | 11.9% | +0.8% | -56% | -55% |
| S&P 500 switching x1.25, 2006- | 10.6% | -0.2% | -56% | -55% |
| Nasdaq-100 switching x1.25, 1994- | 16.3% | +2.1% | -81% | -83% |
| Nasdaq-100 switching x1.25, 2006- | 17.4% | +2.2% | -42% | -53% |

Only the Nasdaq-100 index version, lightly levered, beat buy & hold on both return and drawdown in both
periods. One asset = weak evidence -> paper trade only (`from stratlab.switching import today; today()`).

## 12. A 20-strategy "TradingView" library, regime by regime (`python -m stratlab.library [nasdaq]`)

Twenty textbook strategies (trend: SMA200, golden cross, EMA/MACD crosses, Donchian/Turtle, 12-month
momentum, Supertrend, Keltner; mean reversion: RSI(2), RSI(14), Bollinger, IBS, Double 7s, 3 down days,
Williams %R; risk: vol targeting, low-vol filter; calendar: turn of month). Long or cash, signal at the
close, 0.05%/side, TRAIN 1985-2005 vs TEST 2006-2026, S&P 500 with dividends and Nasdaq-100.

- **Nothing beats buy & hold on return in either period on the S&P 500.** Best TEST CAGRs: Williams %R(2)
  11.6% (but 7.6% in TRAIN), buy & hold 10.8%, IBS 10.6% (3.5% in TRAIN). Trend rules cut the worst
  drawdown from -55% to -20/-35% at a cost of 2-4 points a year.
- **By regime, buy & hold earns the MOST in "bear volatile" (+20%/yr in both periods)** - the scary regime
  holds the rebounds, so every exit rule loses there. No strategy beat buy & hold in a regime in both
  periods with |t| > 2; the "*" wins are all in "bear calm" (3% of days, t < 1.5).
- **Regime switching with the full library** (walk-forward pick by past average return): S&P TEST 10.3% vs
  10.8% B&H (t -0.4), Nasdaq 12.5% vs 15.0%. The **prior map written down before running** (hold / RSI(2) /
  SMA200 / RSI(2)) halved drawdowns (-23% vs -55%) but lost 3 points a year in TEST (t -1.2 S&P, -1.8 Nasdaq).
- Nasdaq-100 TEST: IBS 15.3% and Williams %R 14.6% CAGR vs 15.0% B&H while invested only ~30% of the time
  (Sharpe ~1.0 vs 0.75) - the same post-2000 Nasdaq short-term reversal found in section 8, and still weak
  before 2006.

## 13. News-based strategies (`python -m stratlab.news`)

Free headline APIs either keep only recent news (Financial Datasets) or paywall history (Alpha Vantage),
so the tests use research-grade news series with decades of history:
SF Fed Daily News Sentiment Index (24 newspapers, 1980+; tested with 1-day and 5-day lags), daily Economic
Policy Uncertainty (newspaper-based, FRED, 1985+), and scheduled news: 243 FOMC announcement days
(federalreserve.gov, 1994+) and jobs-report Fridays.

- **News sentiment does not predict the market.** Correlation of sentiment (level or 1-month change) with
  the next month's S&P return: -0.05 to -0.08 in both periods (noise, slightly contrarian). All eight
  sentiment rules (trend, level, contrarian) trail buy & hold in TEST, t -1.6 to -2.4; best is
  "sentiment above its 1-year median": 6.1% vs 10.8%, smaller drawdown (-19%).
- **Policy uncertainty:** going to cash when uncertainty is high costs 2.6 points/yr (t -1.1); buying
  after uncertainty spikes is worse (t -2.6). The news is in the price by the time it is in the paper.
- **FOMC announcement days are the one real news effect - and it has faded.** S&P average on announcement
  day +0.21% (1994-2005), +0.56% (2006-2014, t +3.0, 44% of ALL S&P gains came on ~8 days a year), but
  +0.10% since 2015 (t +0.5, 5% of gains). Holding only on FOMC days: Sharpe 1.0-2.5 but ~3% invested,
  so 3-5% CAGR. Consistent with the published pre-FOMC drift (Lucca & Moench 2015) disappearing after
  publication. Jobs-report Fridays: +0.24% before 2006, nothing since.

## 14. IBS and Williams %R(2) on individual Nasdaq-100 stocks (`python -m stratlab.nasdaq_stocks`)

127 stocks: today's Nasdaq-100 plus earlier members still trading (survivorship bias: no delisted names;
it inflates buy & hold and strategy alike). TRAIN 1996-2005, TEST 2006-2026.

- **Stock by stock the signal is real but too rarely invested:** in TEST the average return on invested
  days is +0.16% vs +0.09% on an average day (higher for 90% of stocks), but invested only ~30-40% of the
  time, so only 25-28% of stocks beat their own buy & hold (median -3 to -5 points/yr; 50% before 2006).
- **Tradeable portfolio** (each day equal weight in every stock with an active signal; ~35-45 stocks,
  turnover ~100%/day for IBS, ~70% for %R) vs equal-weight buy & hold of all stocks (20.3%/yr TEST):

  | | before costs | 0.05%/side | 0.15%/side | break-even cost/side |
  |---|---|---|---|---|
  | IBS 1996-2005 | 100% | 79% | 43% | - |
  | IBS 2006-2026 | 33.6% (t +6.1) | 18.2% | -7.6% | 0.044% |
  | IBS 2015-2026 | 27.1% vs 21.1% | 12.4% | -12.1% | 0.022% |
  | %R 2006-2026 | 27.3% (t +2.9) | 16.3% | -3.0% | 0.035% |
  | %R 2015-2026 | 23.8% vs 21.1% | 13.1% | -5.5% | 0.016% |

- With the signal one day late (stand-in for computing it before the close) break-even falls to
  0.015-0.03%/side. Market-on-close orders avoid the spread, but at IB's $0.35 minimum per order a
  $100k account trading ~40 positions a day pays ~0.014%/side - at break-even since 2015.
- **Verdict:** the short-term reversal exists stock by stock, but it has shrunk ~3x since the 1990s and
  now pays only for near-zero-cost execution. On the single QQQ ETF (section 12, paper trader) it needs
  ~1 trade every few days instead of ~40 a day, which is why the index version survives costs and the
  stock version does not.

## Overall conclusion so far
Factor tilts, Congress copying, sector rotation on real ETFs and insider buying all fail to reliably
beat a plain S&P 500 index fund after costs, using tradable instruments and no hindsight.

## Next steps
1. Paper-trade the Nasdaq dip rule (MOC orders at 3:50pm ET) for 3+ months; compare live fills to backtest.
2. Expand `congress.py` to the most-traded ~50-100 stocks for fair member rankings.
3. Paper-trade any candidate for 2-3 months before real money. Until one survives, a plain index fund
   (SPY/VOO) remains the benchmark to beat.
