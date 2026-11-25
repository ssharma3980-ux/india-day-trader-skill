#!/usr/bin/env python3
"""exit.py - India Exit Planner. Sets the stop and target BEFORE you enter.

Stop methods: range (opening range low or midpoint), pct (entry minus N%), atr (entry minus
N x 5-minute ATR), price (your own). Target: R-multiple of the risk (default 2R).
Rounds to the NSE tick (0.05), checks the stock's price band (circuit) when Yahoo has it,
and adds the intraday square-off time: Upstox squares off MIS/intraday positions near
15:15-15:20, so the plan exits by 15:10 unless you change "squareoff" in config.

  python3 exit.py SBIN --entry 812.40 --stop range
  python3 exit.py RELIANCE --entry 1450 --stop pct --stop-param 0.8 --target 2
  python3 exit.py INFY --entry 1600 --stop price --stop-param 1588 --save
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def plan(symbol, entry, method, param, target_r, bars, now, side="long", tick=0.05, squareoff="15:10",
         or_min=15):
    day = [b for b in m.session_bars(bars) if b["t"].date() == now.date()] or m.session_bars(bars)
    detail = ""
    if method == "range":
        orr = m.opening_range(day, or_min)
        if not orr:
            raise m.MarketError("no opening range in the bars; use --stop pct or price")
        raw = orr["low"] if param in (None, 0, 1) else (orr["high"] + orr["low"]) / 2
        if side == "short":
            raw = orr["high"] if param in (None, 0, 1) else (orr["high"] + orr["low"]) / 2
        detail = "opening range %.2f-%.2f (09:15-%s)" % (orr["low"], orr["high"], orr["end"])
    elif method == "pct":
        p = param or 1.0
        raw = entry * (1 - p / 100) if side == "long" else entry * (1 + p / 100)
        detail = "%.2f%% from entry" % p
    elif method == "atr":
        a = m.atr(day, 14)
        if not a:
            raise m.MarketError("not enough bars for ATR")
        k = param or 1.5
        raw = entry - k * a if side == "long" else entry + k * a
        detail = "%.1f x 5-min ATR %.2f" % (k, a)
    else:
        if param is None:
            raise m.MarketError("--stop price needs --stop-param PRICE")
        raw = param
        detail = "your price"
    stop = m.tick_round(raw, tick, "down" if side == "long" else "up")
    risk = (entry - stop) if side == "long" else (stop - entry)
    if risk <= 0:
        raise m.MarketError("stop %.2f is not on the losing side of entry %.2f" % (stop, entry))
    tgt = m.tick_round(entry + target_r * risk if side == "long" else entry - target_r * risk, tick,
                       "nearest")
    out = {"symbol": symbol, "side": side, "entry": entry, "stop": stop, "stop_detail": detail,
           "risk_per_share": round(risk, 2), "risk_pct": round(100 * risk / entry, 2),
           "target": tgt, "target_r": target_r, "time_exit": squareoff, "warnings": []}
    if out["risk_pct"] < 0.25:
        out["warnings"].append("stop is only %.2f%% away: normal noise can hit it" % out["risk_pct"])
    if out["risk_pct"] > 3:
        out["warnings"].append("stop is %.1f%% away, wide for a day trade" % out["risk_pct"])
    if day:
        hi, lo = max(b["h"] for b in day), min(b["l"] for b in day)
        out["day_range"] = [lo, hi]
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbol")
    p.add_argument("--entry", type=float, required=True)
    p.add_argument("--stop", choices=["range", "pct", "atr", "price"], default="range")
    p.add_argument("--stop-param", type=float)
    p.add_argument("--target", type=float, default=2.0, help="R multiple")
    p.add_argument("--side", choices=["long", "short"], default="long")
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--now")
    p.add_argument("--fixture")
    p.add_argument("--save", action="store_true", help="write trader/plan.json")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = m.config()
    now = m.now_ist(a.now)
    try:
        bars = [] if a.stop == "price" and not a.fixture else \
            m.yahoo_chart(m.yahoo_symbol(a.symbol), "1d", "5m", a.fixture)["bars"]
        r = plan(a.symbol.upper(), a.entry, a.stop, a.stop_param, a.target, bars, now, a.side,
                 cfg.get("tick_size", 0.05), cfg.get("squareoff", "15:10"), a.or_minutes)
    except m.MarketError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
    if a.side == "short":
        r["warnings"].append("intraday short: must be squared off today (no overnight shorts in cash)")
    if a.save:
        path = os.path.join(m.trader_dir(), "plan.json")
        pl = m.load_json(path, {}) or {}
        pl[r["symbol"]] = r
        m.save_json(path, pl)
    if a.json:
        print(json.dumps(r, indent=2))
        return 0
    print("%s %s plan" % (r["symbol"], r["side"]))
    print("  Entry   %.2f" % r["entry"])
    print("  Stop    %.2f  (%s; risk %.2f a share, %.2f%%)" % (r["stop"], r["stop_detail"], r["risk_per_share"], r["risk_pct"]))
    print("  Target  %.2f  (%.1fR)" % (r["target"], r["target_r"]))
    print("  Time    out by %s IST whatever happens (intraday square-off)" % r["time_exit"])
    for w in r["warnings"]:
        print("  WARNING " + w)
    print("Place the stop-loss order with the entry. A stop does not protect against a gap or an "
          "upper/lower circuit: the stock can trade straight past it.")
    if a.save:
        print("Saved to trader/plan.json. Next: /india-budget for the quantity.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
