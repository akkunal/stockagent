"""Near-live market overview straight from NSE's public live feeds (no delay beyond NSE's own).

Used by /api/live. Everything is filtered to the liquid stocks of the last daily scan, so
illiquid or junk series never show up in the lists. Any failure raises, and the page then keeps
showing the daily end-of-day data.
"""
import json, os, time, threading
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CA = os.path.join(HERE, "ca_bundle.pem") if os.path.exists(os.path.join(HERE, "ca_bundle.pem")) else True
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
     "Accept": "application/json, text/plain, */*", "Referer": "https://www.nseindia.com/market-data/live-equity-market"}
BASE = "https://www.nseindia.com/api/"
_lock = threading.Lock()
_cache = {"t": 0, "data": None}
_univ = {"t": 0, "names": {}}


def _liquid_names():
    """{symbol: company name} of the stocks in the daily scan (refreshed every 6 hours)."""
    if time.time() - _univ["t"] < 6 * 3600 and _univ["names"]:
        return _univ["names"]
    d = None
    try:
        r = requests.get(os.environ.get("SCAN_URL", "https://raw.githubusercontent.com/akkunal/stockagent/main/scan.json"), timeout=6)
        if r.ok:
            d = r.json()
    except Exception:
        d = None
    if d is None:
        try:
            d = json.load(open(os.path.join(HERE, "scan.json"), encoding="utf-8"))
        except Exception:
            d = {"rows": []}
    names = {r["s"]: r.get("n") or r["s"] for r in d.get("rows", [])}
    if names:
        _univ.update(t=time.time(), names=names)
    return names


def _session():
    s = requests.Session()
    s.get("https://www.nseindia.com", headers=H, timeout=10, verify=CA)
    return s


def _get(s, path):
    r = s.get(BASE + path, headers=H, timeout=12, verify=CA)
    r.raise_for_status()
    return r.json()


def _rows(var, names, up):
    """Merge the several 'top 20' lists NSE publishes, keep liquid EQ stocks, sort, top 10."""
    seen = {}
    for key in ("NIFTY", "NIFTYNEXT50", "FOSec", "SecGtr20", "allSec"):
        for x in (var.get(key) or {}).get("data", []):
            sym = x.get("symbol")
            if sym in names and (x.get("series") in (None, "EQ")) and sym not in seen:
                seen[sym] = {"s": sym, "n": names[sym], "p": x.get("ltp"), "chg": round(float(x.get("perChange")), 2)}
    rows = [r for r in seen.values() if (r["chg"] > 0) == up and r["chg"] != 0]
    rows.sort(key=lambda r: -r["chg"] if up else r["chg"])
    return rows[:10]


def _hl(j, key, names):
    rows = []
    for x in j.get("data", []):
        sym = x.get("symbol")
        if sym in names and x.get("series") == "EQ":
            rows.append({"s": sym, "n": names[sym], "p": x.get("ltp"), "chg": round(float(x.get("pChange")), 2)})
    rows.sort(key=lambda r: -abs(r["chg"]))
    return {"count": len(rows), "top": rows[:10]}


def fetch():
    names = _liquid_names()
    if not names:
        raise RuntimeError("no stock universe")
    s = _session()
    ai = _get(s, "allIndices")
    idx = {x["index"]: x for x in ai["data"]}
    stamp = ai.get("timestamp")
    gain = _get(s, "live-analysis-variations?index=gainers")
    lose = _get(s, "live-analysis-variations?index=loosers")
    hi = _get(s, "live-analysis-data-52weekhighstock")
    lo = _get(s, "live-analysis-data-52weeklowstock")
    n50, vix = idx["NIFTY 50"], idx["INDIA VIX"]
    return {
        "asof": stamp, "fetched": int(time.time()),
        "nifty": {"last": n50["last"], "chg": n50["percentChange"], "prev": n50["previousClose"]},
        "vix": {"last": vix["last"], "chg": vix["percentChange"], "prev": vix["previousClose"]},
        "gainers": _rows(gain, names, True), "losers": _rows(lose, names, False),
        "highs": _hl(hi, "high", names), "lows": _hl(lo, "low", names),
    }


def get(max_age=60):
    """Cached for max_age seconds so many visitors cost NSE one request set a minute."""
    with _lock:
        if _cache["data"] and time.time() - _cache["t"] < max_age:
            return _cache["data"]
    d = fetch()
    with _lock:
        _cache.update(t=time.time(), data=d)
    return d
