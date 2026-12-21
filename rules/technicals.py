"""General technical health and candlestick patterns (guide sections 4 and 5)."""
from base import RuleResult, INFO
from indicators import ema, rsi, macd_hist


def candle_patterns(df):
    """Name the candlestick patterns present on the last bars."""
    o, h, l, c = (df[k].values for k in ("Open", "High", "Low", "Close"))
    body = lambda i: abs(c[i] - o[i])
    rng = lambda i: h[i] - l[i]
    green = lambda i: c[i] > o[i]
    red = lambda i: c[i] < o[i]
    found = []
    i, p, q = -1, -2, -3
    if red(p) and green(i) and o[i] <= c[p] and c[i] >= o[p]:
        found.append(("Bullish engulfing", "bullish"))
    if green(p) and red(i) and o[i] >= c[p] and c[i] <= o[p]:
        found.append(("Bearish engulfing", "bearish"))
    lw = min(o[i], c[i]) - l[i]
    uw = h[i] - max(o[i], c[i])
    if body(i) > 0 and lw >= 2 * body(i) and uw <= body(i):
        found.append(("Hammer", "bullish"))
    if body(i) > 0 and uw >= 2 * body(i) and lw <= body(i):
        found.append(("Shooting star", "bearish"))
    if rng(i) > 0 and body(i) <= 0.1 * rng(i):
        found.append(("Doji", "neutral"))
    if red(q) and body(p) < 0.5 * body(q) and green(i) and c[i] > (o[q] + c[q]) / 2:
        found.append(("Morning star", "bullish"))
    if green(q) and body(p) < 0.5 * body(q) and red(i) and c[i] < (o[q] + c[q]) / 2:
        found.append(("Evening star", "bearish"))
    if all(green(k) for k in (i, p, q)) and c[i] > c[p] > c[q]:
        found.append(("Three white soldiers", "bullish"))
    if all(red(k) for k in (i, p, q)) and c[i] < c[p] < c[q]:
        found.append(("Three black crows", "bearish"))
    return found


def evaluate(df, cfg, bench=None):
    c = cfg["technicals"]
    r = RuleResult("technicals")
    close = df["Close"]
    last = close.iloc[-1]
    e50, e200 = ema(close, 50), ema(close, 200)
    r.add("Above 200-day average", last > e200.iloc[-1], f"{last:.2f} vs {e200.iloc[-1]:.2f}")
    r.add("50-day above 200-day (golden cross state)", e50.iloc[-1] > e200.iloc[-1])
    hi1, hi0 = df["High"].tail(20).max(), df["High"].iloc[-40:-20].max()
    lo1, lo0 = df["Low"].tail(20).min(), df["Low"].iloc[-40:-20].min()
    r.add("Higher highs and higher lows (20-bar swings)", hi1 > hi0 and lo1 > lo0)
    rs = rsi(close).iloc[-1]
    r.add("RSI not extremely overbought", rs < c["rsi_overbought"], f"RSI {rs:.0f}")
    mh = macd_hist(close)
    r.add("MACD histogram rising", mh.iloc[-1] > mh.iloc[-2], f"{mh.iloc[-1]:.3f}")
    up = df["Volume"].where(close.diff() > 0).tail(20).mean()
    dn = df["Volume"].where(close.diff() < 0).tail(20).mean()
    r.add("Volume confirms (up-day volume above down-day volume)", up > dn)
    if bench is not None and len(bench) > c["rs_lookback_days"]:
        k = c["rs_lookback_days"]
        s, b = last / close.iloc[-k] - 1, bench.iloc[-1] / bench.iloc[-k] - 1
        r.add("Outperforming the benchmark", s > b, f"{s:+.1%} vs {b:+.1%} over {k} sessions")
    pats = candle_patterns(df)
    r.extra["patterns"] = pats
    for name, kind in pats:
        r.add(f"Candle pattern: {name}", INFO, kind + " (needs context and confirmation)")
    return r
