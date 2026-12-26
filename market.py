"""Market overview numbers for the home page, built from the same prices the scan downloads.

Writes market.json: 52-week highs/lows, top gainers/losers, Nifty and India VIX (1 month),
sector 1-month advances and 1-year average change. All from daily closes (updated after the close).
"""
import math

import pandas as pd


def _n(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, nd)


def _series(sym, days=23):
    """Last ~month of closes. Retries (Yahoo throttles shared CI addresses); None if it still fails."""
    import time
    import yfinance as yf
    h = None
    for i in range(4):
        try:
            h = yf.Ticker(sym).history(period="3mo", auto_adjust=False)["Close"].dropna().tail(days)
            if len(h) >= 5:
                break
        except Exception:
            pass
        time.sleep(6 * (i + 1))
    if h is None or len(h) < 5:
        return None
    return {"d": [str(i.date()) for i in h.index], "c": [_n(v) for v in h.values],
            "last": _n(h.iloc[-1]), "chg": _n((h.iloc[-1] / h.iloc[-2] - 1) * 100),
            "chg_month": _n((h.iloc[-1] / h.iloc[0] - 1) * 100)}


def _previous(key):
    """Keep yesterday's value when a fetch fails, so the page never goes blank."""
    try:
        import json, os
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "market.json"), encoding="utf-8")).get(key)
    except Exception:
        return None


def _volx(df):
    """Average volume of the last 5 sessions divided by the 1-year average volume."""
    v = df["Volume"]
    if len(v) < 252 or not v.tail(252).mean():
        return None
    return float(v.tail(5).mean() / v.tail(252).mean())


def _holdings():
    """Quarterly FII/DII lists written by holdings.py (weekly job); empty if not there yet."""
    try:
        import json, os
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "holdings.json"), encoding="utf-8"))
    except Exception:
        return None


def build(all_prices, liquid, meta):
    """all_prices/liquid: {symbol: OHLCV frame}; meta: {symbol: (name, sector)}."""
    from collections import Counter
    # Day-based lists use only stocks whose last bar is the most common date (avoids mixing sessions)
    day = Counter(df.index[-1].date() for df in liquid.values()).most_common(1)[0][0]
    rows = []
    for s, df in liquid.items():
        if df.index[-1].date() != day:
            continue
        c = df["Close"]
        last, prev = c.iloc[-1], c.iloc[-2]
        rows.append({"s": s, "n": meta.get(s, ("", ""))[0], "p": _n(last), "chg": _n((last / prev - 1) * 100),
                     "turn": float((df["Volume"] * c).tail(20).mean()),
                     "at_high": bool(last >= c.tail(252).max()), "at_low": bool(last <= c.tail(252).min()),
                     "vx": _volx(df), "wk": _n((last / c.iloc[-6] - 1) * 100) if len(c) > 6 else None})
    top = lambda lst: [{k: r[k] for k in ("s", "n", "p", "chg")} for r in lst[:10]]
    highs = sorted((r for r in rows if r["at_high"]), key=lambda r: -r["turn"])
    lows = sorted((r for r in rows if r["at_low"]), key=lambda r: -r["turn"])
    gain = sorted(rows, key=lambda r: -(r["chg"] or -999))
    lose = sorted(rows, key=lambda r: (r["chg"] if r["chg"] is not None else 999))

    sect = {}
    for s, df in all_prices.items():
        sec = meta.get(s, ("", ""))[1]
        if not sec or len(df) < 24:
            continue
        c = df["Close"]
        d = sect.setdefault(sec, {"m": [], "y": []})
        d["m"].append(c.iloc[-1] / c.iloc[-23] - 1)
        if len(c) >= 253:
            d["y"].append(c.iloc[-1] / c.iloc[-253] - 1)
    monthly, yearly = [], []
    for sec, d in sect.items():
        if len(d["m"]) >= 5:
            monthly.append({"sector": sec, "adv": _n(sum(x > 0 for x in d["m"]) / len(d["m"]) * 100, 0),
                            "avg": _n(sum(d["m"]) / len(d["m"]) * 100, 1), "n": len(d["m"])})
        if len(d["y"]) >= 5:
            yearly.append({"sector": sec, "avg": _n(sum(d["y"]) / len(d["y"]) * 100, 1), "n": len(d["y"])})
    monthly.sort(key=lambda r: -r["adv"])
    yearly.sort(key=lambda r: -r["avg"])
    surge = sorted((r for r in rows if r["vx"] and r["vx"] >= 5 and (r["wk"] or 0) > 0), key=lambda r: -r["vx"])
    hd = _holdings()
    try:   # headlines for the home page; a failure just leaves the box out
        import news
        nw = news.market_box([r["s"] for r in surge[:3]] + [r["s"] for r in gain[:2]] + [r["s"] for r in lose[:1]])
    except Exception:
        nw = []
    return {
        "asof": str(day),
        "volx": {"count": len(surge), "top": [{"s": r["s"], "n": r["n"], "p": r["p"], "vx": round(r["vx"], 1), "wk": r["wk"]} for r in surge[:10]]},
        "news": nw,
        "mf": hd["mf"] if hd else [], "fii": hd["fii"] if hd else [], "hold_asof": hd["asof"] if hd else None,
        "highs": {"count": len(highs), "top": top(highs)}, "lows": {"count": len(lows), "top": top(lows)},
        "gainers": top(gain), "losers": top(lose),
        "nifty": _series("^NSEI") or _previous("nifty"), "vix": _series("^INDIAVIX") or _previous("vix"),
        "sector_month": monthly, "sector_year": yearly,
    }
