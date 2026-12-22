"""Market breadth: share of Nifty 500 stocks trading above their own 50 EMA.

Backtest finding (docs/Momentum_Backtest.md): momentum setups taken when breadth was
above 60% did clearly better than setups taken at other times.

  python breadth.py          writes breadth.json (run daily after the 3:30 pm IST close)

The agent calls load() to read it. A GitHub Action refreshes breadth.json every weekday.
"""
import json
import os
import time
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
FILE = HERE / "breadth.json"
RAW_URL = os.environ.get("BREADTH_URL", "https://raw.githubusercontent.com/akkunal/stockagent/main/breadth.json")
MAX_AGE_DAYS = 6          # older than this = treated as unavailable (fail open, with a note)
_cache = {"t": 0, "v": None}


def compute(min_bars=100):
    import pandas as pd
    import data as D  # noqa: F401  (also wires up the corporate CA bundle if present)
    import yfinance as yf
    from indicators import ema

    syms = [s.strip() for s in pd.read_csv(HERE / "universe" / "nifty500.csv")["Symbol"].dropna()]
    above = total = 0
    last = None
    for i in range(0, len(syms), 100):
        chunk = [s + ".NS" for s in syms[i:i + 100]]
        raw = yf.download(chunk, period="1y", interval="1d", auto_adjust=True, progress=False, threads=True, group_by="ticker")
        for t in chunk:
            try:
                c = raw[t]["Close"].dropna()
            except Exception:
                continue
            if len(c) < min_bars:
                continue
            total += 1
            above += int(c.iloc[-1] > ema(c, 50).iloc[-1])
            last = c.index[-1] if last is None or c.index[-1] > last else last
    if total < 300:
        raise RuntimeError(f"only {total} stocks had usable data; refusing to publish a breadth number")
    return {"asof": str(last.date()), "breadth_pct": round(above / total * 100, 1), "stocks": total,
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def _fresh(d):
    try:
        return (date.today() - date.fromisoformat(d["asof"])).days <= MAX_AGE_DAYS
    except Exception:
        return False


def load():
    """Latest breadth dict or None. Reads the published file (cached 30 min), then the local copy."""
    if time.time() - _cache["t"] < 1800 and _cache["v"] is not None:
        return _cache["v"]
    d = None
    if not os.environ.get("BREADTH_LOCAL_ONLY"):
        try:
            import requests
            r = requests.get(RAW_URL, timeout=4)
            if r.ok:
                d = r.json()
        except Exception:
            d = None
    if not d or not _fresh(d):
        try:
            local = json.loads(FILE.read_text(encoding="utf-8"))
            if _fresh(local) and (not d or local.get("asof", "") >= d.get("asof", "")):
                d = local
        except Exception:
            pass
    d = d if d and _fresh(d) else None
    _cache.update(t=time.time(), v=d)
    return d


if __name__ == "__main__":
    out = compute()
    FILE.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(out)
