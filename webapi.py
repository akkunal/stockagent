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
        "plan": {
            "entry": _f(p["entry"]), "stop": _f(p["stop"]), "stop_pct": _f(p["stop_pct"], 1),
            "target": _f(p["target"]), "reward_risk": _f(p["reward_risk"]),
            "shares": int(p["shares"]), "max_rupee_risk": _f(p["max_rupee_risk"], 0),
            "position_value": _f(p["position_value"], 0),
        },
        "modules": modules,
        "data_source_note": a["results"]["fundamentals"].extra.get("source", ""),
    }


def run(ticker, equity=None):
    """Analyse one stock. Raises ValueError for bad input."""
    import data as D
    from analyzer import analyze

    ticker = (ticker or "").strip()
    if not TICKER_RE.match(ticker):
        raise ValueError("Enter an NSE symbol such as TCS or RELIANCE (letters, digits, & and - only).")
    cfg = copy.deepcopy(load_config())
    if equity is not None:
        if not 10_000 <= equity <= 100_000_000:
            raise ValueError("Equity must be between 10,000 and 100,000,000.")
        cfg["account"]["equity"] = equity
    try:
        bench = D.load_prices(cfg["market"]["benchmark"], cfg["market"]["history_period"])["Close"]
    except Exception:
        bench = None
    return to_json(analyze(ticker, cfg, None, bench))
