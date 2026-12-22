"""Turn what a person types (symbol, name with spaces, wrong spelling) into a Yahoo ticker that has data.

Order: known aliases -> exact symbol on NSE then BSE -> Yahoo name search (NSE/BSE equities only).
"""
import re

import data as D

# Common names/spellings that differ from the Yahoo symbol. Key: letters/digits only, upper case.
ALIASES = {
    "NSDL": "NSDL.BO", "NDSL": "NSDL.BO",
    "EPACKPREFAB": "EPACKPEB.NS", "EPACKPEB": "EPACKPEB.NS",
    "ORKLA": "ORKLAINDIA.NS",
    "SUDEEPPHARMA": "SUDEEPPHRM.NS",
    "EXIDE": "EXIDEIND.NS",
    "ATHER": "ATHERENERG.NS",
    "SWARAJ": "SWARAJENG.NS",
    "IDFCBANK": "IDFCFIRSTB.NS",
    "NAVINFLUORINE": "NAVINFLUOR.NS",
    "ORIENTHOTELS": "ORIENTHOT.NS",
    "ASTRAMICROWAVE": "ASTRAMICRO.NS", "ASTRAMICROWAVEPRODUCTS": "ASTRAMICRO.NS",
    "PARAGMILKFOODS": "PARAGMILK.NS", "PARAGMILKFOOD": "PARAGMILK.NS",
    "AEGISLOGISTICS": "AEGISLOG.NS",
    "TATAMOTORS": "TMPV.NS",
}

ALLOWED = re.compile(r"^[A-Za-z0-9&\-. ]{1,40}$")


def _try(sym):
    try:
        return D.load_prices(sym, "3y")
    except Exception:
        return None


def _search(query):
    try:
        import yfinance as yf
        quotes = yf.Search(query, max_results=10).quotes or []
    except Exception:
        return []
    out = []
    for q in quotes:
        s = str(q.get("symbol", ""))
        if q.get("quoteType") == "EQUITY" and s.endswith((".NS", ".BO")):
            out.append(s)
    return sorted(out, key=lambda s: not s.endswith(".NS"))[:2]


def resolve(raw, period="3y"):
    """Return (ticker, dataframe). Raises ValueError with a helpful message if nothing is found."""
    raw = (raw or "").strip()
    if not ALLOWED.match(raw):
        raise ValueError("Enter an NSE symbol such as TCS or RELIANCE, or a company name (letters, digits, spaces, & and - only).")
    key = re.sub(r"[^A-Z0-9&\-.]", "", raw.upper())
    base = key.split(".")[0]
    if key.endswith((".NS", ".BO")):
        cands = [key]
    elif re.sub(r"[^A-Z0-9]", "", base) in ALIASES:
        cands = [ALIASES[re.sub(r"[^A-Z0-9]", "", base)]]
    else:
        cands = [key + ".NS", key + ".BO"]
    tried = []
    for c in cands:
        df = _try(c)
        tried.append(c)
        if df is not None and len(df) > 20:
            return c, df
    for c in _search(raw):
        if c in tried:
            continue
        df = _try(c)
        if df is not None and len(df) > 20:
            return c, df
    raise ValueError(f"No price data found for '{raw}'. Try the exact exchange symbol (for example EPACKPEB, or add .BO for BSE such as NSDL.BO).")
