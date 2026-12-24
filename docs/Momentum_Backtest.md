# Momentum leader profile: design and backtest

Educational research notes, not investment advice. Results are historical, include a 0.2% round-trip cost, and exclude slippage.

## Where the rules came from
Ten stocks bought between June and December 2026 (12 entries including two pyramids) were replayed as of their buy dates. All 12 had: 20 EMA above 50 EMA, price above the 200-day average, within 0.4-4.4% of the 52-week high, 6-month outperformance of 20-92 points vs Nifty, RSI 56-73, and the Impulse system never red. The old rules blocked most of them: the box-bottom stop was wider than 12% on 9 of 12, the upper-channel target left almost no room, the 8% "tight box" limit failed 11 of 12, and the Slingshot cross had not fired on any.

## The profile (`momentum.py`)
Setup on a bar's close: 20 EMA > 50 EMA, close > 50 and 200 EMA, within 5% of the 52-week high, 6-month relative strength vs Nifty of at least +15 points, RSI 55-75, close within 16% of the 50 EMA, weekly and daily Impulse not red, and either a breakout (close up to 5% above the 20-day box top) or a coiled base (within 5% below the box top, box height 22% or less, close above the 20 EMA).
Stop: 2.5 x ATR(14), capped at 12%. Exit: first close below the 50 EMA (exit next open). No fixed profit target. Entry: next open.
The same vectorised code runs in the live agent and the backtest, and was checked for look-ahead (540 comparisons, 0 mismatches).

## Backtest (Nifty 500 constituents, about 5 years of daily data)
Test set: 499 stocks, signals from late 2022. Survivorship bias: the list is today's Nifty 500, so past losers that dropped out are missing. Controls share the bias.

| Variant (EMA50 exit) | Trades | Win % | Avg % | Median % | Profit factor | Avg R |
|---|---|---|---|---|---|---|
| Full profile | 2,473 | 38.3 | +4.80 | -3.12 | 2.27 | 0.57 |
| Random entries, same exits (2 runs) | ~14,800 | ~38 | +1.39 | -0.89 | 1.71 | 0.17 |
| Trend + Impulse only | 6,788 | 33.1 | +3.66 | -2.48 | 2.15 | 0.45 |
| Without RS filter | 3,284 | 39.4 | +4.83 | -2.51 | 2.43 | 0.63 |
| Without near-high filter | 3,491 | 35.6 | +4.27 | -3.31 | 2.14 | 0.49 |
| Without extension filter | 2,612 | 38.2 | +5.08 | -3.24 | 2.29 | 0.59 |
| Breakout only | 1,718 | 37.0 | +4.55 | -3.61 | 2.12 | 0.54 |
| Coiled only | 2,371 | 37.5 | +4.49 | -3.28 | 2.19 | 0.54 |

With a 20 EMA exit instead: average +1.51%, profit factor 1.56 (random entries +0.55%, 1.30).

By signal year (full profile, EMA50 exit):

| Year | Trades | Win % | Avg % | Profit factor |
|---|---|---|---|---|
| 2022 | 156 | 30.1 | -0.57 | 0.86 |
| 2023 | 662 | 54.4 | +16.12 | 6.95 |
| 2024 | 692 | 31.2 | +0.88 | 1.19 |
| 2025 | 394 | 33.0 | +0.72 | 1.19 |
| 2026 | 569 | 33.9 | +0.67 | 1.17 |

## What this does and does not show
- The profile beat random entries using the same exits, on average and in profit factor.
- Most of that edge comes from the trend filter and the wider trailing exit. The extra filters taken from the winning trades (relative strength, near-high, RSI, extension, Impulse) added little on their own. Near-high helped slightly. Relative strength did not improve results.
- About 62% of trades lose. The median trade lost about 3%. Profits come from the right tail (the best 5% of trades gained 43% or more), so many small losses are normal.
- The result is strongly regime dependent: 2023 (a strong bull run) produced most of the edge, 2022 lost money, and 2024-2026 were thin (profit factor about 1.2) before slippage.
- Worst single trade was -77% (a gap down), so the 12% stop cap does not protect against gaps.
- The signal fires on about 7% of eligible stock-days, so it is a broad screen. Position limits and a market filter would be needed in practice.
- This is per-trade, not a portfolio simulation, and the exit (EMA50 vs EMA20) was chosen after seeing both results.
- The 12 hand-picked winners were used to design the filters, so 11 of 12 firing on them is not independent evidence.


## Market gate (breadth)

Added after testing 8 market states on the same Nifty 500 backtest (489 stocks, EMA50 exit, 0.2% cost).
"Breadth" = share of Nifty 500 stocks closing above their own 50 EMA, computed daily by `breadth.py`.

| Market filter | Trades | Avg/trade | Profit factor |
|---|---|---|---|
| None | 2,473 | +4.80% | 2.27 |
| Nifty above 50 EMA | 2,185 | +5.01% | 2.35 |
| Breadth above 50% | 2,210 | +5.16% | 2.38 |
| **Breadth above 60% (used)** | 1,852 | +6.29% | 2.76 |
| Breadth below 50% (inverse) | 1,125 | +2.41% | 1.61 |

Breadth above 60% was better both before and after June 2025 (profit factor 3.16 and 1.61, against 2.83 and 1.23
with no filter). Caveats: only 50% and 60% were tried, 60% was picked as the better, survivorship bias remains,
and the 2023 rally still dominates the totals. When breadth is below 60% the agent does not show BUY SETUP; it shows
the normal verdict plus "Momentum setup on hold". If breadth data is unavailable the gate is skipped and the page says so.
`breadth.json` is refreshed every weekday by a GitHub Action (`.github/workflows/breadth.yml`).

## Supertrend test (Dec 2026)
Same Nifty 500 data, same exits and costs. Supertrend is ATR bands that flip with the trend (`indicators.supertrend`).

| Variant | Trades | Win % | Avg % | Profit factor |
|---|---|---|---|---|
| Baseline profile (EMA50 exit) | 2,473 | 38.3 | +4.80 | 2.27 |
| + Supertrend(10,3) bullish | 2,376 | 38.0 | +4.73 | 2.22 |
| + Supertrend(7,2) bullish | 2,415 | 38.3 | +4.88 | 2.28 |
| + Supertrend(10,3) flipped bullish in last 15 bars | 1,123 | 37.6 | +5.41 | 2.41 |
| Exit on Supertrend(10,3) instead of EMA50 | 2,535 | 39.3 | +4.45 | 2.19 |
| Setups while Supertrend bearish (inverse) | 449 | 36.3 | +3.10 | 1.88 |

Conclusion: as a filter or an exit, Supertrend adds nothing, because the 20/50 EMA trend rules already capture the same information. The "fresh flip" variant raised profit factor a little but halved the trades and was worse in 2024, so it was not adopted. Supertrend is shown on the stock page as information only and does not change the verdict.
