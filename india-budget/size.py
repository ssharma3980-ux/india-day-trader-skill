#!/usr/bin/env python3
"""size.py - India Budget Manager. Sizes a position to your capital and your max loss.

quantity = floor(max loss per trade / (entry - stop)), then capped by:
  - capital x intraday leverage (MIS margin; default 5x, SEBI peak-margin rules apply)
  - max share of capital in one stock (default 25% of buying power)
Shows full Indian charges (brokerage, STT, exchange, SEBI, stamp, GST) and the
breakeven move, and the real loss if the stop is hit (loss + charges).

Config trader/config.json:
  {"capital": 100000, "risk_per_trade_pct": 1, "leverage": 5, "max_position_pct": 25,
   "product": "intraday", "exchange": "NSE", "charges": {...overrides...}}

  python3 size.py SBIN --entry 812.40 --stop 806.10
  python3 size.py --from-plan SBIN            # entry/stop from trader/plan.json
  python3 size.py RELIANCE --entry 1450 --stop 1438 --capital 50000 --risk 500
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def size(entry, stop, target, capital, risk_rs, leverage, max_pos_pct, product, exchange, rates, side="long"):
    rps = abs(entry - stop)
    if rps <= 0:
        raise m.MarketError("entry and stop are the same price")
    lev = leverage if product == "intraday" else 1
    power = capital * lev
    q_risk = math.floor(risk_rs / rps)
    q_cap = math.floor(power * max_pos_pct / 100 / entry)
    qty = max(0, min(q_risk, q_cap))
    why = "risk" if q_risk <= q_cap else "position cap (%g%% of %s buying power)" % (max_pos_pct, m.inr(power, 0))
    out = {"entry": entry, "stop": stop, "qty": qty, "limited_by": why, "risk_per_share": round(rps, 2),
           "value": round(qty * entry, 2), "margin": round(qty * entry / lev, 2), "leverage": lev,
           "product": product, "exchange": exchange, "warnings": []}
    if qty == 0:
        out["warnings"].append("0 shares: one share risks %s, more than your %s limit" % (m.inr(rps), m.inr(risk_rs)))
        return out
    buy, sell = (entry, stop) if side == "long" else (stop, entry)
    c_stop = m.charges(buy, sell, qty, product, exchange, rates)
    out["loss_at_stop"] = round(rps * qty + c_stop["total"], 2)
    out["charges_at_stop"] = c_stop
    if target:
        b2, s2 = (entry, target) if side == "long" else (target, entry)
        c_t = m.charges(b2, s2, qty, product, exchange, rates)
        out["target"] = target
        out["profit_at_target"] = round(abs(target - entry) * qty - c_t["total"], 2)
        out["charges_at_target"] = c_t
    out["breakeven_move"] = c_stop["breakeven_move"]
    if c_stop["total"] > 0.2 * rps * qty:
        out["warnings"].append("charges are %.0f%% of the planned loss: the trade is too small for its costs"
                               % (100 * c_stop["total"] / (rps * qty)))
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbol", nargs="?")
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--from-plan")
    p.add_argument("--capital", type=float)
    p.add_argument("--risk", type=float, help="max loss per trade in rupees")
    p.add_argument("--product", choices=["intraday", "delivery"])
    p.add_argument("--exchange", choices=["NSE", "BSE"])
    p.add_argument("--side", choices=["long", "short"], default="long")
    p.add_argument("--save", action="store_true", help="append the order to trader/orders.json")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = m.config()
    sym = (a.from_plan or a.symbol or "").upper()
    entry, stop, target, side = a.entry, a.stop, a.target, a.side
    if a.from_plan:
        pl = (m.load_json(os.path.join(m.trader_dir(), "plan.json"), {}) or {}).get(sym)
        if not pl:
            print("ERROR: no plan for %s in trader/plan.json (run /india-exit --save)" % sym, file=sys.stderr)
            return 2
        entry, stop, target, side = pl["entry"], pl["stop"], pl.get("target"), pl.get("side", "long")
    if entry is None or stop is None:
        print("ERROR: need --entry and --stop (or --from-plan)", file=sys.stderr)
        return 2
    capital = a.capital or cfg.get("capital")
    if not capital:
        print("ERROR: set capital: --capital 100000 or \"capital\" in trader/config.json", file=sys.stderr)
        return 2
    risk = a.risk or capital * cfg.get("risk_per_trade_pct", 1.0) / 100
    product = a.product or cfg.get("product", "intraday")
    exch = a.exchange or cfg.get("exchange", "NSE")
    try:
        r = size(entry, stop, target, capital, risk, cfg.get("leverage", 5), cfg.get("max_position_pct", 25),
                 product, exch, cfg.get("charges"), side)
    except m.MarketError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
    r["symbol"], r["side"] = sym, side
    if a.save and r["qty"]:
        path = os.path.join(m.trader_dir(), "orders.json")
        orders = m.load_json(path, []) or []
        orders.append({"symbol": sym, "side": "BUY" if side == "long" else "SELL", "qty": r["qty"],
                       "entry": entry, "stop": stop, "target": target, "product": product, "exchange": exch,
                       "status": "planned"})
        m.save_json(path, orders)
    if a.json:
        print(json.dumps(r, indent=2))
        return 0
    print("%s: %d shares (%s %s, limited by %s)" % (sym, r["qty"], product, exch, r["limited_by"]))
    if r["qty"]:
        print("  Position value %s, margin needed about %s at %dx" % (m.inr(r["value"]), m.inr(r["margin"]), r["leverage"]))
        print("  Risk %s a share x %d = %s; with charges the loss at the stop is %s"
              % (m.inr(r["risk_per_share"]), r["qty"], m.inr(r["risk_per_share"] * r["qty"]), m.inr(r["loss_at_stop"])))
        c = r["charges_at_stop"]
        print("  Charges (round trip): brokerage %s, STT %s, exchange %s, SEBI %s, stamp %s, GST %s = %s"
              % tuple(m.inr(c[k]) for k in ("brokerage", "stt", "exchange", "sebi", "stamp", "gst", "total")))
        print("  Breakeven: the price must move %s a share just to cover charges" % m.inr(r["breakeven_move"]))
        if r.get("target"):
            print("  At the target %.2f: net profit %s" % (r["target"], m.inr(r["profit_at_target"])))
    for w in r["warnings"]:
        print("  WARNING " + w)
    print("Charges use Upstox's published rates; your contract note is the final word.")
    if a.save and r["qty"]:
        print("Added to trader/orders.json. Next: /india-risk checks it before any order.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
