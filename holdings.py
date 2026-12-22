"""Quarterly institutional-holding changes from NSE's own shareholding-pattern filings.

Writes holdings.json with two ready-made home-page lists:
  mf  : DII holding rising (screen: DII change > 0.5 pt, DII > 5%, market cap > Rs 500 cr, ROCE > 15%)
  fii : FII holding rising (change > 1 pt, FII >= 1%, market cap > Rs 500 cr)
Source: nseindia.com shareholding-pattern XBRL filings (free, official). Run weekly; the data is quarterly.
"""
import json, os, re, sys, time, datetime as dt
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CA = os.environ.get("NSE_CA") or (os.path.join(HERE, "ca_bundle.pem") if os.path.exists(os.path.join(HERE, "ca_bundle.pem")) else True)
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "*/*", "Referer": "https://www.nseindia.com/"}
TAGS = {"mf": "MutualFundsOrUTI", "dii": "InstitutionsDomestic", "fii": "InstitutionsForeign"}


def _session():
    s = requests.Session()
    for _ in range(3):
        try:
            s.get("https://www.nseindia.com", headers=H, timeout=20, verify=CA)
            break
        except Exception:
            time.sleep(2)
    return s


def _get(s, url, tries=4):
    for i in range(tries):
        try:
            r = s.get(url, headers=H, timeout=60, verify=CA)
            if r.status_code == 200:
                return r
        except Exception:
            pass
        time.sleep(1.5 * (i + 1))
    return None


def _pcts(xml):
    out = {}
    for k, ctx in TAGS.items():
        m = re.search(r'<in-bse-shp:ShareholdingAsAPercentageOfTotalNumberOfShares[^>]*contextRef="%s_ContextI"[^>]*>([^<]*)<' % ctx, xml)
        out[k] = round(float(m.group(1)) * 100, 2) if m else None
    return out


def one(sym, s):
    r = _get(s, "https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol=" + sym)
    if r is None:
        return None
    try:
        f = [x for x in r.json() if x.get("xbrl")]
    except Exception:
        return None
    f.sort(key=lambda x: dt.datetime.strptime(x["date"], "%d-%b-%Y"), reverse=True)
    if len(f) < 2:
        return None
    a, b = _get(s, f[0]["xbrl"]), _get(s, f[1]["xbrl"])
    if a is None or b is None:
        return None
    now, old = _pcts(a.text), _pcts(b.text)
    return {"s": sym, "q": f[0]["date"], "q0": f[1]["date"], "now": now, "old": old}


def _fund(sym):
    """market cap (Rs cr) and ROCE % (EBIT / (total assets - current liabilities)), latest annual."""
    import yfinance as yf
    t = yf.Ticker(sym + ".NS")
    try:
        mc = t.fast_info["market_cap"] / 1e7
    except Exception:
        mc = None
    roce = None
    try:
        inc, bs = t.financials, t.balance_sheet
        ebit = inc.loc["EBIT"].dropna().iloc[0]
        cap = bs.loc["Total Assets"].dropna().iloc[0] - bs.loc["Current Liabilities"].dropna().iloc[0]
        roce = ebit / cap * 100
    except Exception:
        pass
    try:
        p = float(t.fast_info["last_price"])
    except Exception:
        p = None
    return mc, roce, p


def _pick(rows, kind, need_fund):
    """rows: filings; returns top 10 matching dicts."""
    key = "dii" if kind == "mf" else "fii"
    cand = []
    for r in rows:
        n, o = r["now"][key], r["old"][key]
        if n is None or o is None:
            continue
        ch = n - o
        if kind == "mf":
            mf_n, mf_o = r["now"]["mf"], r["old"]["mf"]
            if not (ch > 0.5 and n > 5 and mf_n is not None and mf_o is not None and mf_n >= mf_o):
                continue
        else:
            if not (ch > 1 and n >= 1):
                continue
        cand.append((ch, r, n))
    cand.sort(key=lambda x: -x[0])
    out = []
    for ch, r, n in cand[:45]:
        mc, roce, p = _fund(r["s"])
        if mc is None or mc < 500:
            continue
        if need_fund and (roce is None or roce < 15):
            continue
        out.append({"s": r["s"], "n": NAMES.get(r["s"], r["s"]), "p": round(p, 2) if p else None,
                    "hold": n, "chg": round(ch, 2), "mc": round(mc), "roce": None if roce is None else round(roce, 1),
                    "q": r["q"]})
        if len(out) == 10:
            break
    return out


NAMES = {}

if __name__ == "__main__":
    uni = pd.read_csv(os.path.join(HERE, "universe", "nifty500.csv"))
    NAMES.update(dict(zip(uni["Symbol"], uni["Company Name"])))
    syms = list(uni["Symbol"])
    sessions = [_session() for _ in range(4)]
    rows, t0 = [], time.time()

    def job(i):
        return one(syms[i], sessions[i % 4])

    with ThreadPoolExecutor(4) as ex:
        for n, res in enumerate(ex.map(job, range(len(syms)))):
            if res:
                rows.append(res)
            if n % 50 == 0:
                print(n, len(rows), round(time.time() - t0), "s", flush=True)
    # keep only companies reporting the most common latest quarter
    from collections import Counter
    q = Counter(r["q"] for r in rows).most_common(1)[0][0]
    rows = [r for r in rows if r["q"] == q]
    print("filings", len(rows), "quarter", q)
    out = {"asof": q, "generated": dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
           "n": len(rows), "mf": _pick(rows, "mf", True), "fii": _pick(rows, "fii", False)}
    with open(os.path.join(HERE, "holdings.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("mf", [x["s"] for x in out["mf"]]); print("fii", [x["s"] for x in out["fii"]])
    mj = os.path.join(HERE, "market.json")     # refresh the home-page boxes straight away
    if os.path.exists(mj):
        m = json.load(open(mj, encoding="utf-8"))
        m.update({"mf": out["mf"], "fii": out["fii"], "hold_asof": out["asof"]})
        open(mj, "w", encoding="utf-8").write(json.dumps(m, separators=(",", ":")) + "\n")
