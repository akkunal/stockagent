"""Smoothed Heiken Ashi and Chartink 'CM SLINGSHOT 02' rules (guide section 7)."""
from base import RuleResult, MANUAL
from indicators import ema, smoothed_heiken_ashi


def evaluate(df, cfg, liquidity):
    c = cfg["heiken"]
    r = RuleResult("heiken")
    close, vol = df["Close"], df["Volume"]
    last = close.iloc[-1]

    # Chartink scan conditions
    e_f, e_s = ema(close, c["ema_fast"]), ema(close, c["ema_slow"])
    k = c["cross_recent_bars"]
    crossed = bool(((e_f.shift() <= e_s.shift()) & (e_f > e_s)).tail(k).any())
    r.add("Close above 62 EMA", last > e_s.iloc[-1], f"close {last:.2f}, EMA {e_s.iloc[-1]:.2f}")
    r.add(f"38 EMA crossed above 62 EMA (last {k} bars)", crossed)
    r.add("Daily volume above 100,000", vol.iloc[-1] > liquidity["min_avg_volume"], f"{vol.iloc[-1]:,.0f}")
    r.extra["slingshot_scan"] = bool(last > e_s.iloc[-1] and crossed and vol.iloc[-1] > liquidity["min_avg_volume"])

    # Stage 2 proxy
    e150, e200 = ema(close, c["stage2_ema"]), ema(close, 200)
    stage2 = last > e150.iloc[-1] > e150.iloc[-10] and last > e200.iloc[-1]
    r.add("Uptrend / Stage 2 (proxy)", stage2, "close above rising 150 EMA and above 200 EMA")

    # Smoothed Heiken Ashi (approximation)
    ha = smoothed_heiken_ashi(df, c["smooth_length"])
    green = bool(ha["green"].iloc[-1])
    above = last > ha["close"].iloc[-1]
    r.add("Candle above indicator and green (approximation)", green and above,
          "smoothed Heiken Ashi is approximated, confirm on a chart")
    bars = 0
    while bars < len(ha) - 1 and ha["green"].iloc[-1 - bars]:
        bars += 1
    r.extra["bars_green"] = bars if green else 0
    r.extra["exit_signal"] = not green  # first red candle = exit (7.3)

    # Resistance
    lb = c["resistance_lookback"]
    prior_high = df["High"].iloc[-lb - 1:-1].max()
    broke = last > prior_high
    gap = (prior_high - last) / last * 100
    r.add("Resistance taken out, or not near strong resistance", broke or gap >= c["min_resistance_gap_pct"],
          f"{lb}-bar high {prior_high:.2f}, {'broken' if broke else f'{gap:.1f}% away'}")
    r.add("Next-day follow-through", close.iloc[-1] > close.iloc[-2], f"last close {last:.2f} vs previous {close.iloc[-2]:.2f}")
    r.add("Market not range-bound", MANUAL, "check the Nifty trend manually (strategy fails in sideways markets)")
    return r
