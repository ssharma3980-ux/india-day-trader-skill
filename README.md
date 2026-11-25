# India Day Trader skills (NSE / BSE)

11 Claude skills for intraday trading on Indian markets, adapted from Jake Schincariol's MIT-licensed
Day Trader skill pack (github.com/Jakeschincariol/day-trader-skill) for NSE/BSE: IST hours, NSE holidays,
.NS/.BO symbols, rupees, Indian charges (STT, stamp duty, GST...), SEBI insider disclosures, and Upstox.

Flow: /india-scanner -> /india-news -> /india-entry -> /india-exit -> /india-timemachine -> /india-budget
-> /india-risk -> /india-broker (paper by default) -> /india-alerts. Plus /india-results and /india-insider.

Setup: Python 3.8+, nothing to install. Copy config.example.json to trader/config.json and set your capital.
Upstox: set UPSTOX_ACCESS_TOKEN in the environment (daily login). Paper trading needs nothing.
Data is free and unofficial (Yahoo Finance, nseindia.com); run on your own computer if NSE blocks the network.

Education and tooling, not financial advice.
