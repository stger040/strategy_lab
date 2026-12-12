"""Paper trader for the QQQ regime-switching system (1.25x), via IB Gateway on localhost.

    python -m paper.trader                 # normal run (acts only 10-25 min before today's close)
    python -m paper.trader --dry-run       # compute + log, no order
    python -m paper.trader --force         # ignore the time window (testing; still paper-only)
    python -m paper.trader --status        # account, position, recent log

Each run:
  1. connects to IB Gateway (127.0.0.1:4002) and REFUSES to continue unless every account is a paper
     account (IB paper account ids start with "DU");
  2. reads today's session close for QQQ from IB (handles holidays and 1pm half-days);
  3. logs the fills of earlier market-on-close orders and today's net liquidation value;
  4. computes the signal (paper/signal_live.py) and the target share count =
     floor(target exposure x net liquidation / price);
  5. sends a market-on-close (MOC) order for the difference, unless it is under 5% of the account
     (avoids paying costs for tiny leverage re-balances).
Logs (CSV) go to $PAPER_LOG_DIR (default ~/paper-logs), never into the repo.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from ib_async import IB, Order, Stock

ET, CT = ZoneInfo("America/New_York"), ZoneInfo("America/Chicago")
LOG = Path(os.environ.get("PAPER_LOG_DIR", Path.home() / "paper-logs"))
MIN_TRADE = 0.05            # skip re-balances smaller than 5% of net liquidation
WINDOW = (10, 25)           # act only this many minutes before the close (MOC cutoff is 10 min before)


def log(name: str, row: dict) -> None:
    LOG.mkdir(parents=True, exist_ok=True)
    p = LOG / f"{name}.csv"
    new = not p.exists()
    with p.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def say(msg: str) -> None:
    print(f"{dt.datetime.now(CT):%Y-%m-%d %H:%M:%S %Z}  {msg}", flush=True)


def session_close(ib: IB, c: Stock, now: dt.datetime) -> dt.datetime | None:
    """Today's regular-session close from IB's liquidHours, or None if the market is closed today."""
    cd = ib.reqContractDetails(c)[0]
    tz = ZoneInfo(cd.timeZoneId) if cd.timeZoneId else ET
    today = now.astimezone(tz).strftime("%Y%m%d")
    for seg in cd.liquidHours.split(";"):
        if seg.startswith(today):
            if "CLOSED" in seg:
                return None
            end = seg.split("-")[-1]                      # e.g. 20261208:1600
            return dt.datetime.strptime(end, "%Y%m%d:%H%M").replace(tzinfo=tz)
    return None


def paper_only(ib: IB) -> str:
    accts = ib.managedAccounts()
    if not accts or not all(a.startswith("DU") for a in accts):
        say(f"REFUSING: connected accounts {accts} are not all paper (DU...) accounts.")
        ib.disconnect()
        sys.exit(2)
    return accts[0]


def net_liq(ib: IB, acct: str) -> float:
    for v in ib.accountSummary(acct):
        if v.tag == "NetLiquidation" and v.currency in ("USD", "BASE", ""):
            return float(v.value)
    raise RuntimeError("NetLiquidation not available")


def held(ib: IB, acct: str, symbol: str) -> int:
    return int(sum(p.position for p in ib.positions(acct) if p.contract.symbol == symbol))


def record_fills(ib: IB) -> None:
    seen = set()
    p = LOG / "fills.csv"
    if p.exists():
        with p.open() as f:
            seen = {r["execId"] for r in csv.DictReader(f)}
    for fl in ib.reqExecutions():
        e = fl.execution
        if e.execId in seen:
            continue
        log("fills", {"execId": e.execId, "time_ct": fl.time.astimezone(CT).strftime("%Y-%m-%d %H:%M:%S"),
                      "symbol": fl.contract.symbol, "side": e.side, "shares": e.shares, "price": e.price,
                      "commission": getattr(fl.commissionReport, "commission", "")})


def restart_gateway(reason: str) -> None:
    """Restart the ibgateway service (IBC logs back in to paper by itself) and wait for it to come up.
    Needs the narrow sudoers rule installed by setup_ec2.sh."""
    say(f"RESTARTING IB Gateway: {reason}")
    log("health", {"time_ct": dt.datetime.now(CT).strftime("%Y-%m-%d %H:%M:%S"), "event": "restart",
                   "detail": reason[:200]})
    subprocess.run(["sudo", "-n", "/usr/bin/systemctl", "restart", "ibgateway"], check=True, timeout=90)
    time.sleep(90)


def probe(port: int) -> str | None:
    """None if the Gateway answers API requests for a paper account, else the error."""
    ib = IB()
    ib.RequestTimeout = 20
    try:
        ib.connect("127.0.0.1", port, clientId=900 + os.getpid() % 90, timeout=20)
        accts = ib.managedAccounts()
        if not accts or not all(x.startswith("DU") for x in accts):
            return f"not a paper account: {accts}"
        net_liq(ib, accts[0])
        return None
    except Exception as e:                                   # noqa: BLE001 - any failure = unhealthy
        return f"{type(e).__name__}: {e}"
    finally:
        ib.disconnect()


def health(port: int) -> None:
    """Check the Gateway; restart it once if it does not answer. Run by the timer before each trading run."""
    err = probe(port)
    if err is None:
        say("health: Gateway OK"); return
    restart_gateway(f"health check failed: {err}")
    err = probe(port)
    log("health", {"time_ct": dt.datetime.now(CT).strftime("%Y-%m-%d %H:%M:%S"),
                   "event": "ok after restart" if err is None else "STILL FAILING", "detail": (err or "")[:200]})
    say("health: Gateway OK after restart" if err is None else f"health: STILL FAILING after restart: {err}")
    if err:
        sys.exit(1)


def main() -> None:
    """Retry wrapper: a stuck or refused Gateway connection must never hang the run (it blocks the next
    timer run) or silently skip a day. After a failed attempt the Gateway is restarted, then the run is
    retried; each attempt re-checks the time window and already-working orders."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", default="QQQ")
    ap.add_argument("--leverage", type=float, default=1.25)
    ap.add_argument("--port", type=int, default=4002)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--health", action="store_true", help="check the Gateway, restart it if it does not answer")
    a = ap.parse_args()
    if a.health:
        return health(a.port)
    for attempt in range(1, 4):
        try:
            return run(a)
        except (ConnectionError, TimeoutError, OSError) as e:
            say(f"attempt {attempt} failed: {type(e).__name__}: {e}")
            if attempt < 3:
                try:
                    restart_gateway(f"trader attempt {attempt} failed: {type(e).__name__}: {e}")
                except Exception as r:                       # noqa: BLE001
                    say(f"Gateway restart failed: {r}"); time.sleep(45)
    say("GIVING UP after 3 attempts")
    sys.exit(1)


def run(a: argparse.Namespace) -> None:
    ib = IB()
    ib.RequestTimeout = 30                       # requests raise instead of waiting forever
    ib.connect("127.0.0.1", a.port, clientId=100 + os.getpid() % 800, timeout=30)
    acct = paper_only(ib)
    c = Stock(a.symbol, "SMART", "USD", primaryExchange="NASDAQ")
    ib.qualifyContracts(c)
    now = dt.datetime.now(ET)

    if a.status:
        say(f"account {acct}  net liq ${net_liq(ib, acct):,.0f}  {a.symbol} shares {held(ib, acct, a.symbol)}")
        for o in ib.openTrades():
            say(f"open order: {o.order.action} {o.order.totalQuantity} {o.contract.symbol} {o.order.orderType} "
                f"{o.orderStatus.status}")
        ib.disconnect()
        return

    close = session_close(ib, c, now)
    if close is None:
        say("market closed today - nothing to do"); ib.disconnect(); return
    mins = (close - now).total_seconds() / 60
    if mins < 0 and not a.force:                 # after the close: record fills + end-of-day value
        record_fills(ib)
        log("eod", {"date": now.date().isoformat(), "net_liq": round(net_liq(ib, acct), 2),
                    "shares": held(ib, acct, a.symbol)})
        say("after close: fills and end-of-day value recorded"); ib.disconnect(); return
    if not (WINDOW[0] <= mins <= WINDOW[1]) and not a.force:
        say(f"{mins:.0f} min to the close - outside the {WINDOW} window, nothing to do"); ib.disconnect(); return

    record_fills(ib)
    nl = net_liq(ib, acct)
    cur = held(ib, acct, a.symbol)

    from .signal_live import target
    s = target(a.symbol, a.leverage)
    if s["date"] != now.date():
        say(f"Yahoo's last bar is {s['date']}, not today - stale data, NOT trading"); ib.disconnect(); sys.exit(1)
    want = math.floor(s["exposure"] * nl / s["price"])
    delta = want - cur
    trade = abs(delta) * s["price"] >= MIN_TRADE * nl or (want == 0 and cur != 0)
    action = ("BUY" if delta > 0 else "SELL") if (trade and delta) else "NONE"
    status = "dry-run" if a.dry_run else "-"

    working = [t for t in ib.reqAllOpenOrders() if t.contract.symbol == a.symbol]
    if working and action != "NONE":
        status = f"skipped: {len(working)} order(s) already working"
        action = "NONE"
    if action != "NONE" and not a.dry_run:
        o = Order(action=action, totalQuantity=abs(delta), orderType="MOC", tif="DAY", account=acct)
        t = ib.placeOrder(c, o)
        ib.sleep(3)
        status = t.orderStatus.status
    say(f"{a.symbol} {s['price']:.2f}  regime={s['regime']}  strategy={s['strategy']}  exposure={s['exposure']:.2f}x  "
        f"net liq ${nl:,.0f}  held {cur} -> target {want}  order {action} {abs(delta) if action != 'NONE' else 0} "
        f"MOC [{status}]")
    log("daily", {"date": now.date().isoformat(), "time_ct": dt.datetime.now(CT).strftime("%H:%M:%S"),
                  "account": acct, "net_liq": round(nl, 2), "price_at_signal": round(s["price"], 2),
                  "regime": s["regime"], "strategy": s["strategy"], "exposure": s["exposure"],
                  "held": cur, "target": want, "action": action, "qty": abs(delta) if action != "NONE" else 0,
                  "order_status": status, "mapping": str(s["mapping"])})
    ib.disconnect()


if __name__ == "__main__":
    main()
