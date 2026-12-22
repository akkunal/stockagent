"""Headlines (title, source, link, date only) from Google News RSS. No article text is copied."""
import csv, os, re, urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CA = os.path.join(HERE, "ca_bundle.pem")
JUNK = re.compile(r"share price (prediction|target|forecast|today)|stock price today|target share price|price today|live (nse|bse)|quote and history|"
                  r"levels for tomorrow|key levels|stock analysis|simply wall st|market cap|share price|52[- ]week|trader analysis|\bNSE:|\bBSE:", re.I)
_names = None


def company(sym):
    """Short company name for a news search (falls back to the symbol)."""
    global _names
    if _names is None:
        _names = {}
        try:
            with open(os.path.join(HERE, "universe", "nse_eq.csv"), encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    _names[r["Symbol"].upper()] = r["Company Name"]
        except Exception:
            pass
    n = _names.get(sym.upper(), sym)
    return re.sub(r"\s*\b(limited|ltd\.?)\s*$", "", n, flags=re.I).strip()


def fetch(query, n=8, days=7, tries=3):
    import requests
    q = urllib.parse.quote(f"{query} when:{days}d")
    import time
    for i in range(tries):
        r = requests.get(f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en", timeout=12,
                         verify=CA if os.path.exists(CA) else True, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code != 429:
            break
        time.sleep(8 * (i + 1))
    r.raise_for_status()
    out, seen = [], set()
    for it in ET.fromstring(r.content).iter("item"):
        t = (it.findtext("title") or "").strip()
        src = (it.findtext("source") or "").strip()
        if src and t.endswith(" - " + src):
            t = t[: -len(src) - 3]
        key = re.sub(r"\W+", "", t.lower())[:60]
        if not t or key in seen or JUNK.search(t):
            continue
        seen.add(key)
        try:
            d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(timezone.utc)
        except Exception:
            continue
        out.append({"t": t, "src": src, "u": it.findtext("link"), "d": d.strftime("%Y-%m-%dT%H:%MZ")})
    out.sort(key=lambda x: x["d"], reverse=True)
    return out[:n]


def stock(sym, n=6):
    return fetch(f'"{company(sym)}" India (shares OR stock OR results OR order OR profit OR Nifty OR Sensex)', n, 14)


def market_box(movers):
    """Market headlines plus headlines for today's movers: [{'tag': 'MARKET'|symbol, ...}]."""
    rows = [dict(h, tag="MARKET") for h in fetch("Indian stock market Nifty Sensex", 5, 2)]
    import time
    for s in movers[:6]:
        time.sleep(2)
        try:
            for h in stock(s, 1):
                rows.append(dict(h, tag=s))
        except Exception:
            pass
    rows.sort(key=lambda x: x["d"], reverse=True)
    return rows[:12]
