"""Command line entry point.

  python cli.py RELIANCE TCS
  python cli.py --excel tickers.xlsx --fundamentals screener_export.xlsx --out report.xlsx
  python cli.py INFY --backtest --detail
"""
import argparse
import sys

import pandas as pd
import yaml

import data as D
from analyzer import analyze

ICON = {"PASS": "[+]", "FAIL": "[-]", "MANUAL": "[?]", "INFO": "[i]"}


def print_report(a, detail):
    p = a["plan"]
    print("=" * 72)
    print(f"{a['ticker']}   {a['verdict']}   score {a['score']:.0f}/100   price {a['price']:.2f} ({a['asof']})")
    print("-" * 72)
    print("Module scores: " + ", ".join(f"{k} {'n/a' if v is None else f'{v:.0f}'}" for k, v in a["module_scores"].items()))
    if a.get("trigger"):
        print(f"Entry trigger: {a['trigger']}")
    if a["slingshot"]:
        print("Appears in CM SLINGSHOT 02 scan conditions today.")
    if a["exit_signal"]:
        print("Heiken Ashi candle is red: exit signal if you hold it.")
    for b in a["blockers"]:
        print(f"BLOCKER: {b}")
    if p.get("exit_rule"):
        print(f"Plan: entry {p['entry']:.2f}  stop {p['stop']:.2f} ({p['stop_pct']:.1f}%)  shares {p['shares']}  "
              f"risk Rs {p['max_rupee_risk']:,.0f}  EXIT: {p['exit_rule']} (now {p['trail_exit']:.2f}), no fixed target")
    else:
        print(f"Plan: entry {p['entry']:.2f}  stop {p['stop']:.2f} ({p['stop_pct']:.1f}%)  target {p['target'] or 0:.2f}  "
              f"R:R {p['reward_risk'] or 0:.2f}  shares {p['shares']}  risk Rs {p['max_rupee_risk']:,.0f}")
    for name, res in a["results"].items():
        fails = [c for c in res.checks if c.status == "FAIL"]
        manual = [c for c in res.checks if c.status == "MANUAL"]
        if detail:
            print(f"\n  {name.upper()}" + (f"  (data: {res.extra['source']})" if "source" in res.extra else ""))
            for c in res.checks:
                print(f"   {ICON[c.status]} {c.label}" + (f": {c.detail}" if c.detail else ""))
        else:
            if fails:
                print(f"  {name}: failed -> " + "; ".join(c.label for c in fails))
            if manual:
                print(f"  {name}: check manually -> " + "; ".join(c.label for c in manual))
    if "bt" in a:
        print("Backtest (Slingshot entry, ~3y): " + ", ".join(f"{k} {v}" for k, v in a["bt"].items()))
    print("Rule-based screen, not a prediction or financial advice.\n")


def to_excel(analyses, path):
    summary, details = [], []
    for a in analyses:
        p = a["plan"]
        row = {"Ticker": a["ticker"], "Verdict": a["verdict"], "Score": round(a["score"], 1), "Price": round(a["price"], 2),
               "Stop": round(p["stop"], 2), "Stop %": round(p["stop_pct"], 1), "Target": round(p["target"] or 0, 2),
               "R:R": round(p["reward_risk"] or 0, 2), "Shares": p["shares"], "Rupee risk": round(p["max_rupee_risk"]),
               "Entry trigger": a.get("trigger") or "", "Blockers": "; ".join(a["blockers"]), "Slingshot scan": a["slingshot"], "Exit signal": a["exit_signal"]}
        for k, v in a["module_scores"].items():
            row[k] = None if v is None else round(v)
        if "bt" in a:
            row.update({f"BT {k}": v for k, v in a["bt"].items()})
        summary.append(row)
        for m, res in a["results"].items():
            for c in res.checks:
                details.append({"Ticker": a["ticker"], "Module": m, "Check": c.label, "Status": c.status, "Detail": c.detail})
    with pd.ExcelWriter(path) as xw:
        pd.DataFrame(summary).to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame(details).to_excel(xw, sheet_name="Details", index=False)


def main():
    ap = argparse.ArgumentParser(description="Rule-based NSE stock analysis from Stock_Evaluation_Guide.md")
    ap.add_argument("tickers", nargs="*", help="stock names, e.g. RELIANCE TCS (NSE suffix added automatically)")
    ap.add_argument("--excel", help="Excel/CSV file with a Ticker column")
    ap.add_argument("--fundamentals", help="Screener.in/Trendlyne export (see README)")
    ap.add_argument("--out", help="write an Excel report here")
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--detail", action="store_true", help="print every check")
    ap.add_argument("--backtest", action="store_true", help="add a backtesting.py sanity check")
    args = ap.parse_args()

    cfg = yaml.safe_load(open(args.config, encoding="utf-8"))
    tickers = list(args.tickers) + (D.read_tickers(args.excel) if args.excel else [])
    if not tickers:
        ap.error("give tickers or --excel")
    fund = D.read_fundamentals(args.fundamentals)
    try:
        bench = D.load_prices(cfg["market"]["benchmark"], cfg["market"]["history_period"])["Close"]
    except Exception:
        bench = None

    out = []
    for t in tickers:
        try:
            a = analyze(t, cfg, fund, bench)
            if args.backtest:
                try:
                    import backtest_check
                    a["bt"] = backtest_check.run(a["df"], cfg)
                except Exception as e:
                    a["bt"] = {"error": str(e)}
            print_report(a, args.detail)
            out.append(a)
        except Exception as e:
            print(f"{t}: could not analyse ({e})\n", file=sys.stderr)
    if args.out and out:
        to_excel(out, args.out)
        print(f"Report written to {args.out}")
    if len(out) > 1:
        print("RANKING: " + " > ".join(f"{a['ticker']} {a['verdict']} {a['score']:.0f}" for a in sorted(out, key=lambda x: -x["score"])))


if __name__ == "__main__":
    main()
