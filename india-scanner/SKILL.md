---
name: india-scanner
description: >-
  The India Chart Scanner. Scans NSE stocks (Nifty 50, Next 50, 100, 200, 500 or your watchlist) for day-trading setups: opening-range breakouts, gaps that hold, oversold bounces, volume surges and 20-day breakouts, filtered for liquidity in crore turnover. Use when the user says "scan the market", "what's moving on NSE", "find breakouts in Nifty 50", "any setups today", "which stocks are gapping up", or names Indian stocks to check.
---

# india-scanner

Tool in this folder:

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" --help
```

Run it:

```bash
python3 "${CLAUDE_SKILL_DIR}/scan.py" --index nifty50
python3 "${CLAUDE_SKILL_DIR}/scan.py" --symbols RELIANCE,SBIN,TATAMOTORS --setups orb,gap
python3 "${CLAUDE_SKILL_DIR}/scan.py" --index nifty200 --json > trader/scan.json
```

Data: Yahoo Finance charts for `SYMBOL.NS` (free, unofficial, can lag a few minutes), and NSE's index member CSVs from archives.nseindia.com. Use BSE by passing `SYMBOL.BO`.

## Steps
1. Before 09:30 the opening range is not set: say so and scan for gaps only.
2. Run the scan. Report the hits with the reason each one fired, in plain words.
3. Mention the liquidity filter (default 10 crore average daily turnover) and any symbols that failed to fetch.
4. Point to `/india-news` for why a stock is moving, and `/india-entry` to time it.

Every tool is standard-library Python 3.8+, shares `market_in.py` in this folder (IST clock, NSE 2026 holiday list, charges, rupee formatting), and reads/writes the `trader/` folder (set `TRADER_DIR` to move it). Settings live in `trader/config.json`; see `config.example.json`.

## Indian market facts the skill relies on
- NSE/BSE cash session 09:15-15:30 IST, pre-open 09:00-09:08, Monday-Friday except exchange holidays. The 2026 NSE holiday list is built in; for 2027 onwards the tool warns until the user adds NSE's dates to `extra_holidays` in config.
- Intraday positions must be closed the same day; brokers auto square-off near 15:15-15:20.
- A stock can hit its upper or lower circuit (price band) and stop trading; a stop-loss may not fill.

## Safety
Education and tooling, not financial advice, and not SEBI-registered research. Nothing places a real order except /india-broker, after /india-risk passes and the user types an explicit yes for that order. Paper trading is the default. Most intraday traders lose money (SEBI's own studies say so): say it if the user seems to be risking money they cannot afford to lose.
