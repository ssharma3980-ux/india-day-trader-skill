#!/usr/bin/env python3
"""check.py - India Risk Manager. Checks every planned order against your limits and
BLOCKS anything over them. Writes the verdict into trader/orders.json ("risk": "pass"/"block");
/india-broker only sends orders marked pass.

Rules (trader/config.json "limits", defaults shown):
  max_loss_per_trade_pct 1      loss at stop (incl. charges) vs capital
  max_daily_loss_pct     3      today's realised loss + open risk; also stops trading for the day
  max_open_positions     3
  max_trades_per_day     5
  max_position_pct       25     of buying power
  no_entry_after         "14:45"
  no_entry_before        "09:30" (lets the opening volatility settle)
  require_stop           true
  min_reward_risk        1.5
  market must be open (or AMO explicitly allowed with --amo)
  F&O ban list: symbols you add to "ban_list" (NSE's securities-in-ban are F&O, but traders
  often avoid the stock too)

  python3 check.py                 # check trader/orders.json
  python3 check.py --pnl -1200     # tell it today's realised P&L so far
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402

DEFAULTS = {"max_loss_per_trade_pct": 1.0, "max_daily_loss_pct": 3.0, "max_open_positions": 3,
            "max_trades_per_day": 5, "max_position_pct": 25.0, "no_entry_after": "14:45",
            "no_entry_before": "09:30", "require_stop": True, "min_reward_risk": 1.5}


def check(orders, cfg, now, pnl_today=0.0, amo=False):
    lim = dict(DEFAULTS)
    lim.update(cfg.get("limits", {}))
    cap = cfg.get("capital")
    if not cap:
        raise m.MarketError("set \"capital\" in trader/config.json")
    lev = cfg.get("leverage", 5)
    st = m.market_status(now)
    hhmm = now.strftime("%H:%M")
    log = m.load_json(os.path.join(m.trader_dir(), "trades-today.json"), {}) or {}
    if log.get("date") != now.date().isoformat():
        log = {"date": now.date().isoformat(), "count": 0}
    open_pos = [o for o in orders if o.get("status") in ("sent", "filled", "open")]
    open_risk = sum(abs(o["entry"] - (o.get("stop") or o["entry"])) * o["qty"] for o in open_pos)
    results = []
    used_risk = open_risk
    n_open = len(open_pos)
    for o in orders:
        if o.get("status") != "planned":
            continue
        why = []
        if not st["open"] and not amo:
            why.append("NSE is %s (%s)" % (st["phase"], st.get("holiday") or st["weekday"]))
        if not st["calendar_known"]:
            why.append("no holiday calendar for %d in the tool: add NSE's dates to extra_holidays" % now.year)
        if st["open"] and hhmm > lim["no_entry_after"]:
            why.append("after the %s cut-off for new entries" % lim["no_entry_after"])
        if st["open"] and hhmm < lim["no_entry_before"]:
            why.append("before %s: let the opening range form" % lim["no_entry_before"])
        if lim["require_stop"] and not o.get("stop"):
            why.append("no stop-loss")
        rps = abs(o["entry"] - (o.get("stop") or o["entry"]))
        c = m.charges(o["entry"], o.get("stop") or o["entry"], o["qty"], o.get("product", "intraday"),
                      o.get("exchange", "NSE"), cfg.get("charges"))
        loss = rps * o["qty"] + c["total"]
        if loss > cap * lim["max_loss_per_trade_pct"] / 100:
            why.append("loss at stop %s is over %g%% of capital (%s)" % (m.inr(loss), lim["max_loss_per_trade_pct"],
                                                                      m.inr(cap * lim["max_loss_per_trade_pct"] / 100)))
        if -pnl_today + used_risk + loss > cap * lim["max_daily_loss_pct"] / 100:
            why.append("today's loss %s + open risk %s + this trade would exceed the %g%% daily limit (%s)"
                       % (m.inr(max(-pnl_today, 0)), m.inr(used_risk), lim["max_daily_loss_pct"],
                          m.inr(cap * lim["max_daily_loss_pct"] / 100)))
        if -pnl_today >= cap * lim["max_daily_loss_pct"] / 100:
            why.append("daily loss limit already hit: done for today")
        if n_open >= lim["max_open_positions"]:
            why.append("already %d open positions (max %d)" % (n_open, lim["max_open_positions"]))
        if log["count"] >= lim["max_trades_per_day"]:
            why.append("already %d trades today (max %d)" % (log["count"], lim["max_trades_per_day"]))
        val = o["entry"] * o["qty"]
        if val > cap * (lev if o.get("product", "intraday") == "intraday" else 1) * lim["max_position_pct"] / 100:
            why.append("position %s over %g%% of buying power" % (m.inr(val), lim["max_position_pct"]))
        if o.get("target") and rps:
            rr = abs(o["target"] - o["entry"]) / rps
            if rr < lim["min_reward_risk"]:
                why.append("reward:risk %.1f under %.1f" % (rr, lim["min_reward_risk"]))
        if o["symbol"].upper() in [s.upper() for s in cfg.get("ban_list", [])]:
            why.append("on your ban list")
        if o.get("side") == "SELL" and o.get("product") == "delivery":
            why.append("short sell in delivery is not allowed in the cash market")
        o["risk"] = "block" if why else "pass"
        o["risk_reasons"] = why
        o["loss_at_stop"] = round(loss, 2)
        if not why:
            used_risk += loss
            n_open += 1
        results.append(o)
    return st, results


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--orders", default=None)
    p.add_argument("--pnl", type=float, default=0.0, help="today's realised P&L in rupees")
    p.add_argument("--amo", action="store_true", help="allow after-market orders when closed")
    p.add_argument("--now")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    cfg = m.config()
    path = a.orders or os.path.join(m.trader_dir(), "orders.json")
    orders = m.load_json(path, None)
    if not orders:
        print("No planned orders in %s. Size one with /india-budget --save." % path)
        return 0
    try:
        st, res = check(orders, cfg, m.now_ist(a.now), a.pnl, a.amo)
    except m.MarketError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2
    m.save_json(path, orders)
    if a.json:
        print(json.dumps({"status": st, "checked": res}, indent=2, default=str))
        return 0
    print(m.status_line(st))
    for o in res:
        tag = "PASS " if o["risk"] == "pass" else "BLOCK"
        print("%s %s %s %d @ %.2f stop %s, loss at stop %s" % (tag, o["side"], o["symbol"], o["qty"], o["entry"],
                                                             o.get("stop"), m.inr(o["loss_at_stop"])))
        for w in o["risk_reasons"]:
            print("      - " + w)
    print("%d pass, %d blocked. Blocked orders are not sent. Change the plan, not the limits."
          % (sum(o["risk"] == "pass" for o in res), sum(o["risk"] == "block" for o in res)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
