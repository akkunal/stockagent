"""Darvas Box breakout screen (guide section 6). Fuzzy terms are given
numeric definitions in config.yaml (guide 6.12)."""
import numpy as np

from base import RuleResult, PASS, FAIL, MANUAL, INFO
from indicators import ema


def find_box(df, c):
    """Return (box_top, box_bottom, breakout_index or None).
    A breakout is the most recent bar in the last N whose close is above the
    highest high of the L bars before it."""
    L, N = c["box_lookback"], c["breakout_recent_bars"]
    n = len(df)
    for i in range(n - 1, max(n - 1 - N, L) - 1, -1):
        window = df.iloc[i - L:i]
        top = window["High"].max()
        # valid only if the breakout bar closed above the box AND price is still above it now
        if df["Close"].iloc[i] > top and df["Close"].iloc[-1] > top:
            return top, window["Low"].min(), i
    window = df.iloc[n - L:]
    return window["High"].max(), window["Low"].min(), None


def evaluate(df, cfg, liquidity):
    c = cfg["darvas"]
    r = RuleResult("darvas")
    close = df["Close"]
    last = close.iloc[-1]
    n = len(df)
    top, bottom, bi = find_box(df, c)
    r.extra.update(box_top=float(top), box_bottom=float(bottom))

    # 6.1 box and breakout
    height = (top - bottom) / top * 100
    r.add("Tight box", height <= c["tight_box_pct"], f"box height {height:.1f}% (limit {c['tight_box_pct']}%)")
    r.add("Close above box top (breakout)", bi is not None,
          f"breakout {n - 1 - bi} bars ago" if bi is not None else f"close {last:.2f} vs box top {top:.2f}")
    ext = (last - top) / top * 100
    if bi is not None:
        r.add("Not extended / chasing", 0 <= ext <= c["max_extension_pct"], f"{ext:.1f}% above box top (limit {c['max_extension_pct']}%)")
    else:
        # was there a recent breakout that has since failed (closed back inside the box)?
        L, N = c["box_lookback"], c["breakout_recent_bars"]
        failed = False
        for i in range(n - 2, max(n - 1 - N, L) - 1, -1):
            t_i = df.iloc[i - L:i]["High"].max()
            if df["Close"].iloc[i] > t_i and df["Close"].iloc[-1] <= t_i:
                failed = True
                break
        r.extra["failed_breakout"] = failed
        if failed:
            r.add("Breakout still holding", False, "a recent breakout closed back inside/below the box, treat as failed")
    if bi is not None:
        vol_ratio = df["Volume"].iloc[bi] / df["Volume"].iloc[bi - 20:bi].mean()
        r.add("Breakout volume above average", vol_ratio >= 1.0, f"{vol_ratio:.2f}x 20-day average")

        # 6.7 follow-through
        after = close.iloc[bi:]
        pos = int((after.diff().iloc[1:] > 0).sum()) if len(after) > 1 else 0
        consecutive = 0
        for k in range(len(after) - 1, 0, -1):
            if after.iloc[k] > after.iloc[k - 1]:
                consecutive += 1
            else:
                break
        if len(after) - 1 < c["follow_through_min"] and consecutive == len(after) - 1:
            r.add("Follow-through candles", MANUAL, f"only {len(after) - 1} bar(s) since breakout, wait for confirmation")
        else:
            r.add("Follow-through candles", consecutive >= c["follow_through_min"],
                  f"{consecutive} consecutive positive closes (want {c['follow_through_min']}-{c['follow_through_max']})")

        # 6.9 rejection candles
        bo = df.iloc[bi]
        rng = bo["High"] - bo["Low"]
        wick = (bo["High"] - max(bo["Open"], bo["Close"])) / rng if rng else 0
        r.add("Breakout candle has no long upper wick", wick < c["rejection_wick_ratio"], f"upper wick {wick:.0%} of range")
    else:
        r.add("Follow-through candles", MANUAL, "no breakout yet")

    box = df.iloc[(bi if bi is not None else n) - c["box_lookback"]:(bi if bi is not None else n)]
    rngs = (box["High"] - box["Low"]).replace(0, np.nan)
    wicks = (box["High"] - box[["Open", "Close"]].max(axis=1)) / rngs
    near_top = box["High"] >= top * 0.99
    rej = int(((wicks > c["rejection_wick_ratio"]) & near_top).sum())
    r.add("No repeated rejection candles at box top", rej < 2, f"{rej} rejection candle(s) near the top inside the box")

    # 6.2 circuits and liquidity
    ret = close.pct_change() * 100
    recent = df.tail(60)
    rr = ret.tail(60).abs()
    stuck = ((recent["Close"] == recent["High"]) | (recent["Close"] == recent["Low"])) & (rr >= c["circuit_move_pct"])
    circ = int(stuck.sum())
    r.add("Not circuit-prone (proxy)", circ <= c["circuit_days_max"], f"{circ} circuit-like day(s) in last 60 sessions")
    if circ > c["circuit_days_max"]:
        r.block("Circuit-prone stock")
    avg_vol = df["Volume"].tail(20).mean()
    turnover = (df["Volume"] * close).tail(20).mean()
    r.add("Liquidity", avg_vol >= liquidity["min_avg_volume"] and turnover >= liquidity["min_avg_turnover"],
          f"avg volume {avg_vol:,.0f}, turnover Rs {turnover / 1e7:.2f} cr/day")
    r.add("Current circuit limit", MANUAL, "check the live circuit band on NSE before ordering")

    # 6.4 volatility
    surge = ret.tail(60)
    flagged = False
    for i in range(len(surge) - 2):
        if surge.iloc[i] >= c["surge_pct"] and (1 + surge.iloc[i + 1] / 100) * (1 + surge.iloc[i + 2] / 100) - 1 <= -c["reversal_pct"] / 100:
            flagged = True
    r.add("No sharp surge-and-reverse (60 sessions)", not flagged)
    if flagged:
        r.block("Surge-and-reverse price action")

    # 6.5 moving averages
    ef, es = ema(close, c["ema_fast"]), ema(close, c["ema_slow"])
    k = c["ema_cross_recent_bars"]
    crossed = bool(((ef.shift() <= es.shift()) & (ef > es)).tail(k).any())
    trending = ef.iloc[-1] > es.iloc[-1] and ef.iloc[-1] > ef.iloc[-2]
    r.add("20 EMA above 50 EMA (crossed recently or trending up)", trending or crossed,
          f"20 EMA {ef.iloc[-1]:.2f}, 50 EMA {es.iloc[-1]:.2f}, crossed in last {k} bars: {crossed}")
    r.add("Price above 20 and 50 EMA", last > ef.iloc[-1] and last > es.iloc[-1])
    dist = (last - es.iloc[-1]) / last * 100
    r.add("50 EMA within limit of entry", dist <= c["ema_distance_max_pct"], f"{dist:.1f}% (limit {c['ema_distance_max_pct']}%)")

    # 6.8 young stock
    mult = last / close.min()
    r.add("Not an excessively extended multi-bagger", mult <= c["young_max_multiple"],
          f"{mult:.1f}x the lowest close in loaded history (limit {c['young_max_multiple']}x)")

    # 6.6 sector
    r.add("Sector supportive", MANUAL, "check the sector index trend on a chart")

    # 6.10 stop within limit
    stop = bottom
    sp = (last - stop) / last * 100
    r.extra.update(structural_stop=float(stop) if bi is not None else None, stop_pct=float(sp), breakout_index=bi)
    if bi is not None:
        # the box-bottom stop only matters when there is a live breakout to enter
        r.add("Structural stop within limit", sp <= c["stop_max_pct"], f"box-bottom stop is {sp:.1f}% below entry (limit {c['stop_max_pct']}%)")
        if sp > c["stop_max_pct"]:
            r.block(f"Structural stop {sp:.1f}% exceeds {c['stop_max_pct']}% limit, skip the trade")
    return r
