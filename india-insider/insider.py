#!/usr/bin/env python3
"""insider.py - India Insider & Big-Money Tracker (the Indian answer to the Pelosi tracker).

India does not publish politicians' trades, so this reads what IS disclosed:
  insider   SEBI PIT Regulations disclosures on NSE: promoters, directors, KMP buying or
            selling their own company's shares (within 2 trading days of the trade)
            https://www.nseindia.com/api/corporates-pit
  bulk      NSE bulk deals (one client trading > 0.5% of a company's shares in a day)
            https://archives.nseindia.com/content/equities/bulk.csv
  block     NSE block deals (trades of Rs 10 crore+ in the block window)
            https://archives.nseindia.com/content/equities/block.csv
Also flags promoter pledges (acqMode contains "Pledge").

  python3 insider.py --insider --days 7
  python3 insider.py --insider SBIN TATAMOTORS --days 90
  python3 insider.py --bulk --block
  python3 insider.py --insider --min-value 1   # only trades of Rs 1 crore and up
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except (TypeError, ValueError):
        return None


def insider(sess, symbols, days, now):
    frm, to = (now - dt.timedelta(days=days)).strftime("%d-%m-%Y"), now.strftime("%d-%m-%Y")
    out = []
    targets = symbols or [None]
    for s in targets:
        url = "https://www.nseindia.com/api/corporates-pit?index=equities&from_date=%s&to_date=%s" % (frm, to)
        if s:
            url += "&symbol=" + urllib.parse.quote(s)
        data = sess.get(url)
        rows = data if isinstance(data, list) else data.get("data", [])
        for r in rows:
            out.append({"symbol": r.get("symbol"), "company": r.get("company"), "who": r.get("acqName"),
                        "category": r.get("personCategory"), "type": r.get("tdpTransactionType") or r.get("acqMode"),
                        "mode": r.get("acqMode"), "qty": num(r.get("secAcq")), "value": num(r.get("secVal")),
                        "from": r.get("acqfromDt"), "to": r.get("acqtoDt"), "disclosed": r.get("intimDt") or r.get("date"),
                        "after_pct": num(r.get("afterAcqSharesPer")), "link": r.get("xbrl") or ""})
    return out


def deals(kind, fixture=None):
    text = open(fixture, encoding="utf-8").read() if fixture else \
        m.http_get("https://archives.nseindia.com/content/equities/%s.csv" % kind)
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
        price = num(row.get("Trade Price / Wght. Avg. Price") or row.get("Trade Price"))
        qty = num(row.get("Quantity Traded"))
        out.append({"date": row.get("Date"), "symbol": row.get("Symbol"), "name": row.get("Security Name"),
                    "client": row.get("Client Name"), "side": row.get("Buy/Sell"), "qty": qty, "price": price,
                    "value": qty * price if qty and price else None, "kind": kind})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbols", nargs="*")
    p.add_argument("--insider", action="store_true")
    p.add_argument("--bulk", action="store_true")
    p.add_argument("--block", action="store_true")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--min-value", type=float, default=0, help="crore")
    p.add_argument("--fixture-bulk", help=argparse.SUPPRESS)
    p.add_argument("--fixture-block", help=argparse.SUPPRESS)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    m.config()
    if not (a.insider or a.bulk or a.block):
        a.insider = a.bulk = a.block = True
    now = m.now_ist()
    syms = [s.upper() for s in a.symbols]
    report = {"insider": [], "bulk": [], "block": [], "errors": []}
    if a.insider:
        try:
            report["insider"] = insider(m.NSESession(), syms, a.days, now)
        except m.MarketError as e:
            report["errors"].append(str(e))
    for k in ("bulk", "block"):
        if getattr(a, k):
            try:
                report[k] = deals(k, getattr(a, "fixture_" + k))
            except m.MarketError as e:
                report["errors"].append(str(e))
    minv = a.min_value * 1e7
    for k in ("insider", "bulk", "block"):
        report[k] = [r for r in report[k] if (not syms or (r.get("symbol") or "").upper() in syms)
                     and (not minv or (r.get("value") or 0) >= minv)]
        report[k].sort(key=lambda r: -(r.get("value") or 0))
    if a.json:
        print(json.dumps(report, indent=2))
        return 0
    if a.insider:
        rows = report["insider"]
        print("Insider trades (SEBI PIT disclosures on NSE), last %d days: %d" % (a.days, len(rows)))
        for r in rows[:25]:
            pledge = "  PLEDGE" if "pledg" in (r.get("mode") or "").lower() else ""
            print("  %-12s %-6s %-28s %-22s %12s  %s  (%s)%s" % (
                r["symbol"], (r["type"] or "")[:6], (r["who"] or "")[:28], (r["category"] or "")[:22],
                m.crore(r["value"]), "%s sh" % format(int(r["qty"]), ",") if r["qty"] else "",
                r.get("disclosed") or "", pledge))
    for k, label in (("bulk", "Bulk deals"), ("block", "Block deals")):
        if getattr(a, k):
            rows = report[k]
            print("\n%s (NSE, latest session file): %d" % (label, len(rows)))
            for r in rows[:20]:
                print("  %s  %-12s %-4s %-34s %14s @ %s" % (r["date"], r["symbol"], r["side"], (r["client"] or "")[:34],
                                                         m.crore(r["value"]), r["price"]))
    for e in report["errors"]:
        print("\n(source unavailable: %s)" % e)
    print("\nA promoter buying is information, not a signal to copy. Disclosures arrive up to 2 trading "
          "days after the trade; the price may already have moved.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
