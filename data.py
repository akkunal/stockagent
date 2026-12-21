"""Data loading: free prices via yfinance, optional fundamentals file."""
import os
from pathlib import Path

# Corporate networks re-sign HTTPS traffic. If ca_bundle.pem (exported from the
# Windows certificate store) sits next to this file, use it automatically.
_bundle = Path(__file__).with_name("ca_bundle.pem")
if _bundle.exists():
    os.environ.setdefault("CURL_CA_BUNDLE", str(_bundle))
    os.environ.setdefault("SSL_CERT_FILE", str(_bundle))

import pandas as pd
import yfinance as yf

# Serverless hosts (Vercel) only allow writing to /tmp
if os.name != "nt":
    try:
        os.makedirs("/tmp/yf", exist_ok=True)
        yf.set_tz_cache_location("/tmp/yf")
    except Exception:
        pass

COLS = ["Open", "High", "Low", "Close", "Volume"]


def normalise_ticker(t, suffix=".NS"):
    t = str(t).strip().upper()
    if t.startswith("^") or "." in t:
        return t
    return t + suffix


def load_prices(ticker, period="3y"):
    df = yf.Ticker(ticker).history(period=period, auto_adjust=True)
    if df is None or df.empty:
        raise ValueError(f"No price data for {ticker}")
    df = df[COLS].dropna()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def read_tickers(path):
    """Tickers from an Excel/CSV file: a 'Ticker'/'Symbol'/'Stock' column, else the first column."""
    df = pd.read_excel(path) if str(path).lower().endswith((".xlsx", ".xls")) else pd.read_csv(path)
    for name in df.columns:
        if str(name).strip().lower() in ("ticker", "symbol", "stock", "name"):
            return [str(x).strip() for x in df[name].dropna()]
    return [str(x).strip() for x in df.iloc[:, 0].dropna()]


def read_fundamentals(path):
    """Fundamentals/shareholding export keyed by ticker (suffix ignored).
    Column names are case-insensitive, see README for the list."""
    if not path:
        return {}
    df = pd.read_excel(path) if str(path).lower().endswith((".xlsx", ".xls")) else pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    key = next((c for c in ("ticker", "symbol", "stock", "name") if c in df.columns), df.columns[0])
    out = {}
    for _, row in df.iterrows():
        t = str(row[key]).strip().upper().split(".")[0]
        out[t] = {k: v for k, v in row.items() if k != key and pd.notna(v)}
    return out


def yf_fundamentals(ticker):
    """Best-effort fundamentals from yfinance. Unofficial and often incomplete."""
    try:
        i = yf.Ticker(ticker).info or {}
    except Exception:
        return {}

    def g(k, mul=1.0):
        v = i.get(k)
        return float(v) * mul if isinstance(v, (int, float)) else None

    d = {
        "roe": g("returnOnEquity", 100),
        "de": g("debtToEquity", 0.01),
        "pe": g("trailingPE"),
        "peg": g("trailingPegRatio") or g("pegRatio"),
        "revenue_growth": g("revenueGrowth", 100),
        "profit_growth": g("earningsGrowth", 100),
        "operating_margin": g("operatingMargins", 100),
    }
    cfo, ni = g("operatingCashflow"), g("netIncomeToCommon")
    if cfo is not None and ni:
        d["cfo_to_profit"] = cfo / ni
    return {k: v for k, v in d.items() if v is not None}
