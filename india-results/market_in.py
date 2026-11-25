"""market_in.py - shared core for the India Day Trader skills (NSE / BSE cash market).

Standard library only. Copied into every skill folder so each one stands alone.

- IST clock (UTC+5:30, no DST), NSE session 09:15-15:30, pre-open 09:00-09:08
- NSE trading holidays (2026 from NSE circular NSE/CMTR, Dec 2025, plus the
  15 Jan 2026 Maharashtra election holiday). Add more in trader/config.json
  under "extra_holidays": ["2027-01-26", ...]. 2027 is NOT built in: NSE had
  not published it when this was written.
- Yahoo Finance charts for NSE (.NS) and BSE (.BO) symbols
- Indian equity charges (Upstox rates by default, editable in config)
- Rupee formatting with Indian grouping (1,23,45,678.90)
"""
import datetime as _dt
import gzip
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

IST = _dt.timezone(_dt.timedelta(hours=5, minutes=30), "IST")
OPEN = _dt.time(9, 15)
CLOSE = _dt.time(15, 30)
PREOPEN = _dt.time(9, 0)
SESSION_MIN = 375  # 09:15 to 15:30

NSE_HOLIDAYS = {
    "2026-01-15": "Municipal Corporation Election (Maharashtra)",
    "2026-01-26": "Republic Day",
    "2026-03-03": "Holi",
    "2026-03-26": "Shri Ram Navami",
    "2026-03-31": "Shri Mahavir Jayanti",
    "2026-04-03": "Good Friday",
    "2026-04-14": "Dr. Baba Saheb Ambedkar Jayanti",
    "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id",
    "2026-06-26": "Muharram",
    "2026-09-14": "Ganesh Chaturthi",
    "2026-10-02": "Mahatma Gandhi Jayanti",
    "2026-10-20": "Dussehra",
    "2026-11-10": "Diwali Balipratipada",
    "2026-11-24": "Guru Nanak Jayanti",
    "2026-12-25": "Christmas",
}
HOLIDAY_YEARS = {2026}
# Special sessions on days that are normally closed: date -> (open, close)
SPECIAL_SESSIONS = {"2026-02-01": (_dt.time(9, 15), _dt.time(15, 30))}  # Union Budget Sunday

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
YAHOO_HOSTS = ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com")


class MarketError(Exception):
    pass


# ------------------------------------------------------------------ config
def trader_dir():
    return os.environ.get("TRADER_DIR", "trader")


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)


def config():
    cfg = load_json(os.path.join(trader_dir(), "config.json"), {}) or {}
    for d in cfg.get("extra_holidays", []):
        NSE_HOLIDAYS.setdefault(str(d), "holiday (config)")
        try:
            HOLIDAY_YEARS.add(int(str(d)[:4]))
        except ValueError:
            pass
    return cfg


# ------------------------------------------------------------------ clock
def now_ist(override=None):
    """Current IST time. override: 'YYYY-MM-DD HH:MM' for tests and replays."""
    if override:
        return _dt.datetime.strptime(override, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    if os.environ.get("TRADER_NOW"):
        return now_ist(os.environ["TRADER_NOW"])
    return _dt.datetime.now(IST)


def session(day):
    """(open, close) times for a date, or None when the exchange is shut."""
    key = day.isoformat()
    if key in SPECIAL_SESSIONS:
        return SPECIAL_SESSIONS[key]
    if day.weekday() >= 5 or key in NSE_HOLIDAYS:
        return None
    return (OPEN, CLOSE)


def holiday_name(day):
    return NSE_HOLIDAYS.get(day.isoformat())


def calendar_known(day):
    return day.year in HOLIDAY_YEARS


def market_status(now=None):
    now = now or now_ist()
    d = now.date()
    s = session(d)
    st = {"now_ist": now.strftime("%Y-%m-%d %H:%M"), "weekday": now.strftime("%A"),
          "date": d.isoformat(), "open": False, "phase": "closed",
          "holiday": holiday_name(d), "calendar_known": calendar_known(d)}
    if s:
        t = now.time()
        if PREOPEN <= t < s[0]:
            st["phase"] = "pre-open"
        elif s[0] <= t < s[1]:
            st["open"], st["phase"] = True, "open"
            st["minutes_left"] = int((_dt.datetime.combine(d, s[1], IST) - now).total_seconds() // 60)
        elif t >= s[1]:
            st["phase"] = "after close"
        else:
            st["phase"] = "before pre-open"
    st["next_session"] = next_session(now).isoformat()
    return st


def next_session(now):
    d = now.date()
    s = session(d)
    if s and now.time() < s[1]:
        return d
    for i in range(1, 15):
        x = d + _dt.timedelta(days=i)
        if session(x):
            return x
    return d + _dt.timedelta(days=1)


def status_line(st):
    bits = ["NSE %s (%s IST, %s)" % (st["phase"].upper(), st["now_ist"], st["weekday"])]
    if st.get("holiday"):
        bits.append("holiday: %s" % st["holiday"])
    if st.get("minutes_left") is not None:
        bits.append("%d min to the 15:30 close" % st["minutes_left"])
    if not st["calendar_known"]:
        bits.append("WARNING: no NSE holiday list for this year in the tool; check nseindia.com "
                    "and add dates to trader/config.json extra_holidays")
    return "; ".join(bits) + "."


# ------------------------------------------------------------------ symbols
def yahoo_symbol(sym, exchange="NSE"):
    """RELIANCE -> RELIANCE.NS; BSE: 500325 or RELIANCE -> .BO. Index aliases too."""
    s = sym.strip().upper()
    aliases = {"NIFTY": "^NSEI", "NIFTY50": "^NSEI", "BANKNIFTY": "^NSEBANK", "SENSEX": "^BSESN",
               "INDIAVIX": "^INDIAVIX", "FINNIFTY": "NIFTY_FIN_SERVICE.NS"}
    if s in aliases:
        return aliases[s]
    if s.startswith("^") or s.endswith(".NS") or s.endswith(".BO"):
        return s
    return s + (".BO" if exchange.upper() == "BSE" else ".NS")


def plain_symbol(ysym):
    return ysym.replace(".NS", "").replace(".BO", "")


# ------------------------------------------------------------------ http
def http_get(url, headers=None, timeout=20, retries=1):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Encoding": "gzip"}
    h.update(headers or {})
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = "HTTP %d" % e.code
            if e.code == 429 and attempt < retries:
                time.sleep(3)
                continue
            if e.code in (404, 400):
                break
        except (urllib.error.URLError, OSError) as e:
            last = str(getattr(e, "reason", e))
    raise MarketError("could not fetch %s (%s)" % (url, last))


def yahoo_chart(ysym, rng="1d", interval="5m", fixture=None):
    """Bars from Yahoo's chart API: list of dicts t (IST datetime), o h l c v, plus meta."""
    if fixture:
        op = gzip.open if fixture.endswith(".gz") else open
        with op(fixture, "rt", encoding="utf-8") as fh:
            raw = json.load(fh)
    else:
        path = "/v8/finance/chart/%s?range=%s&interval=%s&includePrePost=false" % (
            urllib.parse.quote(ysym), rng, interval)
        raw, err = None, None
        for host in YAHOO_HOSTS:
            try:
                raw = json.loads(http_get(host + path))
                break
            except (MarketError, ValueError) as e:
                err = e
        if raw is None:
            raise MarketError("Yahoo did not answer for %s: %s" % (ysym, err))
    return parse_chart(raw, ysym)


def parse_chart(raw, ysym=""):
    res = ((raw or {}).get("chart") or {}).get("result")
    if not res:
        e = ((raw or {}).get("chart") or {}).get("error") or {}
        raise MarketError("Yahoo has no chart for %s%s" % (ysym, (": " + e.get("description", "")) if e else ""))
    r = res[0]
    ts = r.get("timestamp") or []
    q = ((r.get("indicators") or {}).get("quote") or [{}])[0]
    bars = []
    for i, t in enumerate(ts):
        try:
            o, h, l, c, v = (q["open"][i], q["high"][i], q["low"][i], q["close"][i], q["volume"][i])
        except (KeyError, IndexError):
            continue
        if None in (o, h, l, c):
            continue
        bars.append({"t": _dt.datetime.fromtimestamp(t, IST), "o": o, "h": h, "l": l, "c": c, "v": v or 0})
    return {"symbol": ysym, "meta": r.get("meta", {}), "bars": bars}


def by_day(bars):
    out = {}
    for b in bars:
        out.setdefault(b["t"].date(), []).append(b)
    return out


def session_bars(bars):
    """Only bars inside 09:15-15:30."""
    return [b for b in bars if OPEN <= b["t"].time() < CLOSE]


# ------------------------------------------------------------------ indicators
def sma(xs, n):
    return sum(xs[-n:]) / n if len(xs) >= n else None


def rsi(closes, n=14):
    if len(closes) <= n:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        gains += max(d, 0)
        losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def atr(bars, n=14):
    if len(bars) < 2:
        return None
    trs = []
    for i in range(1, len(bars)):
        p = bars[i - 1]["c"]
        b = bars[i]
        trs.append(max(b["h"] - b["l"], abs(b["h"] - p), abs(b["l"] - p)))
    trs = trs[-n:]
    return sum(trs) / len(trs)


def vwap(bars):
    pv = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in bars)
    v = sum(b["v"] for b in bars)
    return pv / v if v else None


def opening_range(day_bars, minutes=15):
    end = (_dt.datetime.combine(_dt.date(2000, 1, 1), OPEN) + _dt.timedelta(minutes=minutes)).time()
    rng = [b for b in day_bars if OPEN <= b["t"].time() < end]
    if not rng:
        return None
    return {"high": max(b["h"] for b in rng), "low": min(b["l"] for b in rng),
            "volume": sum(b["v"] for b in rng), "bars": len(rng), "end": end.strftime("%H:%M")}


# ------------------------------------------------------------------ tick size
def tick_round(price, tick=0.05, mode="nearest"):
    """NSE equity tick is 0.05 for most stocks (0.01 for some under Rs 250 since 2025: set
    "tick_size" in config if your stock uses it)."""
    x = price / tick
    x = math.floor(x + 1e-9) if mode == "down" else math.ceil(x - 1e-9) if mode == "up" else round(x)
    return round(x * tick, 2)


# ------------------------------------------------------------------ charges
DEFAULT_CHARGES = {
    # Upstox published rates, checked Nov 2026. Edit trader/config.json "charges" to override.
    "brokerage_flat": 20.0,           # Rs per executed order
    "brokerage_intraday_pct": 0.1,    # intraday: Rs 20 or 0.1%, whichever is lower
    "brokerage_delivery_flat": 20.0,
    "stt_intraday_sell_pct": 0.025,
    "stt_delivery_pct": 0.1,          # both sides
    "exchange_txn_pct_nse": 0.00297,  # NSE cash; BSE differs by scrip group
    "exchange_txn_pct_bse": 0.00375,
    "sebi_per_crore": 10.0,
    "stamp_intraday_buy_pct": 0.003,
    "stamp_delivery_buy_pct": 0.015,
    "gst_pct": 18.0,
    "dp_charge_per_sell_scrip": 18.5,  # delivery sells only (CDSL + broker), approx
}


def charges(buy_price, sell_price, qty, product="intraday", exchange="NSE", rates=None):
    r = dict(DEFAULT_CHARGES)
    r.update(rates or {})
    buy, sell = buy_price * qty, sell_price * qty
    turnover = buy + sell
    if product == "intraday":
        brk = min(r["brokerage_flat"], buy * r["brokerage_intraday_pct"] / 100) + \
              min(r["brokerage_flat"], sell * r["brokerage_intraday_pct"] / 100)
        stt = sell * r["stt_intraday_sell_pct"] / 100
        stamp = buy * r["stamp_intraday_buy_pct"] / 100
        dp = 0.0
    else:
        brk = 2 * r["brokerage_delivery_flat"]
        stt = turnover * r["stt_delivery_pct"] / 100
        stamp = buy * r["stamp_delivery_buy_pct"] / 100
        dp = r["dp_charge_per_sell_scrip"]
    txn = turnover * r["exchange_txn_pct_%s" % exchange.lower()] / 100
    sebi = turnover * r["sebi_per_crore"] / 1e7
    gst = (brk + txn + sebi) * r["gst_pct"] / 100
    total = brk + stt + stamp + txn + sebi + gst + dp
    return {"brokerage": round(brk, 2), "stt": round(stt), "exchange": round(txn, 2), "sebi": round(sebi, 2),
            "stamp": round(stamp), "gst": round(gst, 2), "dp": round(dp, 2), "total": round(total, 2),
            "turnover": round(turnover, 2), "breakeven_move": round(total / qty, 2) if qty else None}


# ------------------------------------------------------------------ money
def inr(x, dec=2):
    """Indian digit grouping: 12345678.9 -> Rs 1,23,45,678.90"""
    if x is None:
        return "-"
    neg = x < 0
    s = ("%.*f" % (dec, abs(x)))
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return ("-" if neg else "") + "Rs " + whole + ("." + frac if frac else "")


def crore(x):
    if x is None:
        return "-"
    if abs(x) >= 1e7:
        return "Rs %.2f cr" % (x / 1e7)
    if abs(x) >= 1e5:
        return "Rs %.2f lakh" % (x / 1e5)
    return inr(x)


# ------------------------------------------------------------------ NSE website session
class NSESession:
    """nseindia.com's JSON API wants a browser-like visit to the home page first (cookies)."""

    def __init__(self):
        import http.cookiejar
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self.warm = False

    def _open(self, url, accept="application/json"):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                                   "Accept-Language": "en-US,en;q=0.9",
                                                   "Referer": "https://www.nseindia.com/",
                                                   "Accept-Encoding": "gzip"})
        with self.op.open(req, timeout=25) as r:
            data = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                data = gzip.decompress(data)
            return data.decode("utf-8", "replace")

    def get(self, url, as_json=True):
        if not self.warm:
            try:
                self._open("https://www.nseindia.com/", "text/html")
            except Exception:
                pass
            self.warm = True
        last = None
        for _ in range(2):
            try:
                txt = self._open(url)
                return json.loads(txt) if as_json else txt
            except Exception as e:  # noqa: BLE001 - surface the reason
                last = e
                time.sleep(1.5)
        raise MarketError("nseindia.com did not answer %s (%s). NSE blocks some cloud networks; "
                          "run this on your own computer." % (url, last))


NIFTY_LIST_URL = "https://archives.nseindia.com/content/indices/ind_%slist.csv"


def index_members(index="nifty500", fixture=None):
    """[{symbol, name, industry, isin}] from NSE's index list CSV (nifty50, niftynext50, nifty500...)."""
    import csv
    import io
    text = open(fixture, encoding="utf-8").read() if fixture else http_get(NIFTY_LIST_URL % index.lower())
    out = []
    for row in csv.DictReader(io.StringIO(text)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if row.get("Symbol"):
            out.append({"symbol": row["Symbol"], "name": row.get("Company Name", ""),
                        "industry": row.get("Industry", ""), "isin": row.get("ISIN Code", "")})
    return out
