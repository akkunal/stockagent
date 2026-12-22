# NSE Stock Screen (stockagent)

A free, rule-based screen for NSE stocks built from `docs/Stock_Evaluation_Guide.md`. It runs as a **command line tool** and as a **small web app on Vercel**.

> **Educational use only. Not investment advice.** Not a SEBI-registered research or advisory service. Verdicts are fixed rules on delayed, unofficial price data (Yahoo Finance via yfinance) and are not predictions. Do your own research.

## Web app (Vercel)
- `app.py` is a small Flask app: it serves the page (`web/index.html`) at `/` and the API at `GET /api/analyze?ticker=TCS&equity=1000000`.
- Deploy: in Vercel choose **Add New > Project**, import this GitHub repo, keep the defaults, deploy. No environment variables are needed.
- Limits: one stock per request (the 50-stock scans are CLI-only), a 60-second function limit, and Yahoo Finance may rate-limit shared cloud IPs. Responses are cached for 10 minutes.
- Local test: `pip install -r requirements.txt` then `flask --app app run`.

## Command line
`pip install -r requirements-cli.txt` then see below. Extras: Excel input/output and `--backtest`.


## Run
```
python cli.py RELIANCE TCS
python cli.py --excel tickers.xlsx --fundamentals screener_export.xlsx --out report.xlsx --backtest
python cli.py INFY --detail
```
- `tickers.xlsx` needs a `Ticker` column (or the first column is used). `.NS` is added automatically.
- `--detail` prints every check, `--backtest` adds a backtesting.py check, `--out` writes an Excel report (Summary and Details sheets).

## What it checks (modules in `rules/`)
| Module | Guide section |
|---|---|
| `technicals.py` | 4 and 5: 200-day average, swings, RSI, MACD, volume, relative strength, candle patterns |
| `darvas.py` | 6: box, breakout, follow-through, circuits, volatility, EMA 20/50, stop limit |
| `heiken.py` | 7: CM Slingshot conditions, Stage 2 proxy, smoothed Heiken Ashi (approximation), resistance |
| `elder.py` | 8: weekly Impulse, channel, reward-to-risk, Trade Apgar |
| `fundamentals.py` | 2, 3, 6.3: ROE, debt, growth, PEG, pledge, mutual fund trend |
| `risk.py` | 8.8: stop, 2% rule position size, 6% cap |

A stock is **BUY SETUP** only if it is STRONG, has reward-to-risk of 2 or more, and a live entry trigger.

Momentum BUY SETUPs are also held back when market breadth (share of Nifty 500 above their 50 EMA) is below 60%; see docs/Momentum_Backtest.md.

All thresholds live in `config.yaml`. The verdict is a weighted score; any blocker (Impulse red, price above upper channel, circuit-prone, surge-and-reverse, stop too wide) stops it from being STRONG.

## Fundamentals and mutual fund data
Without a file, yfinance supplies a few ratios (unofficial, often incomplete). Anything unavailable shows as `MANUAL`, never guessed. For mutual fund and shareholding checks, pass a CSV/Excel export with a `Ticker` column and any of these columns:
`ROE, ROCE, DebtToEquity, InterestCover, RevenueGrowth, ProfitGrowth, OperatingMargin, PE, PEG, CFO_to_Profit, PromoterHolding, PromoterPledge, MF_Q0, MF_Q1, MF_Q2, MF_Schemes_Q0, MF_Schemes_Q1, FII_Q0, FII_Q1, DII_Q0, DII_Q1`
(`Q0` is the latest quarter, holdings in %.)

## Known limits
- The Smoothed Heiken Ashi indicator is an approximation. Confirm signals on a TradingView chart.
- Circuit status, sector trend, market breadth and earnings dates are marked `MANUAL`.
- The backtest tests only the Slingshot entry with a 9% stop or first red candle, includes 0.2% costs, no slippage. A good backtest is not a guarantee.
- backtesting.py is AGPL-3.0, fine for personal use. Check the license before distributing.

## Network note
If prices fail with an SSL error (corporate network), point Python at a CA bundle that includes your company certificate: set `CURL_CA_BUNDLE` and `SSL_CERT_FILE` to a PEM file. Keep verification on.


The home page shows a daily market overview (Nifty, India VIX, 52-week highs and lows, gainers and losers, sector strength) built by the daily job into market.json.
