"""Elder's framework: Triple Screen, Impulse, channels, Trade Apgar (guide section 8)."""
from base import RuleResult, INFO
from indicators import ema, impulse, weekly, force_index, macd_hist, channel


def evaluate(df, cfg, stop_pct, reward_risk):
    c = cfg["elder"]
    r = RuleResult("elder")
    close = df["Close"]
    last = close.iloc[-1]
    wk = weekly(df)

    # Screen 1: weekly tide
    w13 = ema(wk["Close"], 13)
    w_up = w13.iloc[-1] > w13.iloc[-2]
    wmh = macd_hist(wk["Close"])
    w_imp, d_imp = impulse(wk["Close"]).iloc[-1], impulse(close).iloc[-1]
    r.add("Weekly 13 EMA rising (Screen 1)", w_up)
    r.add("Weekly MACD histogram rising", wmh.iloc[-1] > wmh.iloc[-2])
    r.add("Weekly Impulse not red", w_imp != "red", f"weekly {w_imp}")
    r.add("Daily Impulse not red", d_imp != "red", f"daily {d_imp}")
    if w_imp == "red" or d_imp == "red":
        r.block(f"Impulse system forbids buying (weekly {w_imp}, daily {d_imp})")

    # Overextension
    lo, hi = channel(df, c["channel_ema"], c["channel_lookback"], c["channel_coverage"])
    r.extra.update(upper_channel=float(hi.iloc[-1]), lower_channel=float(lo.iloc[-1]))
    r.add("Not above the upper channel line", last <= hi.iloc[-1], f"close {last:.2f}, upper channel {hi.iloc[-1]:.2f}")
    if last > hi.iloc[-1]:
        r.block("Price is above the upper channel line (never buy stretched prices)")

    # Entry timing (informational: breakouts and pullbacks are different styles)
    f2 = force_index(df, c["force_short"]).iloc[-1]
    v13, v26 = ema(close, c["value_fast"]).iloc[-1], ema(close, c["value_slow"]).iloc[-1]
    in_value = min(v13, v26) * 0.99 <= last <= max(v13, v26) * 1.01
    r.add("Pullback to value zone (entry timing)", INFO, f"in value zone: {in_value}; 2-day Force Index {'below' if f2 < 0 else 'above'} zero")

    # Reward to risk
    if reward_risk is not None:
        r.add("Reward-to-risk at least 2:1", reward_risk >= c["min_reward_risk"], f"{reward_risk:.2f} (target = upper channel)")

    # Trade Apgar (5 questions, 0/1/2)
    e50 = ema(close, 50)
    hi252 = df["High"].tail(252).max()
    room = (hi252 - last) / last * 100
    volr = df["Volume"].iloc[-1] / df["Volume"].tail(20).mean()
    q = {
        "Weekly trend up": 0 if w_imp == "red" or not w_up else (2 if w_imp == "green" else 1),
        "Above rising 50 EMA": 2 if last > e50.iloc[-1] and e50.iloc[-1] > e50.iloc[-5] else (1 if last > e50.iloc[-1] else 0),
        "Room before major resistance": 2 if room <= 0.5 or room >= 2 * stop_pct else (1 if room >= stop_pct else 0),
        "Volume above average": 2 if volr >= 1.25 else (1 if volr >= 1.0 else 0),
        "Stop within limit": 2 if stop_pct <= 0.75 * cfg["darvas"]["stop_max_pct"] else (1 if stop_pct <= cfg["darvas"]["stop_max_pct"] else 0),
    }
    total = sum(q.values())
    ok = total >= c["apgar_min"] and 0 not in q.values()
    r.extra["apgar"] = (total, q)
    r.add(f"Trade Apgar {total}/10 (need {c['apgar_min']}+, no zeros)", ok, ", ".join(f"{k}: {v}" for k, v in q.items()))
    r.add("Broad-market health (NH-NL, % above 50 DMA)", "MANUAL", "build NSE breadth gauges separately")
    r.add("Earnings/dividend date not imminent", "MANUAL", "check the corporate calendar")
    return r
