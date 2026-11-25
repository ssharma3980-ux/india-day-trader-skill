#!/usr/bin/env python3
"""entry.py - India Entry Timer. Watches 5-minute (or 1/15-minute) NSE bars and says the
moment a setup triggers: a CLOSED bar above the level, on enough volume, inside your
allowed entry window.

Setups:
  orb    close above the opening range high (09:15 + --or-minutes)
  level  close above --level PRICE
  vwap   close back above VWAP after trading below it

Only closed bars count: a 5-minute bar that started 10:20 closes at 10:25.
Entry window defaults: no entries before 09:30 or after 14:45 (config "entry_window").

  python3 entry.py TATAMOTORS
  python3 entry.py RELIANCE --setup level --level 1450
  python3 entry.py SBIN --watch          # re-checks every bar until it triggers or 14:45
"""
import argparse
import datetime as dt
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def evaluate(bars, now, setup, level, or_min, vol_x, window, interval_min):
    day = now.date()
    tb = [b for b in m.session_bars(bars) if b["t"].date() == day]
    res = {"setup": setup, "triggered": False, "bars": len(tb), "reason": ""}
    closed = [b for b in tb if b["t"] + dt.timedelta(minutes=interval_min) <= now]
    forming = tb[-1] if tb and tb[-1] not in closed else None
    if not closed:
        res["reason"] = "no closed bars yet today"
        return res
    orr = m.opening_range(closed, or_min)
    res["opening_range"] = orr
    if setup == "orb":
        if not orr or closed[-1]["t"].time().strftime("%H:%M") < orr["end"]:
            res["reason"] = "opening range still forming (ends %s)" % (orr["end"] if orr else "-")
            return res
        level = orr["high"]
        ref_vol = orr["volume"] / max(orr["bars"], 1)
        start = orr["end"]
    elif setup == "vwap":
        level = None
        ref_vol = sum(b["v"] for b in closed) / len(closed)
        start = "09:15"
    else:
        if level is None:
            raise m.MarketError("--setup level needs --level PRICE")
        ref_vol = sum(b["v"] for b in closed) / len(closed)
        start = "09:15"
    res["level"] = level
    w0, w1 = window
    prev_below = False
    for i, b in enumerate(closed):
        hhmm = b["t"].strftime("%H:%M")
        if hhmm < start:
            continue
        lv = m.vwap(closed[:i + 1]) if setup == "vwap" else level
        above = b["c"] > lv
        if setup == "vwap" and not above:
            prev_below = True
            continue
        if not above or (setup == "vwap" and not prev_below):
            continue
        if b["v"] < vol_x * ref_vol:
            res.setdefault("skipped", []).append("%s closed %.2f above %.2f but volume %.1fx (need %.1fx)"
                                                 % (hhmm, b["c"], lv, b["v"] / ref_vol if ref_vol else 0, vol_x))
            continue
        close_t = (b["t"] + dt.timedelta(minutes=interval_min)).strftime("%H:%M")
        if close_t < w0 or close_t > w1:
            res.setdefault("skipped", []).append("%s bar closed above but outside the entry window %s-%s"
                                                 % (hhmm, w0, w1))
            continue
        res.update(triggered=True, trigger_bar=hhmm, trigger_time=close_t, price=b["c"], level=round(lv, 2),
                   minutes_ago=int((now - b["t"]).total_seconds() // 60) - interval_min)
        res["last_close"] = closed[-1]["c"]
        res["reason"] = "the %s bar closed %.2f above %.2f" % (hhmm, b["c"], lv)
        return res
    lc = closed[-1]["c"]
    res["last_close"] = lc
    lv = m.vwap(closed) if setup == "vwap" else level
    res["reason"] = "not yet: last close %.2f (%s bar), %.2f %s %s %.2f" % (
        lc, closed[-1]["t"].strftime("%H:%M"), abs(lv - lc), "under" if lc <= lv else "over",
        "VWAP" if setup == "vwap" else "the level", lv)
    if forming:
        res["forming"] = "the %s bar is still forming (%.2f so far)" % (forming["t"].strftime("%H:%M"), forming["c"])
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbols", nargs="+")
    p.add_argument("--setup", choices=["orb", "level", "vwap"], default="orb")
    p.add_argument("--level", type=float)
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--interval", choices=["1m", "5m", "15m"], default="5m")
    p.add_argument("--vol", type=float, default=1.0, help="trigger bar volume vs reference (x)")
    p.add_argument("--now")
    p.add_argument("--fixture")
    p.add_argument("--watch", action="store_true")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = m.config()
    window = tuple(cfg.get("entry_window", ["09:30", "14:45"]))
    imin = int(a.interval[:-1])
    while True:
        now = m.now_ist(a.now)
        st = m.market_status(now)
        out = []
        for s in a.symbols:
            ys = m.yahoo_symbol(s)
            try:
                ch = m.yahoo_chart(ys, "1d", a.interval, a.fixture)
                r = evaluate(ch["bars"], now, a.setup, a.level, a.or_minutes, a.vol, window, imin)
            except m.MarketError as e:
                r = {"error": str(e)}
            r["symbol"] = s.upper()
            out.append(r)
        if a.json:
            print(json.dumps({"status": st, "results": out}, default=str, indent=2))
        else:
            print(m.status_line(st))
            for r in out:
                if r.get("error"):
                    print("%s: ERROR %s" % (r["symbol"], r["error"]))
                    continue
                orr = r.get("opening_range")
                if orr:
                    print("%s opening range 09:15-%s: high %.2f, low %.2f" % (r["symbol"], orr["end"], orr["high"], orr["low"]))
                if r["triggered"]:
                    print("TRIGGERED %s at %.2f: %s (closed %s, %d min ago). Last close %.2f."
                          % (r["symbol"], r["price"], r["reason"], r["trigger_time"], max(r["minutes_ago"], 0), r["last_close"]))
                    if r["minutes_ago"] > 15:
                        print("  That was a while ago; entering now is a different, later trade at a worse price.")
                    print("  Next: /india-exit for the stop and target, then /india-budget for the quantity.")
                else:
                    print("%s: %s" % (r["symbol"], r["reason"]))
                    if r.get("forming"):
                        print("  " + r["forming"] + "; it does not count until it closes.")
                for sk in r.get("skipped", [])[:3]:
                    print("  skipped: " + sk)
        if not a.watch or a.now or all(r.get("triggered") for r in out) or not st["open"] \
                or now.strftime("%H:%M") > window[1]:
            return 0
        time.sleep(60 * imin - now.second % (60 * imin) + 5)


if __name__ == "__main__":
    sys.exit(main())
