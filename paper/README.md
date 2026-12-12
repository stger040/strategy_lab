# Paper trading: QQQ regime switching at 1.25x (Interactive Brokers paper account)

Runs on the EC2 server next to the arb bots, without touching them.

| Piece | What it does |
|---|---|
| `setup_ec2.sh` | one-time install: 2 GB swap, Xvfb, IB Gateway (stable, bundled Java), IBC, Python venv, systemd units |
| `ibgw-start.sh` | `ibgateway` service: logs IB Gateway into the **paper** account (IBC), API on 127.0.0.1:4002 |
| `signal_live.py` | today's signal, same code as the backtest (`stratlab.switching`), Yahoo prices |
| `trader.py --health` | `paper-health.timer` (Mon-Fri 9:00, 12:30, 15:25 ET): if the Gateway API does not answer, restarts the Gateway (it logs back in by itself); the trader also restarts it between retries. Events in `~/paper-logs/health.csv` |
| `trader.py` | `paper-trader.timer` (Mon-Fri 12:40 and 15:38 ET): acts only 10-25 min before that day's close; sends a market-on-close order to the target share count; refuses any non-paper (non-"DU") account |

Logs (on the server): `~/paper-logs/daily.csv` (signal, net liquidation value, orders), `fills.csv`, `trader.log`.

## Credentials (never in this repo)
Either AWS Systems Manager → Parameter Store (us-east-1):
`/strategy-lab/ib-paper/username` and `/strategy-lab/ib-paper/password` (SecureString),
or a file `~/ibc/credentials` on the server (chmod 600) with `IB_USER=...` and `IB_PASS=...`.

## Commands (on the server, as ubuntu)
    sudo systemctl enable --now ibgateway paper-trader.timer
    cd ~/strategy_lab && ~/paper-venv/bin/python -m paper.trader --status
    ~/paper-venv/bin/python -m paper.trader --force --dry-run     # compute + log now, no order
    tail ~/paper-logs/daily.csv

## Known differences from the backtest
- The signal uses the price ~20 min before the close (the backtest uses the close). IBS and dip are
  sensitive to this on days with a late move.
- Re-balances smaller than 5% of the account are skipped (the backtest re-levers daily).
- Real commissions, MOC fills and margin interest (paper approximates these).
