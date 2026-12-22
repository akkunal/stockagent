"""Momentum leader profile (derived from the 10 winning trades, see study.py).

One vectorised implementation is used by both the backtest and the live agent,
so what is tested is exactly what is shown. All signals use only data up to and
including each bar's close (no look-ahead); weekly Impulse uses the last
COMPLETED week.
"""
import numpy as np
import pandas as pd

from base import RuleResult, PASS, FAIL, INFO
from indicators import ema, rsi, atr, impulse, weekly

DEFAULTS = {
    "near_high_pct": 5,        # close within this % of the 52-week high
    "rs_days": 126,            # relative strength window (sessions)
    "rs_min": 15,              # outperform Nifty by at least this many points
    "rsi_lo": 55, "rsi_hi": 75,
    "ext_ema50_max": 16,       # close no more than this % above the 50 EMA
    "box_len": 20,
    "coil_box_max": 22,        # max 20-bar box height % for a coiled setup
    "coil_below_max": 5,       # coiled: within this % below the box top
    "breakout_above_max": 5,   # breakout: no more than this % above the box top
    "atr_mult": 2.5, "stop_cap": 12,
    "exit_ema": 50,            # trailing exit: close below this EMA (50 tested better than 20)
    "min_bars": 200,
}


def params(cfg=None):
    p = dict(DEFAULTS)
    if cfg and isinstance(cfg.get("momentum"), dict):
        p.update(cfg["momentum"])
    return p


def _weekly_colour(df):
    wk = weekly(df)
    col = impulse(wk["Close"]) if len(wk) > 30 else pd.Series("blue", index=wk.index)
    # a week's value is known at that week's Friday close, so forward-fill = last completed week
    return col.reindex(df.index, method="ffill")


def compute(df, bench=None, p=None):
    """Per-bar features and boolean setup columns."""
    p = p or DEFAULTS
    c, h, l, v = df["Close"], df["High"], df["Low"], df["Volume"]
    f = pd.DataFrame(index=df.index)
    f["close"] = c
    e20, e50, e200 = ema(c, 20), ema(c, 50), ema(c, 200)
    ex = ema(c, p["exit_ema"])
    f["ema20"], f["ema50"], f["ema_exit"] = e20, e50, ex

    n = len(df)
    f["warm"] = np.arange(n) >= p["min_bars"]
    f["trend"] = (e20 > e50) & (c > e50) & (c > e200)
    hi252 = h.rolling(252, min_periods=120).max()
    f["off_high_pct"] = (c / hi252 - 1) * 100
    f["near_high"] = f["off_high_pct"] >= -p["near_high_pct"]
    if bench is not None:
        b = bench.reindex(df.index).ffill()
        f["rs"] = (c.pct_change(p["rs_days"]) - b.pct_change(p["rs_days"])) * 100
    else:
        f["rs"] = np.nan
    f["rs_ok"] = f["rs"] >= p["rs_min"]
    f["rsi"] = rsi(c)
    f["rsi_ok"] = f["rsi"].between(p["rsi_lo"], p["rsi_hi"])
    f["ext50_pct"] = (c / e50 - 1) * 100
    f["not_ext"] = f["ext50_pct"] <= p["ext_ema50_max"]
    wcol, dcol = _weekly_colour(df), impulse(c)
    f["wk_imp"], f["d_imp"] = wcol, dcol
    f["imp_ok"] = (wcol != "red") & (dcol != "red")

    L = p["box_len"]
    top = h.shift(1).rolling(L).max()
    bot = l.shift(1).rolling(L).min()
    f["box_top"], f["box_bot"] = top, bot
    f["box_h"] = (top - bot) / top * 100
    f["breakout"] = (c > top) & (c <= top * (1 + p["breakout_above_max"] / 100))
    f["coiled"] = (c <= top) & (c >= top * (1 - p["coil_below_max"] / 100)) & (f["box_h"] <= p["coil_box_max"]) & (c > e20)
    a = atr(df)
    f["atr_pct"] = a / c * 100
    f["stop_pct"] = np.minimum(p["atr_mult"] * f["atr_pct"], p["stop_cap"])
    f["stop"] = c * (1 - f["stop_pct"] / 100)
    f["setup_kind"] = np.where(f["breakout"], "breakout", np.where(f["coiled"], "coiled", ""))
    return f


# filters that can be switched off for ablation testing
FILTERS = ["trend", "near_high", "rs_ok", "rsi_ok", "not_ext", "imp_ok"]


def setup_series(f, drop=(), only_kind=None):
    s = f["warm"] & (f["breakout"] | f["coiled"])
    if only_kind:
        s &= f[only_kind]
    for k in FILTERS:
        if k not in drop:
            s &= f[k].fillna(False)
    return s.fillna(False)


def evaluate(df, bench, cfg=None):
    """Live evaluation on the latest bar: a RuleResult with plain-English checks."""
    p = params(cfg)
    f = compute(df, bench, p)
    x = f.iloc[-1]
    r = RuleResult("momentum")
    r.add("Trend: 20 EMA above 50 EMA, close above 50 and 200 EMA", bool(x.trend))
    r.add(f"Within {p['near_high_pct']}% of the 52-week high", bool(x.near_high), f"{x.off_high_pct:.1f}% from the high")
    if np.isnan(x.rs):
        r.add("Relative strength vs Nifty", INFO, "not enough history")
    else:
        r.add(f"Outperforming Nifty by {p['rs_min']}+ points over {p['rs_days']} sessions", bool(x.rs_ok), f"{x.rs:+.0f} points")
    r.add(f"RSI between {p['rsi_lo']} and {p['rsi_hi']}", bool(x.rsi_ok), f"RSI {x.rsi:.0f}")
    r.add(f"Not stretched: within {p['ext_ema50_max']}% of the 50 EMA", bool(x.not_ext), f"{x.ext50_pct:.1f}% above")
    r.add("Impulse not red (weekly or daily)", bool(x.imp_ok), f"weekly {x.wk_imp}, daily {x.d_imp}")
    kind = x.setup_kind
    r.add("Setup shape: breakout or coiled near the box top", bool(kind),
          {"breakout": "closed above the 20-day box top", "coiled": f"within {p['coil_below_max']}% below the box top, box {x.box_h:.0f}% tall",
           "": f"close {x.close:.2f} vs box top {x.box_top:.2f}, box {x.box_h:.0f}% tall"}[kind])
    setup = bool(setup_series(f).iloc[-1])
    r.extra.update(setup=setup, setup_kind=kind or None, stop=float(x.stop), stop_pct=float(x.stop_pct),
                   trail_exit=float(x.ema_exit), features=x.to_dict())
    return r
