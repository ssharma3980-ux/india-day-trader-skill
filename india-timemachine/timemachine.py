#!/usr/bin/env python3
"""timemachine.py - India Time Machine. Before you risk a rupee, replays the rest of the
session thousands of times and checks every past day the same setup fired.

Part 1, Monte Carlo: resamples the stock's own 5-minute returns from the last ~60 sessions
(block bootstrap, so streaky moves stay streaky), starting from the entry, until the stop,
the target, or the square-off time. 10,000 paths by default.
Part 2, history: every past session in the data where the setup fired (ORB: first close
above the opening range high after 09:30), with the same stop/target rules.
Costs: each outcome is net of Indian charges for the quantity you give (--qty).

  python3 timemachine.py SBIN --entry 812.4 --stop 806.1 --target 825
  python3 timemachine.py SBIN --from-plan --qty 79
  python3 timemachine.py RELIANCE --entry 1450 --stop 1438 --target 1474 --at 10:35 --paths 20000
"""
import argparse
import datetime as dt
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def returns_by_slot(days):
    """log-free simple returns of consecutive 5m bars, grouped by day."""
    out = []
    for d, bars in sorted(days.items()):
        r = []
        for i in range(1, len(bars)):
            r.append(bars[i]["c"] / bars[i - 1]["c"] - 1)
        if len(r) > 10:
            out.append(r)
    return out


def simulate(entry, stop, target, steps, rets_days, paths, block=6, seed=7, side="long"):
    rng = random.Random(seed)
    flat = [r for d in rets_days for r in d]
    if len(flat) < 50:
        raise m.MarketError("not enough 5-minute history to simulate")
    res = {"stop": 0, "target": 0, "time": 0, "time_pnl": []}
    for _ in range(paths):
        p = entry
        k = 0
        done = False
        while k < steps and not done:
            day = rng.choice(rets_days)
            j = rng.randrange(0, max(1, len(day) - block))
            for r in day[j:j + block]:
                p *= (1 + r)
                k += 1
                if (side == "long" and p <= stop) or (side == "short" and p >= stop):
                    res["stop"] += 1
                    done = True
                    break
                if (side == "long" and p >= target) or (side == "short" and p <= target):
                    res["target"] += 1
                    done = True
                    break
                if k >= steps:
                    break
        if not done:
            res["time"] += 1
            res["time_pnl"].append(p - entry if side == "long" else entry - p)
    return res


def history(days, or_min, stop_mode_pct, r_mult, squareoff):
    """ORB on every past day: entry at first close above OR high, stop at OR low, target r_mult R."""
    out = []
    for d, bars in sorted(days.items()):
        orr = m.opening_range(bars, or_min)
        if not orr:
            continue
        after = [b for b in bars if b["t"].strftime("%H:%M") >= max(orr["end"], "09:30")]
        trig = next((i for i, b in enumerate(after) if b["c"] > orr["high"]), None)
        if trig is None:
            continue
        e = after[trig]["c"]
        s = orr["low"] if stop_mode_pct is None else e * (1 - stop_mode_pct / 100)
        if s >= e:
            continue
        t = e + r_mult * (e - s)
        result, exit_p = "time", None
        for b in after[trig + 1:]:
            if b["t"].strftime("%H:%M") >= squareoff:
                exit_p = b["o"]
                break
            if b["l"] <= s:
                result, exit_p = "stop", s
                break
            if b["h"] >= t:
                result, exit_p = "target", t
                break
        if exit_p is None:
            exit_p = after[-1]["c"]
        out.append({"date": d.isoformat(), "entry": round(e, 2), "stop": round(s, 2), "target": round(t, 2),
                    "result": result, "r": round((exit_p - e) / (e - s), 2)})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbol")
    p.add_argument("--entry", type=float)
    p.add_argument("--stop", type=float)
    p.add_argument("--target", type=float)
    p.add_argument("--from-plan", action="store_true")
    p.add_argument("--qty", type=int, default=0)
    p.add_argument("--at", help="entry time HH:MM (default now, or 09:45 when closed)")
    p.add_argument("--paths", type=int, default=10000)
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--fixture")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = m.config()
    sym = a.symbol.upper()
    side = "long"
    if a.from_plan:
        pl = (m.load_json(os.path.join(m.trader_dir(), "plan.json"), {}) or {}).get(sym)
        if not pl:
            print("ERROR: no plan for %s in trader/plan.json" % sym, file=sys.stderr)
            return 2
        a.entry, a.stop, a.target, side = pl["entry"], pl["stop"], pl["target"], pl.get("side", "long")
    if None in (a.entry, a.stop, a.target):
        print("ERROR: need --entry, --stop and --target (or --from-plan)", file=sys.stderr)
        return 2
    squareoff = cfg.get("squareoff", "15:10")
    try:
        ch = m.yahoo_chart(m.yahoo_symbol(sym), "60d", "5m", a.fixture)
    except m.MarketError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
    days = m.by_day(m.session_bars(ch["bars"]))
    now = m.now_ist()
    at = a.at or (now.strftime("%H:%M") if m.market_status(now)["open"] else "09:45")
    h, mi = map(int, at.split(":"))
    sh, sm = map(int, squareoff.split(":"))
    steps = max(1, ((sh * 60 + sm) - (h * 60 + mi)) // 5)
    rd = returns_by_slot(days)
    sim = simulate(a.entry, a.stop, a.target, steps, rd, a.paths, seed=a.seed, side=side)
    n = a.paths
    risk = abs(a.entry - a.stop)
    reward = abs(a.target - a.entry)
    tp = sim["time_pnl"]
    avg_time = sum(tp) / len(tp) if tp else 0
    ev = (sim["target"] * reward - sim["stop"] * risk + sum(tp)) / n
    hist = history(days, a.or_minutes, None, reward / risk if risk else 2, squareoff)
    cost = None
    if a.qty:
        c = m.charges(a.entry, a.target, a.qty, "intraday", "NSE", cfg.get("charges"))
        cost = c["total"]
    out = {"symbol": sym, "sessions": len(days), "steps": steps, "paths": n,
           "p_target": sim["target"] / n, "p_stop": sim["stop"] / n, "p_time": sim["time"] / n,
           "avg_time_exit": avg_time, "ev_per_share": ev, "history": hist, "charges": cost}
    if a.json:
        print(json.dumps(out, indent=2))
        return 0
    print("%s: entry %.2f, stop %.2f, target %.2f (%.1fR), from %s to the %s square-off (%d five-minute bars)"
          % (sym, a.entry, a.stop, a.target, reward / risk if risk else 0, at, squareoff, steps))
    print("Built from %d sessions of %s's own 5-minute bars.\n" % (len(days), sym))
    print("Monte Carlo, %d paths:" % n)
    print("  target first  %5.1f%%" % (100 * out["p_target"]))
    print("  stop first    %5.1f%%" % (100 * out["p_stop"]))
    print("  neither, out at %s  %5.1f%% (average %+.2f a share)" % (squareoff, 100 * out["p_time"], avg_time))
    print("  expected value  %+.2f a share before charges%s" % (
        ev, "" if not a.qty else ", %s for %d shares after %s charges" % (m.inr(ev * a.qty - cost), a.qty, m.inr(cost))))
    be = risk / (risk + reward) if risk + reward else 0
    print("  (a %.1fR trade needs to win more than %.0f%% of decided trades to break even)" % (reward / risk if risk else 0, 100 * be))
    if hist:
        wins = sum(1 for x in hist if x["result"] == "target")
        stops = sum(1 for x in hist if x["result"] == "stop")
        avg_r = sum(x["r"] for x in hist) / len(hist)
        print("\nHistory: the opening-range breakout fired on %d of %d past sessions:" % (len(hist), len(days)))
        print("  target %d, stop %d, time exit %d; average %+.2fR a trade" % (wins, stops, len(hist) - wins - stops, avg_r))
        for x in hist[-8:]:
            print("   %s  in %.2f  stop %.2f  -> %-6s %+.2fR" % (x["date"], x["entry"], x["stop"], x["result"], x["r"]))
    print("\nThese are odds from the recent past, not a forecast. %d sessions is a small sample, "
          "and news days, results days and circuit days do not repeat on schedule." % len(days))
    return 0


if __name__ == "__main__":
    sys.exit(main())
