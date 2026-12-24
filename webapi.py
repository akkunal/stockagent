"""Shared helpers for the web API: validate input, run the analysis, return JSON-safe data."""
import copy
import math
import os
import re

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
TICKER_RE = re.compile(r"^[A-Za-z0-9&\-]{1,20}(\.(NS|BO))?$")


def load_config():
    with open(os.path.join(ROOT, "config.yaml"), encoding="utf-8") as f:
        return yaml.safe_load(f)


def _f(x, nd=2):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, nd)


def chart_data(a, bars=150):
    """Last `bars` candles with EMAs, the Darvas box and plan levels for the chart."""
    from indicators import ema

    df = a["df"]
    n = len(df)
    start = max(0, n - bars)
    e20, e50 = ema(df["Close"], 20), ema(df["Close"], 50)
    w = df.iloc[start:]
    ex = a["results"]["darvas"].extra
    bi = ex.get("breakout_index")
    box_end = bi if bi is not None else n
    box_start = max(start, box_end - 20)
    return {
        "dates": [d.strftime("%d %b %y") for d in w.index],
        "o": [_f(x) for x in w["Open"]], "h": [_f(x) for x in w["High"]],
        "l": [_f(x) for x in w["Low"]], "c": [_f(x) for x in w["Close"]],
        "ema20": [_f(x) for x in e20.iloc[start:]], "ema50": [_f(x) for x in e50.iloc[start:]],
        "box": {"from": box_start - start, "to": box_end - 1 - start,
                "top": _f(ex.get("box_top")), "bottom": _f(ex.get("box_bottom")), "live": bi is not None},
    }


def to_json(a):
    p = a["plan"]
    modules = {}
    for name, res in a["results"].items():
        modules[name] = {
            "score": _f(res.score, 0),
            "checks": [{"label": c.label, "status": c.status, "detail": c.detail} for c in res.checks],
        }
    return {
        "ticker": a["ticker"],
        "asof": str(a["asof"]),
        "verdict": a["verdict"],
        "score": _f(a["score"], 0),
        "price": _f(a["price"]),
        "entry_trigger": a.get("trigger"),
        "slingshot_scan": bool(a.get("slingshot")),
        "exit_signal": bool(a.get("exit_signal")),
        "blockers": a["blockers"],
        "market": ({"breadth_pct": a["market"]["breadth_pct"], "asof": a["market"]["asof"], "min": a.get("breadth_min", 60),
                    "on": bool(a.get("market_on", True)), "hold": bool(a.get("market_hold"))} if a.get("market") else None),
        "plan": {
            "entry": _f(p["entry"]), "stop": _f(p["stop"]), "stop_pct": _f(p["stop_pct"], 1),
            "target": _f(p["target"]), "reward_risk": _f(p["reward_risk"]),
            "shares": int(p["shares"]), "max_rupee_risk": _f(p["max_rupee_risk"], 0),
            "position_value": _f(p["position_value"], 0), "risk_per_share": _f(p["risk_per_share"], 4),
            "trail_exit": _f(p.get("trail_exit")), "exit_rule": p.get("exit_rule"),
        },
        "modules": modules,
        "chart": chart_data(a),
        "risk_pct": 2.0,
        "data_source_note": a["results"]["fundamentals"].extra.get("source", ""),
    }


def run(ticker, equity=None):
    """Analyse one stock. Raises ValueError for bad input."""
    import data as D
    from analyzer import analyze

    from resolve import resolve

    ticker, df = resolve(ticker)
    cfg = copy.deepcopy(load_config())
    if equity is not None:
        if not 10_000 <= equity <= 100_000_000:
            raise ValueError("Equity must be between 10,000 and 100,000,000.")
        cfg["account"]["equity"] = equity
    try:
        bench = D.load_prices(cfg["market"]["benchmark"], cfg["market"]["history_period"])["Close"]
    except Exception:
        bench = None
    out = to_json(analyze(ticker, cfg, None, bench, df=df))
    try:   # information only: Supertrend did not improve the backtest, so it never changes the verdict
        from indicators import supertrend
        line, bull = supertrend(df)
        last_flip = (bull != bull.shift(1)).to_numpy().nonzero()[0]
        bars = int(len(bull) - 1 - last_flip[-1]) if len(last_flip) else None
        out["supertrend"] = {"bull": bool(bull.iloc[-1]), "line": _f(line.iloc[-1]), "bars": bars}
    except Exception:
        out["supertrend"] = None
    return out
