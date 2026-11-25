---
name: india-news
description: >-
  The India News Monitor. Pulls NSE corporate announcements (results, board meetings, orders, pledges, resignations), Yahoo Finance and Google News India headlines for the stocks you watch, flags what tends to move a stock, and matches it to the price move. Use when the user says "any news on SBIN", "why is Tata Motors up", "check announcements", "what's the news on my watchlist".
---

# india-news

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py" --help
```

```bash
python3 "${CLAUDE_SKILL_DIR}/news.py" SBIN RELIANCE --hours 24
python3 "${CLAUDE_SKILL_DIR}/news.py" --watchlist
```

nseindia.com blocks some cloud networks: if NSE fails, say so and use the headlines, or run it on the user's own computer. `--no-nse` skips it.

## Steps
1. Run it, then read the filings that carry a flag (the PDF link) before summarising.
2. One line per stock: the move, the likely cause, the source. Separate an exchange filing (fact) from a headline (report) from a rumour.
3. Results due inside the trade? Say so: results can gap a stock past any stop.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
