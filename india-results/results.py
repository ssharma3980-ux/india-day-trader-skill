#!/usr/bin/env python3
"""results.py - India Results Analyst. Reads the quarterly results a company filed with
NSE (the XBRL filed under SEBI LODR Reg. 33) and sums up what changed: revenue from
operations, total income, expenses, profit before tax, net profit, EPS, and margins,
quarter by quarter and against the same quarter a year earlier.

Source: https://www.nseindia.com/api/corporates-financial-results (list of filings with
XBRL links), then each filing's XBRL. Standalone by default; --consolidated for group
numbers (usually the ones the news reports for groups like Reliance or Tata Motors).
Upcoming results dates: NSE's board-meeting list (--calendar).

  python3 results.py SBIN
  python3 results.py RELIANCE --consolidated --quarters 6
  python3 results.py TCS --calendar
  python3 results.py --xbrl filing.xml      # read a downloaded XBRL file
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import market_in as m  # noqa: E402

TAGS = {
    "revenue": ["RevenueFromOperations", "Revenue", "RevenueFromOperationsNet", "InterestEarned"],
    "other_income": ["OtherIncome"],
    "total_income": ["Income", "TotalIncome", "IncomeFromOperationsAndOtherIncome"],
    "expenses": ["Expenses", "TotalExpenses"],
    "finance_costs": ["FinanceCosts"],
    "depreciation": ["DepreciationDepletionAndAmortisationExpense"],
    "pbt": ["ProfitBeforeTax", "ProfitLossBeforeTax", "ProfitLossFromOrdinaryActivitiesBeforeTax"],
    "tax": ["TaxExpense", "IncomeTaxExpense"],
    "net_profit": ["ProfitLossForPeriod", "ProfitLossForThePeriod", "ProfitLossFromOrdinaryActivitiesAfterTax",
                   "NetProfitLossForThePeriod"],
    "eps_basic": ["BasicEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
                  "BasicEarningsLossPerShareFromContinuingOperations", "BasicEarningsPerShareAfterExtraordinaryItems"],
    "eps_diluted": ["DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations",
                    "DilutedEarningsLossPerShareFromContinuingOperations"],
}


def parse_xbrl(text):
    """Pick the 'current quarter' context values (OneD / the context whose duration is ~3 months)."""
    root = ET.fromstring(text.encode() if isinstance(text, str) else text)
    ctx = {}
    for c in root.iter():
        if c.tag.endswith("}context") or c.tag == "context":
            cid = c.get("id")
            start = end = None
            dims = False
            for x in c.iter():
                tn = x.tag.split("}")[-1]
                if tn == "startDate":
                    start = x.text
                elif tn == "endDate":
                    end = x.text
                elif tn in ("explicitMember", "typedMember"):
                    dims = True
            ctx[cid] = (start, end, dims)
    vals = {}
    meta = {}
    for el in root.iter():
        name = el.tag.split("}")[-1]
        if name in ("NameOfTheCompany", "Symbol", "DateOfStartOfReportingPeriod", "DateOfEndOfReportingPeriod",
                    "WhetherResultsAreAuditedOrUnaudited", "NatureOfReportStandaloneConsolidated", "LevelOfRoundingUsedInFinancialStatements"):
            meta[name] = (el.text or "").strip()
        cid = el.get("contextRef")
        if not cid or el.text is None:
            continue
        s, e, dims = ctx.get(cid, (None, None, True))
        if dims or not s or not e:
            continue
        try:
            v = float(el.text)
        except ValueError:
            continue
        vals.setdefault(name, []).append((s, e, v))
    period_end = meta.get("DateOfEndOfReportingPeriod")
    period_start = meta.get("DateOfStartOfReportingPeriod")
    row = {"start": period_start, "end": period_end, "meta": meta}
    for key, names in TAGS.items():
        for n in names:
            cands = vals.get(n) or []
            pick = [v for (s, e, v) in cands if (not period_end or e == period_end) and (not period_start or s == period_start)]
            if not pick and cands:
                # shortest duration ending at the period end
                pick = [v for (s, e, v) in sorted(cands, key=lambda t: (t[1] != period_end, t[0]), reverse=False)][:1]
            if pick:
                row[key] = pick[0]
                break
    return row


def scale(meta):
    lv = (meta.get("LevelOfRoundingUsedInFinancialStatements") or "").lower()
    return {"lakhs": 1e5, "lakh": 1e5, "crores": 1e7, "crore": 1e7, "millions": 1e6, "thousands": 1e3}.get(lv, 1.0)


def pct(a, b):
    return None if a is None or not b else 100.0 * (a / b - 1) if b > 0 else None


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("symbol", nargs="?")
    p.add_argument("--consolidated", action="store_true")
    p.add_argument("--quarters", type=int, default=5)
    p.add_argument("--calendar", action="store_true")
    p.add_argument("--xbrl", nargs="*")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    m.config()
    rows = []
    if a.xbrl:
        for f in a.xbrl:
            rows.append(parse_xbrl(open(f, encoding="utf-8").read()))
    else:
        if not a.symbol:
            print("ERROR: give a symbol or --xbrl files", file=sys.stderr)
            return 2
        sym = a.symbol.upper()
        sess = m.NSESession()
        if a.calendar:
            try:
                data = sess.get("https://www.nseindia.com/api/corporate-board-meetings?index=equities&symbol=%s"
                                % urllib.parse.quote(sym))
                rs = data if isinstance(data, list) else data.get("data", [])
                print("Board meetings for %s (NSE):" % sym)
                for r in rs[:10]:
                    print("  %s  %s" % (r.get("bm_date") or r.get("meetingdate"), (r.get("bm_purpose") or r.get("purpose") or "")[:120]))
                print("A board meeting with 'Financial Results' in the purpose is the results date.")
            except m.MarketError as e:
                print("ERROR:", e)
                return 2
            return 0
        try:
            lst = sess.get("https://www.nseindia.com/api/corporates-financial-results?index=equities&symbol=%s&period=Quarterly"
                           % urllib.parse.quote(sym))
        except m.MarketError as e:
            print("ERROR:", e, file=sys.stderr)
            return 2
        lst = lst if isinstance(lst, list) else lst.get("data", [])
        want = "consolidated" if a.consolidated else "non-consolidated"
        picked = [r for r in lst if (r.get("consolidated") or "").lower().startswith(want[:5]) or
                  (want == "non-consolidated" and "non" in (r.get("consolidated") or "").lower())]
        picked = picked or lst
        seen = set()
        for r in picked:
            key = r.get("toDate")
            if key in seen or not r.get("xbrl"):
                continue
            seen.add(key)
            try:
                row = parse_xbrl(m.http_get(r["xbrl"]))
                row["filed"] = r.get("filingDate") or r.get("broadCastDate")
                row["link"] = r.get("xbrl")
                row["audited"] = r.get("audited")
                rows.append(row)
            except (m.MarketError, ET.ParseError) as e:
                rows.append({"end": key, "error": str(e)})
            if len(rows) >= a.quarters + 4:
                break
    good = [r for r in rows if not r.get("error")]
    for r in good:
        sc = scale(r["meta"])
        for k in TAGS:
            if k in r and not k.startswith("eps"):
                r[k] = r[k] * sc if sc != 1 else r[k]
        rev = r.get("revenue")
        r["net_margin"] = 100 * r["net_profit"] / rev if rev and r.get("net_profit") is not None else None
        r["pbt_margin"] = 100 * r["pbt"] / rev if rev and r.get("pbt") is not None else None
    good.sort(key=lambda r: r.get("end") or "", reverse=True)
    by_end = {r.get("end"): r for r in good}
    for r in good:
        e = r.get("end") or ""
        prior = by_end.get(str(int(e[:4]) - 1) + e[4:]) if e[:4].isdigit() else None
        r["revenue_yoy"] = pct(r.get("revenue"), (prior or {}).get("revenue"))
        r["profit_yoy"] = pct(r.get("net_profit"), (prior or {}).get("net_profit"))
    if a.json:
        print(json.dumps(good[:a.quarters], indent=2, default=str))
        return 0
    if not good:
        print("No results parsed. %s" % "; ".join(r.get("error", "") for r in rows[:3]))
        return 1
    name = good[0]["meta"].get("NameOfTheCompany") or a.symbol
    print("%s, %s quarterly results (from the XBRL filed on NSE)\n" % (name, "consolidated" if a.consolidated else "standalone"))
    print("%-11s %14s %8s %14s %8s %8s %8s" % ("Quarter end", "Revenue", "YoY", "Net profit", "YoY", "Net mgn", "EPS"))
    for r in good[:a.quarters]:
        f = lambda v: "%+.1f%%" % v if v is not None else "-"  # noqa: E731
        print("%-11s %14s %8s %14s %8s %8s %8s" % (r.get("end"), m.crore(r.get("revenue")), f(r["revenue_yoy"]),
                                                  m.crore(r.get("net_profit")), f(r["profit_yoy"]),
                                                  "%.1f%%" % r["net_margin"] if r.get("net_margin") is not None else "-",
                                                  "%.2f" % r["eps_basic"] if r.get("eps_basic") is not None else "-"))
    last = good[0]
    if last.get("other_income") and last.get("pbt") and last["other_income"] > 0.3 * last["pbt"]:
        print("\nNOTE: other income is %.0f%% of profit before tax: a big part of the profit is not from operations."
              % (100 * last["other_income"] / last["pbt"]))
    if last.get("link"):
        print("\nLatest filing: %s (filed %s, %s)" % (last["link"], last.get("filed"), last.get("audited")))
    print("Numbers are as filed. This is not a view on whether the stock is a buy or a sell.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
