#!/usr/bin/env python3
"""ticket.py - India Order Executor for Upstox. PAPER BY DEFAULT.

Sends only orders that /india-risk marked "pass" in trader/orders.json, and only after the
user types the exact confirmation for that order. Three modes:
  paper    (default) records a simulated fill in trader/paper-ledger.json. No network.
  sandbox  Upstox's sandbox (https://api-sandbox.upstox.com), sandbox token
  live     real money: needs --live, UPSTOX_ACCESS_TOKEN, and --confirm "YES BUY 25 SBIN"

Each order goes as an entry order; after the fill, --stop-for places the stop-loss (SL-M)
at the exchange with its own typed confirmation. Upstox instrument keys are NSE_EQ|<ISIN>; the tool looks the ISIN
up from NSE's equity list (or pass --isin).

Upstox access tokens expire every day around 03:30 IST: log in to the Upstox developer app
each morning and set UPSTOX_ACCESS_TOKEN. Never paste the token into chat.

  python3 ticket.py --list
  python3 ticket.py --send 0                                   # paper fill of order #0
  python3 ticket.py --send 0 --live --confirm "YES BUY 25 SBIN"
  python3 ticket.py --positions --live
"""
import argparse
import csv
import io
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402

HOSTS = {"live": "https://api-hft.upstox.com", "sandbox": "https://api-sandbox.upstox.com"}
READ_HOST = {"live": "https://api.upstox.com", "sandbox": "https://api-sandbox.upstox.com"}
EQUITY_LIST = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"


def isin_for(symbol, cache_dir, fixture=None):
    cache = os.path.join(cache_dir, "isin.json")
    table = m.load_json(cache, {}) or {}
    if symbol in table:
        return table[symbol]
    text = open(fixture, encoding="utf-8").read() if fixture else m.http_get(EQUITY_LIST)
    for row in csv.DictReader(io.StringIO(text)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if row.get("SYMBOL"):
            table[row["SYMBOL"]] = row.get("ISIN NUMBER")
    m.save_json(cache, table)
    if symbol not in table:
        raise m.MarketError("no ISIN for %s in NSE's equity list (pass --isin)" % symbol)
    return table[symbol]


def payloads(o, isin):
    key = "NSE_EQ|%s" % isin if o.get("exchange", "NSE") == "NSE" else "BSE_EQ|%s" % isin
    prod = "I" if o.get("product", "intraday") == "intraday" else "D"
    side = o.get("side", "BUY")
    entry = {"quantity": int(o["qty"]), "product": prod, "validity": "DAY",
             "price": round(o["entry"], 2) if o.get("order_type", "LIMIT") == "LIMIT" else 0,
             "tag": "india-trader", "instrument_token": key, "order_type": o.get("order_type", "LIMIT"),
             "transaction_type": side, "disclosed_quantity": 0, "trigger_price": 0, "is_amo": bool(o.get("amo"))}
    stop = None
    if o.get("stop"):
        stop = dict(entry, order_type="SL-M", price=0, trigger_price=round(o["stop"], 2),
                    transaction_type="SELL" if side == "BUY" else "BUY", tag="india-trader-stop")
    return entry, stop


def upstox(mode, path, body=None, token=None, read=False):
    host = (READ_HOST if read else HOSTS)[mode]
    req = urllib.request.Request(host + path, data=json.dumps(body).encode() if body is not None else None,
                                 method="POST" if body is not None else "GET",
                                 headers={"Content-Type": "application/json", "Accept": "application/json",
                                          "Authorization": "Bearer " + token})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise m.MarketError("Upstox answered HTTP %d: %s" % (e.code, e.read().decode()[:300]))
    except urllib.error.URLError as e:
        raise m.MarketError("could not reach Upstox: %s" % e.reason)


def confirm_text(o):
    return "YES %s %d %s" % (o.get("side", "BUY"), int(o["qty"]), o["symbol"].upper())


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list", action="store_true")
    p.add_argument("--send", type=int, help="index in trader/orders.json")
    p.add_argument("--live", action="store_true")
    p.add_argument("--sandbox", action="store_true")
    p.add_argument("--confirm", default="")
    p.add_argument("--isin")
    p.add_argument("--no-stop", action="store_true")
    p.add_argument("--stop-for", type=int, help="place the SL-M stop for a sent order after it fills")
    p.add_argument("--positions", action="store_true")
    p.add_argument("--equity-fixture", help=argparse.SUPPRESS)
    p.add_argument("--now")
    a = p.parse_args(argv)
    cfg = m.config()
    td = m.trader_dir()
    path = os.path.join(td, "orders.json")
    orders = m.load_json(path, []) or []
    mode = "live" if a.live else "sandbox" if a.sandbox else "paper"
    token = os.environ.get("UPSTOX_SANDBOX_TOKEN" if mode == "sandbox" else "UPSTOX_ACCESS_TOKEN", "")
    if a.positions:
        if mode == "paper":
            print(json.dumps(m.load_json(os.path.join(td, "paper-ledger.json"), []), indent=2))
            return 0
        if not token:
            print("ERROR: set UPSTOX_ACCESS_TOKEN", file=sys.stderr)
            return 2
        print(json.dumps(upstox(mode, "/v2/portfolio/short-term-positions", token=token, read=True), indent=2))
        return 0
    if a.stop_for is not None:
        o = orders[a.stop_for]
        need = "YES STOP %d %s" % (int(o["qty"]), o["symbol"].upper())
        if o.get("status") != "sent" or mode == "paper":
            print("REFUSED: --stop-for is for a live/sandbox order already sent")
            return 3
        if a.confirm.strip() != need:
            print('To place the stop, the user must type exactly: %s' % need)
            return 4
        isin = a.isin or isin_for(o["symbol"].upper(), td, a.equity_fixture)
        _, s = payloads(o, isin)
        r2 = upstox(mode, "/v2/order/place", s, token)
        o["upstox_stop_id"] = (r2.get("data") or {}).get("order_id")
        m.save_json(path, orders)
        print("Sent SL-M stop at %.2f: %s" % (s["trigger_price"], json.dumps(r2)))
        return 0
    if a.list or a.send is None:
        for i, o in enumerate(orders):
            print("#%d %-8s %s %d %s @ %.2f stop %s target %s  risk:%s" % (
                i, o.get("status"), o.get("side"), o["qty"], o["symbol"], o["entry"], o.get("stop"),
                o.get("target"), o.get("risk", "unchecked")))
        if not orders:
            print("No orders. /india-budget --save adds one.")
        print("Mode would be %s. Paper is the default." % mode.upper())
        return 0
    if not 0 <= a.send < len(orders):
        print("ERROR: no order #%d" % a.send, file=sys.stderr)
        return 2
    o = orders[a.send]
    if o.get("risk") != "pass":
        print("REFUSED: order #%d is not marked pass by /india-risk (%s). Run check.py first."
              % (a.send, o.get("risk", "unchecked")))
        return 3
    if o.get("status") != "planned":
        print("REFUSED: order #%d is already %s" % (a.send, o.get("status")))
        return 3
    now = m.now_ist(a.now)
    st = m.market_status(now)
    if not st["open"] and not o.get("amo"):
        print("REFUSED: %s" % m.status_line(st))
        return 3
    if mode == "paper":
        ledger = m.load_json(os.path.join(td, "paper-ledger.json"), []) or []
        ledger.append({"time": now.strftime("%Y-%m-%d %H:%M"), "symbol": o["symbol"], "side": o["side"],
                       "qty": o["qty"], "price": o["entry"], "stop": o.get("stop"), "target": o.get("target"),
                       "product": o.get("product", "intraday")})
        m.save_json(os.path.join(td, "paper-ledger.json"), ledger)
        o["status"] = "filled"
        o["mode"] = "paper"
        m.save_json(path, orders)
        log = m.load_json(os.path.join(td, "trades-today.json"), {}) or {}
        if log.get("date") != now.date().isoformat():
            log = {"date": now.date().isoformat(), "count": 0}
        log["count"] += 1
        m.save_json(os.path.join(td, "trades-today.json"), log)
        print("PAPER fill: %s %d %s @ %.2f, stop %s, target %s. No real order was placed."
              % (o["side"], o["qty"], o["symbol"], o["entry"], o.get("stop"), o.get("target")))
        return 0
    need = confirm_text(o)
    if a.confirm.strip() != need:
        try:
            isin = a.isin or isin_for(o["symbol"].upper(), td, a.equity_fixture)
            e, s = payloads(o, isin)
            print("Order ticket (%s, NOT sent):" % mode.upper())
            print(json.dumps({"entry": e, "stop_loss_after_fill (sent with --stop-for)": None if a.no_stop else s}, indent=2))
        except m.MarketError as err:
            print("Could not build the ticket yet: %s" % err)
        print('\nTo send it, the user must type exactly: %s\nThen run again with --confirm "%s"' % (need, need))
        return 4
    if not token:
        print("ERROR: set UPSTOX_ACCESS_TOKEN (live) or UPSTOX_SANDBOX_TOKEN (sandbox) in the environment",
              file=sys.stderr)
        return 2
    isin = a.isin or isin_for(o["symbol"].upper(), td, a.equity_fixture)
    e, s = payloads(o, isin)
    r1 = upstox(mode, "/v2/order/place", e, token)
    o["status"], o["mode"], o["upstox_order_id"] = "sent", mode, (r1.get("data") or {}).get("order_id")
    print("Sent entry to Upstox (%s): %s" % (mode, json.dumps(r1)))
    if s and not a.no_stop:
        print("The stop is NOT sent yet: an SL-M sell placed before the entry fills could open a short. "
              "Once the Upstox app shows the fill, run --stop-for %d --confirm \"YES STOP %d %s\"." % (
                  a.send, int(o["qty"]), o["symbol"].upper()))
    m.save_json(path, orders)
    print("Check the Upstox app's order book for the fill. A limit order may not fill.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
