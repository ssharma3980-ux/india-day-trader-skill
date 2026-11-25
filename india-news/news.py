#!/usr/bin/env python3
"""news.py - India News Monitor. Pulls breaking news and exchange filings for the stocks
you watch, and flags what tends to move a stock.

Sources (free, no key):
  NSE corporate announcements  https://www.nseindia.com/api/corporate-announcements
                               (results, board meetings, orders won, pledges, resignations...)
  Yahoo Finance headlines RSS  https://feeds.finance.yahoo.com/rss/2.0/headline?s=SBIN.NS
  Google News RSS (India)      https://news.google.com/rss/search?q=...&hl=en-IN&gl=IN&ceid=IN:en
Plus today's price move from Yahoo so a headline can be matched to a move.

Flags (keywords): results, order/contract win, merger/acquisition, block/bulk deal, SEBI,
pledge, resignation, fund raise/QIP, buyback, dividend/bonus/split, rating, downgrade/upgrade,
fire/plant shutdown, GST/tax notice.

  python3 news.py SBIN RELIANCE
  python3 news.py --watchlist --hours 24
  python3 news.py TATAMOTORS --no-nse      # skip nseindia.com (if it blocks your network)
"""
import argparse
import datetime as dt
import email.utils
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402

FLAGS = [
    ("results", r"\b(results?|q[1-4]|quarter|earnings|profit|revenue|ebitda)\b"),
    ("order win", r"\b(order|contract|bags|wins|awarded|l1)\b"),
    ("deal", r"\b(merger|acquisition|acquire|stake|amalgamation|demerger)\b"),
    ("block/bulk deal", r"\b(block deal|bulk deal)\b"),
    ("regulator", r"\b(sebi|rbi|cci|nclt|ed raid|income tax|gst notice|penalty|show cause)\b"),
    ("pledge", r"\bpledg"),
    ("management", r"\b(resign|ceo|md|cfo|appoint)"),
    ("fund raise", r"\b(qip|rights issue|fund ?rais|ncd|preferential)"),
    ("payout", r"\b(buyback|dividend|bonus|split)\b"),
    ("rating", r"\b(upgrade|downgrade|target price|rating|outperform|underperform)\b"),
    ("operations", r"\b(fire|shutdown|strike|plant|recall)\b"),
]


def flags(text):
    t = (text or "").lower()
    return [n for n, rx in FLAGS if re.search(rx, t)]


def rss(url):
    items = []
    root = ET.fromstring(m.http_get(url))
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        try:
            when = email.utils.parsedate_to_datetime(pub).astimezone(m.IST) if pub else None
        except (TypeError, ValueError):
            when = None
        items.append({"title": title, "link": link, "time": when})
    return items


def nse_announcements(sess, sym, since):
    url = ("https://www.nseindia.com/api/corporate-announcements?index=equities&symbol=%s&from_date=%s&to_date=%s"
           % (urllib.parse.quote(sym), since.strftime("%d-%m-%Y"), m.now_ist().strftime("%d-%m-%Y")))
    data = sess.get(url)
    rows = data if isinstance(data, list) else data.get("data", [])
    out = []
    for r in rows:
        when = None
        for k in ("an_dt", "sort_date", "exchdisstime"):
            v = r.get(k)
            if v:
                for fmt in ("%d-%b-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S"):
                    try:
                        when = dt.datetime.strptime(v, fmt).replace(tzinfo=m.IST)
                        break
                    except ValueError:
                        pass
            if when:
                break
        title = "%s: %s" % (r.get("desc") or "Announcement", (r.get("attchmntText") or r.get("sm_name") or "")[:220])
        out.append({"title": title, "link": r.get("attchmntFile") or "", "time": when, "source": "NSE filing"})
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbols", nargs="*")
    p.add_argument("--watchlist", action="store_true")
    p.add_argument("--hours", type=float, default=24)
    p.add_argument("--no-nse", action="store_true")
    p.add_argument("--no-google", action="store_true")
    p.add_argument("--max", type=int, default=8)
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    m.config()
    syms = [s.upper() for s in a.symbols]
    if a.watchlist or not syms:
        syms += [s.upper() for s in (m.load_json(os.path.join(m.trader_dir(), "watchlist.json"), {}) or {}).get("symbols", [])]
    if not syms:
        print("ERROR: name symbols or fill trader/watchlist.json", file=sys.stderr)
        return 2
    now = m.now_ist()
    since = now - dt.timedelta(hours=a.hours)
    sess = m.NSESession()
    report = []
    for s in dict.fromkeys(syms):
        items, errs = [], []
        ys = m.yahoo_symbol(s)
        move = None
        try:
            ch = m.yahoo_chart(ys, "5d", "1d")
            b = ch["bars"]
            if len(b) >= 2:
                move = 100 * (b[-1]["c"] / b[-2]["c"] - 1)
        except m.MarketError as e:
            errs.append(str(e))
        if not a.no_nse:
            try:
                items += nse_announcements(sess, s, since)
            except m.MarketError as e:
                errs.append(str(e))
        try:
            for it in rss("https://feeds.finance.yahoo.com/rss/2.0/headline?s=%s&region=IN&lang=en-IN" % ys):
                it["source"] = "Yahoo"
                items.append(it)
        except (m.MarketError, ET.ParseError) as e:
            errs.append("Yahoo RSS: %s" % e)
        if not a.no_google:
            try:
                q = urllib.parse.quote('"%s" share NSE when:%dd' % (s, max(1, int(a.hours // 24) or 1)))
                for it in rss("https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en" % q)[:15]:
                    it["source"] = "Google News"
                    items.append(it)
            except (m.MarketError, ET.ParseError) as e:
                errs.append("Google News: %s" % e)
        seen, keep = set(), []
        for it in sorted(items, key=lambda x: x["time"] or since, reverse=True):
            k = re.sub(r"\W+", "", it["title"].lower())[:60]
            if k in seen or (it["time"] and it["time"] < since):
                continue
            seen.add(k)
            it["flags"] = flags(it["title"])
            keep.append(it)
        report.append({"symbol": s, "move_pct": move, "items": keep[:a.max], "errors": errs})
    if a.json:
        print(json.dumps(report, default=str, indent=2))
        return 0
    print(m.status_line(m.market_status(now)))
    for r in report:
        mv = " (last close %+.2f%%)" % r["move_pct"] if r["move_pct"] is not None else ""
        print("\n%s%s: %d items in the last %g h" % (r["symbol"], mv, len(r["items"]), a.hours))
        for it in r["items"]:
            t = it["time"].strftime("%d %b %H:%M") if it["time"] else "--"
            fl = (" [" + ", ".join(it["flags"]) + "]") if it["flags"] else ""
            print("  %s  %-11s %s%s" % (t, it["source"], it["title"][:150], fl))
            if it["link"]:
                print("               " + it["link"])
        for e in r["errors"]:
            print("  (source unavailable: %s)" % e[:160])
    print("\nA flag is a keyword match, not a judgement. Read the filing before trading on it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
