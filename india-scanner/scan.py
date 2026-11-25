#!/usr/bin/env python3
"""scan.py - India Chart Scanner. Scans NSE stocks for day-trading setups.

Setups (all on NSE data from Yahoo Finance, symbols as RELIANCE.NS):
  orb       price above the opening range high (first 15 min, 09:15-09:30) on volume
  gap       opened 2%+ above/below yesterday's close and is holding the gap
  oversold  daily RSI(14) under 30 and today green (a bounce candidate)
  volume    today's volume so far already 1.5x+ its usual pace
  breakout  close above the 20-day high

Universe: --index nifty50 | niftynext50 | nifty100 | nifty200 | nifty500 (NSE's CSV),
--symbols A,B,C, or trader/watchlist.json ({"symbols": [...]}).
Liquidity filter: average daily turnover >= --min-turnover crore (default 10).

  python3 scan.py --index nifty50
  python3 scan.py --symbols RELIANCE,TCS,INFY --setups orb,gap
  python3 scan.py --index nifty200 --json > trader/scan.json
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def universe(args):
    if args.symbols:
        return [{"symbol": s.strip().upper()} for s in args.symbols.split(",") if s.strip()]
    if args.index:
        return m.index_members(args.index, args.index_fixture)
    wl = m.load_json(os.path.join(m.trader_dir(), "watchlist.json"), {}) or {}
    syms = wl.get("symbols") or []
    if not syms:
        raise m.MarketError("no symbols: pass --index nifty50, --symbols, or fill trader/watchlist.json")
    return [{"symbol": s.upper()} for s in syms]


def analyse(sym, daily, intra, now, args):
    d = [b for b in daily["bars"]]
    if len(d) < 21:
        return None
    today = now.date()
    days = m.by_day(m.session_bars(intra["bars"]))
    tb = days.get(today) or (days[max(days)] if days else [])
    hist = [b for b in d if b["t"].date() < (tb[0]["t"].date() if tb else today)]
    if len(hist) < 20:
        return None
    prev = hist[-1]["c"]
    turn = sum(b["c"] * b["v"] for b in hist[-20:]) / 20
    res = {"symbol": sym, "prev_close": prev, "avg_turnover": turn, "setups": [], "notes": []}
    if turn < args.min_turnover * 1e7:
        res["filtered"] = "avg turnover %s under %s cr" % (m.crore(turn), args.min_turnover)
        return res
    if not tb:
        res["notes"].append("no intraday bars today")
        closes = [b["c"] for b in hist]
        res["last"] = closes[-1]
        r = m.rsi(closes)
        res["rsi"] = r
        return res
    last = tb[-1]["c"]
    res["last"], res["chg_pct"] = last, 100 * (last / prev - 1)
    res["vwap"] = m.vwap(tb)
    closes = [b["c"] for b in hist] + [last]
    res["rsi"] = m.rsi(closes)
    want = set(args.setups.split(","))
    orr = m.opening_range(tb, args.or_minutes)
    if "orb" in want and orr and tb[-1]["t"].time().strftime("%H:%M") >= orr["end"]:
        after = [b for b in tb if b["t"].time().strftime("%H:%M") >= orr["end"]]
        if after and after[-1]["c"] > orr["high"]:
            vol_rate = sum(b["v"] for b in after) / len(after)
            or_rate = orr["volume"] / max(orr["bars"], 1)
            res["setups"].append("orb")
            res["notes"].append("above opening range high %.2f (range %.2f-%.2f), after-range volume %.1fx "
                                "the range's pace" % (orr["high"], orr["low"], orr["high"], vol_rate / or_rate if or_rate else 0))
    o = tb[0]["o"]
    gap = 100 * (o / prev - 1)
    if "gap" in want and abs(gap) >= args.gap:
        holding = (last >= o) if gap > 0 else (last <= o)
        if holding:
            res["setups"].append("gap-up" if gap > 0 else "gap-down")
            res["notes"].append("gapped %+.1f%% (open %.2f vs prev close %.2f) and holding" % (gap, o, prev))
    if "oversold" in want and res["rsi"] is not None:
        r_prev = m.rsi([b["c"] for b in hist])
        if r_prev is not None and r_prev < 30 and last > o:
            res["setups"].append("oversold")
            res["notes"].append("daily RSI was %.0f yesterday and today is green" % r_prev)
    if "volume" in want:
        avgv = sum(b["v"] for b in hist[-20:]) / 20
        mins = max(5, (tb[-1]["t"] - tb[0]["t"]).total_seconds() / 60 + 5)
        pace = sum(b["v"] for b in tb) / (mins / m.SESSION_MIN) if avgv else 0
        res["vol_pace"] = pace / avgv if avgv else None
        if res["vol_pace"] and res["vol_pace"] >= args.vol:
            res["setups"].append("volume")
            res["notes"].append("on pace for %.1fx its 20-day average volume" % res["vol_pace"])
    if "breakout" in want:
        hi20 = max(b["h"] for b in hist[-20:])
        if last > hi20:
            res["setups"].append("breakout")
            res["notes"].append("above the 20-day high %.2f" % hi20)
    return res


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--index")
    p.add_argument("--index-fixture", help=argparse.SUPPRESS)
    p.add_argument("--symbols")
    p.add_argument("--setups", default="orb,gap,oversold,volume,breakout")
    p.add_argument("--or-minutes", type=int, default=15)
    p.add_argument("--gap", type=float, default=2.0)
    p.add_argument("--vol", type=float, default=1.5)
    p.add_argument("--min-turnover", type=float, default=10.0, help="crore, 20-day average")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--now", help="YYYY-MM-DD HH:MM IST (replay)")
    p.add_argument("--fixtures", help="folder with SYMBOL-daily.json and SYMBOL-5m.json (tests)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--pause", type=float, default=0.25)
    a = p.parse_args(argv)
    m.config()
    now = m.now_ist(a.now)
    st = m.market_status(now)
    try:
        uni = universe(a)
    except m.MarketError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
    rows, errors = [], []
    for u in uni:
        ys = m.yahoo_symbol(u["symbol"])
        try:
            if a.fixtures:
                daily = m.yahoo_chart(ys, fixture=os.path.join(a.fixtures, u["symbol"] + "-daily.json"))
                intra = m.yahoo_chart(ys, fixture=os.path.join(a.fixtures, u["symbol"] + "-5m.json"))
            else:
                daily = m.yahoo_chart(ys, "3mo", "1d")
                intra = m.yahoo_chart(ys, "1d", "5m")
                time.sleep(a.pause)
            r = analyse(u["symbol"], daily, intra, now, a)
            if r:
                rows.append(r)
        except m.MarketError as e:
            errors.append("%s: %s" % (u["symbol"], e))
    hits = [r for r in rows if r.get("setups")]
    hits.sort(key=lambda r: (-len(r["setups"]), -abs(r.get("chg_pct") or 0)))
    if a.json:
        print(json.dumps({"status": st, "hits": hits[:a.limit], "scanned": len(rows), "errors": errors},
                         default=str, indent=2))
        return 0
    print(m.status_line(st))
    passed = [r for r in rows if not r.get("filtered")]
    print("Scanned %d of %d symbols; %d passed the liquidity filter (%s cr+ average turnover); %d setups.\n"
          % (len(rows), len(uni), len(passed), a.min_turnover, len(hits)))
    for r in hits[:a.limit]:
        print("%-12s %10s %+6.2f%%  RSI %-4s  [%s]" % (r["symbol"], "%.2f" % r["last"], r.get("chg_pct") or 0,
                                                     "%.0f" % r["rsi"] if r.get("rsi") is not None else "-",
                                                     ", ".join(r["setups"])))
        for n in r["notes"]:
            print("             - " + n)
    if errors:
        print("\nCould not fetch %d: %s" % (len(errors), "; ".join(errors[:5])))
    print("\nA setup is a reason to look, not a reason to buy. Next: /india-entry to time it, "
          "/india-exit to plan the stop.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
