"""Open and upcoming IPOs with live subscription, from NSE's public IPO endpoints. Writes ipo.json."""
import json, os, re, sys, time, datetime as dt
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
CA = os.path.join(HERE, "ca_bundle.pem") if os.path.exists(os.path.join(HERE, "ca_bundle.pem")) else True
H = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Referer": "https://www.nseindia.com/"}


def _num(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def _price(txt):
    n = [float(v) for v in re.findall(r"\d+(?:\.\d+)?", txt or "")]
    return (n[0], n[-1]) if n else (None, None)


def _row(x, bid=None):
    lo, hi = _price(x.get("issuePrice"))
    size = _num(x.get("issueSize"))
    return {"s": x.get("symbol"), "n": x.get("companyName"), "seg": "SME" if (x.get("series") or "").upper() == "SME" else "Mainboard",
            "type": x.get("issueType"), "lo": lo, "hi": hi, "cr": round(size * hi / 1e7, 1) if size and hi else None,
            "start": x.get("issueStartDate"), "end": x.get("issueEndDate"), "overall": None, "qib": None, "nii": None, "retail": None}


def build():
    s = requests.Session()
    s.get("https://www.nseindia.com", headers=H, timeout=20, verify=CA)
    get = lambda u: s.get("https://www.nseindia.com/api/" + u, headers=H, timeout=25, verify=CA).json()
    cur = get("ipo-current-issue")
    seen, openr = set(), []
    for x in cur:
        if x["symbol"] in seen:
            continue
        seen.add(x["symbol"])
        r = _row(x)
        r["overall"] = _num(x.get("noOfTime") or x.get("noOfTotalMeantcons"))
        time.sleep(0.7)
        try:
            ser = "SME" if r["seg"] == "SME" else "EQ"
            for b in get(f"ipo-bid-details?symbol={r['s']}&series={ser}").get("data", []):
                c = (b.get("category") or "")
                if c.startswith("Qualified Institutional"):
                    r["qib"] = _num(b.get("noOfTime"))
                elif c.startswith("Non Institutional Investors") and "more than" not in c and "up to" not in c.lower() and r["nii"] is None and b.get("srNo") == "2":
                    r["nii"] = _num(b.get("noOfTime"))
                elif c.startswith("Retail"):
                    r["retail"] = _num(b.get("noOfTime"))
        except Exception:
            pass
        openr.append(r)
    up = []
    try:
        up = [_row(x) for x in get("all-upcoming-issues?category=ipo")]
    except Exception:
        pass
    return {"asof": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "open": openr[:10], "upcoming": up[: max(0, 10 - len(openr))]}


if __name__ == "__main__":
    out = build()
    json.dump(out, open(os.path.join(HERE, "ipo.json"), "w", encoding="utf-8"), indent=1)
    print(len(out["open"]), "open,", len(out["upcoming"]), "upcoming")
