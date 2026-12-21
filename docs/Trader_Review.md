# NSE Stock Screening Agent: Review Document for Trader Approval

Prepared for review on 21 December 2026. Educational tool, not financial advice. Please read Section 9 first: it lists what we need you to confirm.

---

## 1. What this is, in one paragraph

A free Python program that takes NSE stock names (or an Excel list) and produces a **rule-based verdict (STRONG / WATCH / AVOID)** for each stock, with every reason listed, plus a trade plan (entry, stop, target, position size). The rules come from our written guide, `Stock_Evaluation_Guide.md`, which combines: general fundamentals and technicals, a Darvas Box breakout checklist, the Smoothed Heiken Ashi strategy with the Chartink "CM Slingshot 02" scan, and Dr. Elder's *The New Trading for a Living*. No paid tools are used.

It is a **screen that narrows the field and explains itself**, not a prediction engine. Nothing in it claims accuracy; the Heiken Ashi PDF's own author quotes 31-33%, and the backtest figures below are small samples.

---

## 2. How it works (pipeline)

```
Stock names / Excel (Ticker column)
        |
        v
Daily price history, ~3 years (Yahoo Finance via yfinance, adjusted for splits/dividends)
        |
        +--> Technicals module      (guide sections 4-5)
        +--> Darvas Box module      (guide section 6)
        +--> Heiken Ashi / Slingshot (guide section 7)
        +--> Elder module           (guide section 8)
        +--> Fundamentals module    (guide sections 2, 3, 6.3)  <- your Screener.in/Trendlyne export, else yfinance
        |
        v
Risk module: stop, target, 2% / 6% position sizing
        |
        v
Weighted score 0-100 + blockers  ->  STRONG / WATCH / AVOID
        |
        v
Console report and Excel report (Summary + Details), optional backtest
```

**Data limits.** Daily candles only, as recent as Yahoo has them (typically about 15 minutes delayed in market hours). Run after the 3:30 pm IST close so the last candle is final. Not suitable for intraday trading.

---

## 3. Every check, with its formula and default threshold

All thresholds are in `config.yaml` and can be changed without touching code. **Status** of a check is PASS, FAIL, MANUAL (agent cannot check it; a human must) or INFO (shown, not scored).

### 3.1 Technicals (guide sections 4 and 5)

| Check | Formula / rule |
|---|---|
| Above 200-day average | Close > EMA(200) |
| Golden cross state | EMA(50) > EMA(200) |
| Higher highs and lows | Highest high of last 20 bars > highest high of the 20 bars before; same for lowest low |
| RSI not overbought | RSI(14, Wilder smoothing) < 75 |
| MACD histogram rising | Histogram(12,26,9) today > yesterday |
| Volume confirms | Average volume on up-days > average on down-days (last 20 bars) |
| Relative strength | Stock return over 126 sessions > Nifty 50 return over the same period |
| Candlestick patterns (INFO only) | Bullish/bearish engulfing, hammer, shooting star, doji, morning/evening star, three white soldiers, three black crows, on the latest bars. Shown for context, not scored, as the guide says they need context and confirmation |

### 3.2 Darvas Box breakout (guide section 6)

The guide said "tight box", "young stock", "positive candle" and "rejection candle" need numeric definitions before code can test them. **These are our proposed definitions, for your approval.**

| Check | Formula / rule | Default |
|---|---|---|
| Box | Highest high and lowest low of the 20 bars **before** the breakout bar. If no breakout in the last 6 bars, the last 20 bars are used | 20 bars |
| Tight box | (Box top − Box bottom) / Box top ≤ 8% | 8% |
| Breakout | Latest bar within the last 6 whose **close** > highest high of the prior 20 bars and the **latest close must still be above that box top**: a breakout that has since closed back inside the box is reported as failed ("Breakout still holding" check) and gives no entry trigger. An intraday poke that closes back inside does not count either | 6 bars |
| Not chasing | (Close − Box top) / Box top ≤ 5% | 5% |
| Breakout volume | Breakout-day volume ≥ 1.0x the prior 20-day average | 1.0x |
| Follow-through | Consecutive positive closes after the breakout ≥ 2 (ideal 2-5). If fewer than 2 bars have passed, shown as MANUAL "wait" | 2 |
| Breakout candle wick | Upper wick / candle range < 0.6 | 0.6 |
| Rejection candles in box | Fewer than 2 candles that have an upper wick > 60% of range and a high within 1% of the box top | 2 |
| Not circuit-prone (proxy) | Count of days in last 60 sessions where the day move ≥ 4.9% **and** the close equals the high or low. Allowed ≤ 3 | 3 days |
| Liquidity | 20-day average volume ≥ 100,000 shares **and** average turnover ≥ ₹1 crore/day | see config |
| No surge-and-reverse | In the last 60 sessions, no day up ≥ 10% followed within two sessions by a cumulative drop ≥ 10% | 10% / 10% |
| EMA 20 vs 50 | EMA(20) > EMA(50) and rising, **or** crossed above within the last 15 bars | 15 bars |
| Price above both EMAs | Close > EMA(20) and Close > EMA(50) | |
| 50 EMA distance | (Close − EMA50) / Close ≤ 12% | 12% (guide allows 12-14%) |
| Young stock | Close / lowest close in the 3 years loaded ≤ 5x | 5x |
| Stop within limit | Box-bottom stop is ≤ 12% below the price; if wider the trade is skipped (a blocker), never widened | 12% (guide allows 10-15%) |
| Sector supportive | **MANUAL** | |
| Current circuit band | **MANUAL** | |

### 3.3 Smoothed Heiken Ashi and Chartink "CM Slingshot 02" (guide section 7)

| Check | Formula / rule |
|---|---|
| Close above 62 EMA | Close > EMA(62) *(Chartink condition)* |
| 38 EMA crossed above 62 EMA | EMA(38) crossed above EMA(62) in the last 5 bars. *Chartink uses the latest bar only; set `cross_recent_bars: 1` for the strict version* |
| Volume | Latest daily volume > 100,000 *(Chartink condition)* |
| "Slingshot scan" flag | TRUE only if all three of the above hold today |
| Uptrend / Stage 2 (proxy) | Close > EMA(150) and EMA(150) rising vs 10 bars ago and Close > EMA(200). EMA(150) stands in for the 30-week average |
| Candle above the indicator and green | **Approximation:** OHLC smoothed with EMA(10), converted to Heiken Ashi candles, smoothed again; condition is HA candle green **and** close > smoothed HA close |
| Resistance | Close above the prior 60-bar high (breakout), or at least 3% below it |
| Next-day follow-through | Today's close > yesterday's close |
| Exit signal | Smoothed Heiken Ashi candle is red (guide: exit on the first red candle) |
| Market not range-bound | **MANUAL** |

### 3.4 Elder framework (guide section 8)

| Check | Formula / rule |
|---|---|
| Triple Screen, Screen 1 | Weekly candles (resampled Mon-Fri to W-FRI). Weekly EMA(13) rising; weekly MACD histogram rising |
| Impulse system | **Green** = EMA(13) rising **and** MACD histogram rising; **Red** = both falling; **Blue** = mixed. Checked on weekly and daily |
| Impulse as a blocker | If weekly **or** daily is red, buying is blocked (Elder: red forbids buying) |
| Channel | EMA(22) ± a percentage chosen so that 95% of the last 100 bars close inside it |
| Not above upper channel | Close ≤ upper channel; otherwise a blocker (Elder: never buy above the upper line) |
| Pullback to value (INFO) | Close within the EMA(13)-EMA(26) zone; shows whether the 2-day Force Index (EMA2 of change in close × volume) is below zero |
| Reward-to-risk | (Target − Entry) / (Entry − Stop) ≥ 2, target = upper channel |
| Trade Apgar | Five questions scored 0/1/2, passes at ≥ 7 with no zeros: (1) weekly trend up, (2) above a rising 50 EMA, (3) room before 252-bar high (2 if at the high or room ≥ 2x the stop distance), (4) today's volume vs 20-day average (2 if ≥ 1.25x), (5) stop distance (2 if ≤ 75% of the limit) |
| Breadth, earnings dates | **MANUAL** |

### 3.5 Fundamentals and ownership (guide sections 2, 3, 6.3)

Source: **your Screener.in or Trendlyne export** if provided, otherwise yfinance (unofficial, often incomplete). Missing data is shown as MANUAL, **never guessed**.

| Check | Rule |
|---|---|
| ROE | ≥ 15% |
| Debt-to-equity | ≤ 1.0 |
| Interest cover | ≥ 3x |
| Revenue growth, profit growth | > 0 |
| Cash flow | Operating cash flow / net profit ≥ 0.8 |
| PEG | 0 < PEG ≤ 1.5 (guide says "around 1 or below"; relaxed in config) |
| Promoter pledge | ≤ 10% |
| P/E | INFO: compare with sector and history manually |
| **Mutual funds increasing stake** | MF holding % rising for 2 consecutive quarters (Q0 > Q1 > Q2). Also tests rising number of MF schemes, and FII/DII holding stable or improving (allows 0.25 point dip). **Requires the export file**; otherwise MANUAL |

---

## 4. Scoring and verdict

1. **Module score** = (PASS count) / (PASS + FAIL count) × 100. MANUAL and INFO checks are excluded.
2. **Total score** = weighted average of the module scores. Default weights: technicals 15, Darvas 25, Heiken Ashi 20, Elder 20, fundamentals 20. A module with nothing scorable is dropped and the rest are re-weighted.
3. **Blockers** (hard stops): Impulse red on weekly or daily; price above the upper channel; circuit-prone; surge-and-reverse; structural stop wider than the limit.
4. **Verdict**
   - **STRONG:** score ≥ 70 and no blockers.
   - **AVOID:** score < 50, or two or more blockers.
   - **WATCH:** everything else (including a good score with one blocker).

5. **BUY SETUP tier (added 21 Dec 2026).** A stock is promoted from STRONG to **BUY SETUP** only if all three hold: (a) verdict is STRONG, (b) reward-to-risk is at least 2:1, and (c) there is a live entry trigger: a Darvas breakout within the last 6 bars that is not extended, or the CM Slingshot scan firing today. Switch it off with `buy_setup_enabled: false` in `config.yaml`. STRONG alone means "healthy chart", BUY SETUP means "actionable now".

---

## 5. Risk and position sizing (guide sections 6.10, 7.3, 8.8, 8.9)

| Item | Formula |
|---|---|
| Entry | Latest close |
| Stop | Darvas box bottom if a breakout exists, otherwise Entry − 2 × ATR(14). Then forced to be **at least 1 ATR** below entry (outside normal noise) |
| Max rupee risk | Account equity × 2% (Elder 2% rule), capped by the room left under the 6% monthly rule |
| Shares | floor(Max rupee risk / (Entry − Stop)) (Elder "Iron Triangle") |
| Target | Upper channel line (shown only if above entry) |
| Reward-to-risk | (Target − Entry) / (Entry − Stop) |

Equity (default ₹10,00,000), risk % and any already-open risk are set in `config.yaml`.

---

## 6. Outputs

### 6.1 Console report (example: TCS, 21 Dec 2026, run with `--detail`)

```
TCS.NS   WATCH   score 69/100   price 2513.70 (2026-12-21)
Module scores: technicals 86, darvas 67, heiken 57, elder 57, fundamentals 83
Heiken Ashi candle is red: exit signal if you hold it.
BLOCKER: Impulse system forbids buying (weekly blue, daily red)
Plan: entry 2513.70  stop 2368.52 (5.8%)  target 2808.75  R:R 2.03  shares 137  risk Rs 20,000

  DARVAS
   [-] Tight box: box height 12.5% (limit 8%)
   [-] Close above box top (breakout): close 2513.70 vs box top 2743.00
   [?] Follow-through candles: no breakout yet
   [+] Liquidity: avg volume 4,077,258, turnover Rs 1052.82 cr/day
   [-] 20 EMA above 50 EMA (...): 20 EMA 2558.17, 50 EMA 2480.41, crossed in last 15 bars: False
   [+] Structural stop within limit: box-bottom stop is 4.5% below entry (limit 12%)
  ELDER
   [+] Weekly Impulse not red: weekly blue
   [-] Daily Impulse not red: daily red
   [-] Trade Apgar 7/10 (need 7+, no zeros): ... Volume above average: 0 ...
  FUNDAMENTALS  (data: yfinance (best effort))
   [+] ROE above threshold: ROE 45.6%
   [-] PEG reasonable: PEG 2.27
   [?] Mutual funds increasing their stake: add MF_Q0/MF_Q1/MF_Q2 (holding %) to the fundamentals file
```
`[+]` pass, `[-]` fail, `[?]` check manually, `[i]` information. The full output is in `sample_tcs.txt`.

### 6.2 Excel report: Summary sheet (same run, 5 stocks)

| Ticker | Verdict | Score | Price | Stop | Stop % | Target | R:R | Shares | Rupee risk | Slingshot | Exit signal | tech | darvas | heiken | elder | fund |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| RELIANCE.NS | WATCH | 50.7 | 1235.50 | 1182.06 | 4.3 | 1380.40 | 2.71 | 374 | 20000 | No | Yes | 43 | 67 | 29 | 43 | 67 |
| TCS.NS | WATCH | 69.0 | 2513.70 | 2368.52 | 5.8 | 2808.75 | 2.03 | 137 | 20000 | No | Yes | 86 | 67 | 57 | 57 | 83 |
| INFY.NS | WATCH | 55.0 | 1115.00 | 1047.59 | 6.0 | 1233.21 | 1.75 | 296 | 20000 | No | Yes | 71 | 67 | 43 | 29 | 67 |
| HDFCBANK.NS | WATCH | 62.5 | 868.45 | 834.33 | 3.9 | 930.82 | 1.83 | 586 | 20000 | No | No | 86 | 75 | 57 | 57 | 40 |
| ITC.NS | WATCH | 64.8 | 301.00 | 288.56 | 4.1 | 319.35 | 1.47 | 1607 | 20000 | No | No | 57 | 92 | 57 | 43 | 67 |

Plus a **Blockers** column and optional backtest columns. The **Details** sheet has one row per check: Ticker, Module, Check, Status, Detail.

**Reading this honestly:** all five came out WATCH and none is a fresh breakout today. That is the system behaving as designed on a day when none of them is a clean entry, not evidence that it is accurate.

### 6.3 Column guide (Summary sheet)

- **Verdict / Score:** section 4. **Stop, Stop %, Target, R:R, Shares, Rupee risk:** section 5.
- **Slingshot scan:** TRUE if the three Chartink conditions hold today. **Exit signal:** TRUE if the smoothed Heiken Ashi candle is red.
- **Module columns:** percent of that module's scorable checks passed.
- **BT columns (only with `--backtest`):** Trades, Win rate %, Return %, Buy & hold %, Max drawdown % for the Slingshot entry over about 3 years.

---

## 7. Backtest (optional, `--backtest`)

Uses the free `backtesting.py` library. It replays one rule set only: **enter when the 38 EMA crosses above the 62 EMA with close above the 62 EMA; exit on a 9% stop or the first red smoothed Heiken Ashi candle; 0.2% round-trip cost, no slippage.**

Trial results: TCS 7 trades, 42.9% win rate, −16.0% return (buy and hold −27.0%); INFY 6 trades, 50.0%, +10.4% (buy and hold −19.4%); RELIANCE 5 trades, 60.0%, +6.4% (buy and hold −2.4%). These samples are far too small to conclude anything. The full Darvas + Elder rule set is **not yet backtested**.

---

## 8. Files in the project

| File | Purpose |
|---|---|
| `Stock_Evaluation_Guide.md` | The written rulebook (attached in full as Appendix A of the pack) |
| `config.yaml` | Every threshold and weight |
| `main.py` | Command line, console and Excel report |
| `analyzer.py`, `verdict.py`, `risk.py` | Orchestration, verdict, sizing |
| `rules/technicals.py, darvas.py, heiken.py, elder.py, fundamentals.py` | The rule modules |
| `indicators.py` | EMA, RSI, MACD, ATR, Force Index, smoothed Heiken Ashi, Impulse, channel |
| `data.py` | Price download and Excel/CSV readers |
| `backtest_check.py` | Optional backtest |

Run: `python main.py --excel tickers.xlsx --out report.xlsx --detail` (add `--fundamentals screener_export.xlsx` and `--backtest` as needed).

---

## 9. What we need you (the trader) to confirm

**A. Definitions we invented. Please approve or change:**
1. Tight box = height ≤ 8% of box top, 20-bar box. Is that right for the stocks you trade?
2. 50 EMA distance limit 12% (guide allows 12-14%) and stop limit 12% (guide allows 10-15%).
3. "Young stock" = close ≤ 5x the lowest close in 3 years.
4. Follow-through = 2 consecutive higher closes after the breakout.
5. Rejection candle = upper wick > 60% of range near the box top, 2 or more means fail.
6. Circuit-prone proxy (4.9% move with close at the high or low, more than 3 times in 60 sessions). This is a proxy; the live circuit band is still checked by hand.
7. Slingshot crossover window of 5 bars (Chartink uses 1).

**B. Judgement calls:**
8. Scoring weights (Darvas 25, Heiken 20, Elder 20, fundamentals 20, technicals 15) and the 70 / 50 cut-offs for STRONG / WATCH.
9. Which blockers should be absolute? We currently treat Impulse red, price above the upper channel, circuit-prone, surge-and-reverse and an oversized stop as blockers.
10. Should the Darvas and Slingshot strategies be scored together, or reported as two separate verdicts? They are different setups and mixing them may blur the answer.
11. Is PEG ≤ 1.5, ROE ≥ 15% and D/E ≤ 1 appropriate, and does debt-to-equity make sense for banks and NBFCs? Likely not; they may need separate rules.

**C. Known approximations and gaps:**
12. The **Smoothed Heiken Ashi indicator is our approximation**, because the PDF does not include its code. Please compare against the TradingView original.
13. **Manual-only items:** sector trend, market breadth, circuit band, earnings dates, management quality.
14. **Mutual fund and shareholding data** are only used if you supply a Screener.in or Trendlyne export; free APIs do not provide them reliably.
15. Data comes from Yahoo Finance (unofficial, adjusted prices, occasional gaps or delisted symbols). Is that acceptable, or does he prefer another source?

**D. Honest expectations:** no rule set here has verified accuracy. The source PDF states roughly 31-33% accuracy for the Heiken Ashi approach, profits depend on winners being larger than losers, and our own backtest is a handful of trades. Before any real money, the full rule set needs a proper multi-stock, multi-year backtest including costs and slippage, then paper trading.

---

*Educational purposes only. Not financial advice. Verify data independently.*
