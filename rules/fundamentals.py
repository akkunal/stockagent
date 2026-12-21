"""Fundamentals, valuation and ownership (guide sections 2, 3 and 6.3).
Data comes from your Screener.in/Trendlyne export if provided, otherwise
best-effort from yfinance. Anything missing is marked MANUAL, never guessed."""
from base import RuleResult, MANUAL, INFO

# Accepted column names (lower-case) in the fundamentals file -> internal key
ALIASES = {
    "roe": "roe", "roce": "roce", "debttoequity": "de", "debt_to_equity": "de", "de": "de",
    "interestcover": "interest_cover", "interest_cover": "interest_cover",
    "revenuegrowth": "revenue_growth", "revenue_growth": "revenue_growth",
    "profitgrowth": "profit_growth", "profit_growth": "profit_growth",
    "operatingmargin": "operating_margin", "operating_margin": "operating_margin",
    "pe": "pe", "peg": "peg", "cfo_to_profit": "cfo_to_profit", "cfotoprofit": "cfo_to_profit",
    "promoterholding": "promoter", "promoter_holding": "promoter",
    "promoterpledge": "pledge", "promoter_pledge": "pledge",
    "mf_q0": "mf0", "mf_q1": "mf1", "mf_q2": "mf2",
    "mf_schemes_q0": "sch0", "mf_schemes_q1": "sch1",
    "fii_q0": "fii0", "fii_q1": "fii1", "dii_q0": "dii0", "dii_q1": "dii1",
}


def normalise(row):
    out = {}
    for k, v in row.items():
        key = ALIASES.get(str(k).strip().lower().replace(" ", ""))
        if key is not None:
            try:
                out[key] = float(v)
            except (TypeError, ValueError):
                pass
    return out


def evaluate(data, cfg):
    f = cfg["fundamentals"]
    r = RuleResult("fundamentals")

    def check(label, key, test, fmt, hint=""):
        v = data.get(key)
        if v is None:
            r.add(label, MANUAL, hint or "not available, check Screener.in")
        else:
            r.add(label, test(v), fmt.format(v))

    check("ROE above threshold", "roe", lambda v: v >= f["roe_min"], "ROE {:.1f}%")
    check("Debt-to-equity low", "de", lambda v: v <= f["de_max"], "D/E {:.2f}")
    check("Interest cover above 3x", "interest_cover", lambda v: v >= f["interest_cover_min"], "{:.1f}x")
    check("Revenue growing", "revenue_growth", lambda v: v > 0, "growth {:.1f}%")
    check("Profit growing", "profit_growth", lambda v: v > 0, "growth {:.1f}%")
    check("Operating cash flow supports profit", "cfo_to_profit", lambda v: v >= 0.8, "CFO/profit {:.2f}")
    check("PEG reasonable", "peg", lambda v: 0 < v <= f["peg_max"], "PEG {:.2f}")
    check("Promoter pledge low", "pledge", lambda v: v <= f["pledge_max_pct"], "pledged {:.1f}%")
    if data.get("pe") is not None:
        r.add("P/E vs own history and peers", INFO, f"P/E {data['pe']:.1f}, compare with sector and history manually")

    # Mutual fund accumulation (6.3)
    mf = [data.get(k) for k in ("mf0", "mf1", "mf2")]
    if None in mf[:2]:
        r.add("Mutual funds increasing their stake", MANUAL, "add MF_Q0/MF_Q1/MF_Q2 (holding %) to the fundamentals file")
    else:
        need = f["mf_rising_quarters"]
        rising = mf[0] > mf[1] and (need < 2 or (mf[2] is not None and mf[1] > mf[2]))
        trail = " <- ".join(f"{x:.2f}%" for x in mf if x is not None)
        r.add(f"MF holding rising over {need} quarter(s)", rising, trail + " (latest first)")
    if data.get("sch0") is not None and data.get("sch1") is not None:
        r.add("Number of MF schemes holding is rising", data["sch0"] > data["sch1"], f"{data['sch1']:.0f} -> {data['sch0']:.0f}")
    if data.get("fii0") is not None and data.get("fii1") is not None:
        r.add("FII/FPI holding stable or improving", data["fii0"] >= data["fii1"] - 0.25, f"{data['fii1']:.2f}% -> {data['fii0']:.2f}%")
    if data.get("dii0") is not None and data.get("dii1") is not None:
        r.add("DII holding stable or improving", data["dii0"] >= data["dii1"] - 0.25, f"{data['dii1']:.2f}% -> {data['dii0']:.2f}%")
    r.add("Management, governance, moat, sector outlook", MANUAL, "qualitative, review annual reports and filings")
    return r
