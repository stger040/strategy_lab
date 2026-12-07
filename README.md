# strategy_lab

Evidence-first research on whether public, rules-based stock strategies beat simply
holding an S&P 500 index fund **after costs** — and on how members of Congress trade
relative to the S&P 500.

Nothing here places trades. It reads public data and prints tables.

## What's inside

| Module | What it answers | Data |
|---|---|---|
| `stratlab/factors.py` | Do momentum, profitability ("quality"), value, industry-momentum rotation and a 10-month trend filter beat the market, net of costs, over 1964–now, after the ideas were published (1994–now), and recently (2010–now)? | Ken French Data Library (free, survivorship-bias-free, back to 1926) |
| `stratlab/factors.py --robust` | Is industry momentum a fluke of one parameter choice? (sweeps # of industries held × lookback, on 10 and 49 industries) | Ken French |
| `stratlab/congress.py` | For every disclosed congressional trade in the given stocks: did the buy/sell beat SPY over 3/6/12 months, from the trade date and from the public filing date ("copycat")? Aggregated by member, party and chamber. | Alpha Vantage `CONGRESS_TRADES` + weekly adjusted prices |
| `stratlab/copytrade.py` | Walk-forward: rank members on past trades only, copy the top N from the filing date, compare with copying everyone | same as above |
| `stratlab/data.py` | Downloaders with on-disk caching under `data/` (git-ignored) | |

Findings so far are in [RESULTS.md](RESULTS.md).

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # add a free Alpha Vantage key (only needed for congress.py)
export $(grep -v '^#' .env | xargs)
```

## Run

```bash
python -m stratlab.factors               # main strategy table + current signal
python -m stratlab.factors --robust      # industry-momentum robustness sweep
python -m stratlab.congress NVDA MSFT AAPL AMZN GOOGL META   # congress vs SPY
```

`congress.py` costs 1 API call per stock for trades + 1 per stock for prices (+1 for SPY).
The Alpha Vantage free tier allows ~25 calls/day, so add a few stocks per day — everything
is cached, so earlier stocks are never re-fetched. Scored trades are written to
`data/results/congress_scored_trades.csv`.

## Ground rules

* Costs are always charged (see module docstrings). Results are monthly, signals use only
  information available at the time (no look-ahead).
* A strategy is only interesting if it holds up **after publication** and across
  parameter choices — not just in its best backtest.
* Never commit `.env`, API keys, or downloaded data.
