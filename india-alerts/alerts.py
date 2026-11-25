#!/usr/bin/env python3
"""alerts.py - India Price Alerts. Rings when a price, a stop, a target, a % move or a
market bell (09:15 open, 15:10 square-off warning, 15:30 close) hits.

Alerts live in trader/alerts.json:
  {"alerts": [
     {"id": "sbin-break", "symbol": "SBIN", "above": 820},
     {"id": "rel-stop",   "symbol": "RELIANCE", "below": 1438, "kind": "stop"},
     {"id": "tcs-move",   "symbol": "TCS", "move_pct": 2},
     {"id": "bell", "bell": ["open", "squareoff", "close"]}
  ]}
Stops and targets from trader/plan.json are added automatically (--with-plan).
Each alert rings once per day (state in trader/alerts-state.json).

  python3 alerts.py --check            # one pass
  python3 alerts.py --watch --every 60 # keep checking during market hours
  python3 alerts.py --add SBIN --above 820
  python3 alerts.py --quote SBIN,RELIANCE
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402

BELLS = {"open": "09:15", "squareoff": "15:10", "close": "15:30", "preopen": "09:00"}


def quote(sym, fixture_dir=None):
    ys = m.yahoo_symbol(sym)
    fx = os.path.join(fixture_dir, sym.upper() + "-5m.json") if fixture_dir else None
    ch = m.yahoo_chart(ys, "1d", "1m" if not fx else "5m", fx)
    meta = ch["meta"]
    bars = ch["bars"]
    price = meta.get("regularMarketPrice") or (bars[-1]["c"] if bars else None)
    if price is None:
        raise m.MarketError("no price for %s" % sym)
    return {"symbol": sym.upper(), "price": price, "prev_close": meta.get("chartPreviousClose") or meta.get("previousClose"),
            "time": bars[-1]["t"].strftime("%H:%M") if bars else "", "high": max((b["h"] for b in bars), default=None),
            "low": min((b["l"] for b in bars), default=None)}


def run(alerts, now, state, fixture_dir=None):
    day = now.date().isoformat()
    if state.get("date") != day:
        state.clear()
        state.update({"date": day, "rang": []})
    rings, quotes, errors = [], {}, []
    syms = sorted({a["symbol"].upper() for a in alerts if a.get("symbol")})
    st = m.market_status(now)
    if st["open"] or fixture_dir:
        for s in syms:
            try:
                quotes[s] = quote(s, fixture_dir)
            except m.MarketError as e:
                errors.append("%s: %s" % (s, e))
    hhmm = now.strftime("%H:%M")
    for a in alerts:
        aid = a.get("id") or json.dumps(a, sort_keys=True)
        if a.get("bell"):
            if not m.session(now.date()):
                continue
            for b in a["bell"]:
                key = "%s:%s" % (aid, b)
                t = BELLS.get(b, b)
                if hhmm >= t and key not in state["rang"] and hhmm <= _plus(t, 10):
                    msg = {"open": "NSE is open (09:15).", "squareoff": "15:10: close intraday positions now; "
                           "Upstox auto square-off is near.", "close": "NSE closed (15:30).",
                           "preopen": "Pre-open session started (09:00)."}.get(b, "Bell %s" % t)
                    rings.append({"id": key, "message": msg})
                    state["rang"].append(key)
            continue
        s = a["symbol"].upper()
        q = quotes.get(s)
        if not q or aid in state["rang"]:
            continue
        p = q["price"]
        hit = None
        if "above" in a and (p >= a["above"] or (q["high"] or 0) >= a["above"]):
            hit = "%s at %.2f: above your %s %.2f" % (s, p, a.get("kind", "level"), a["above"])
        if "below" in a and (p <= a["below"] or (q["low"] or 1e18) <= a["below"]):
            hit = "%s at %.2f: below your %s %.2f" % (s, p, a.get("kind", "level"), a["below"])
        if "move_pct" in a and q.get("prev_close"):
            mv = 100 * (p / q["prev_close"] - 1)
            if abs(mv) >= a["move_pct"]:
                hit = "%s moved %+.2f%% to %.2f (prev close %.2f)" % (s, mv, p, q["prev_close"])
        if hit:
            rings.append({"id": aid, "symbol": s, "message": hit})
            state["rang"].append(aid)
    return st, rings, quotes, errors


def _plus(hhmm, mins):
    h, mm = map(int, hhmm.split(":"))
    t = h * 60 + mm + mins
    return "%02d:%02d" % (t // 60, t % 60)


def plan_alerts():
    pl = m.load_json(os.path.join(m.trader_dir(), "plan.json"), {}) or {}
    out = []
    for s, p in pl.items():
        long_ = p.get("side", "long") == "long"
        out.append({"id": "%s-stop" % s, "symbol": s, ("below" if long_ else "above"): p["stop"], "kind": "stop"})
        if p.get("target"):
            out.append({"id": "%s-target" % s, "symbol": s, ("above" if long_ else "below"): p["target"],
                        "kind": "target"})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true")
    p.add_argument("--watch", action="store_true")
    p.add_argument("--every", type=int, default=60)
    p.add_argument("--with-plan", action="store_true")
    p.add_argument("--add")
    p.add_argument("--above", type=float)
    p.add_argument("--below", type=float)
    p.add_argument("--move", type=float)
    p.add_argument("--quote")
    p.add_argument("--now")
    p.add_argument("--fixtures")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    m.config()
    td = m.trader_dir()
    apath = os.path.join(td, "alerts.json")
    data = m.load_json(apath, {"alerts": []}) or {"alerts": []}
    if a.add:
        al = {"id": "%s-%s" % (a.add.lower(), len(data["alerts"]) + 1), "symbol": a.add.upper()}
        if a.above is not None:
            al["above"] = a.above
        if a.below is not None:
            al["below"] = a.below
        if a.move is not None:
            al["move_pct"] = a.move
        data["alerts"].append(al)
        m.save_json(apath, data)
        print("Added alert %s." % json.dumps(al))
        return 0
    if a.quote:
        for s in a.quote.split(","):
            try:
                q = quote(s.strip(), a.fixtures)
                chg = " (%+.2f%%)" % (100 * (q["price"] / q["prev_close"] - 1)) if q.get("prev_close") else ""
                print("%-12s %10.2f%s  %s IST" % (q["symbol"], q["price"], chg, q["time"]))
            except m.MarketError as e:
                print("%s: %s" % (s, e))
        return 0
    spath = os.path.join(td, "alerts-state.json")
    while True:
        now = m.now_ist(a.now)
        state = m.load_json(spath, {}) or {}
        alerts = data["alerts"] + (plan_alerts() if a.with_plan else [])
        st, rings, quotes, errors = run(alerts, now, state, a.fixtures)
        m.save_json(spath, state)
        if a.json:
            print(json.dumps({"status": st, "rings": rings, "errors": errors}, indent=2, default=str))
        else:
            print(m.status_line(st))
            for r in rings:
                print("\a*** ALERT: " + r["message"])
            if not rings:
                print("No alerts rang (%d watched%s)." % (len(alerts), ", market closed: prices not checked"
                                                           if not st["open"] and not a.fixtures else ""))
            for e in errors:
                print("  could not fetch " + e)
        if not a.watch or a.now:
            return 0
        if st["phase"] == "after close" or not m.session(now.date()):
            print("Market closed for the day; stopping.")
            return 0
        time.sleep(a.every)


if __name__ == "__main__":
    sys.exit(main())
