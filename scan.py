"""Scan every NSE equity (EQ series, liquid, 260+ days of history) with the full agent and write scan.json.

  python scan.py            (run after the 3:30 pm IST close; a GitHub Action does this every weekday)

breadth.json should be refreshed first (python breadth.py) so the market gate uses today's number.
"""
import json
import math
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE / "scan.json"
os.environ.setdefault("BREADTH_LOCAL_ONLY", "1")   # use the breadth.json next to this file


def _n(x, nd=2):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else round(x, nd)


def _retry(fn, tries=4, wait=90):
    """Yahoo rate-limits bursts; wait and try again instead of failing the whole scan."""
    for i in range(tries):
        try:
            return fn()
        except Exception as e:
            if i == tries - 1:
                raise
            print(f"retrying in {wait * (i + 1)}s after: {repr(e)[:80]}", flush=True)
            time.sleep(wait * (i + 1))


def main(workers=6):
    import pandas as pd
    import yfinance as yf
    import data as D
    import webapi
    import breadth
    from analyzer import analyze

    cfg = webapi.load_config()
    bench = _retry(lambda: D.load_prices(cfg["market"]["benchmark"], cfg["market"]["history_period"]))["Close"]
    uni = pd.read_csv(HERE / "universe" / "nse_eq.csv").dropna(subset=["Symbol"]).fillna("")
    meta = {r.Symbol.strip(): (r["Company Name"], r["Industry"]) for _, r in uni.iterrows()}
    syms = list(meta)
    print(len(syms), "NSE equities in the list", flush=True)

    prices = {}
    for i in range(0, len(syms), 100):
        chunk = [s + ".NS" for s in syms[i:i + 100]]
        raw = yf.download(chunk, period=cfg["market"]["history_period"], interval="1d", auto_adjust=True,
                          progress=False, threads=True, group_by="ticker")
        for t in chunk:
            try:
                df = raw[t][D.COLS].dropna()
                if len(df) > 20:
                    prices[t[:-3]] = df
            except Exception:
                pass
    print(len(prices), "price histories downloaded", flush=True)

    # Some stocks carry an extra, unfinished last bar. Trim everything to the most common last date
    # so every stock is judged on the same finished session and runs are repeatable.
    from collections import Counter
    day = Counter(d.index[-1] for d in prices.values()).most_common(1)[0][0]
    prices = {s: d[d.index <= day] for s, d in prices.items() if len(d[d.index <= day]) > 20}
    print("session used:", day.date(), flush=True)

    # Only stocks that pass the liquidity floor are analysed and listed; the rest are counted.
    liq = cfg["liquidity"]
    all_prices = prices
    keep, illiquid, short = {}, 0, 0
    for s, df in prices.items():
        if len(df) < 260:
            short += 1
        elif (df["Volume"].tail(20).mean() < liq["min_avg_volume"]
              or (df["Volume"] * df["Close"]).tail(20).mean() < liq["min_avg_turnover"]):
            illiquid += 1
        else:
            keep[s] = df
    prices = keep
    print(f"{len(prices)} liquid with enough history; {illiquid} illiquid, {short} too short", flush=True)

    def one(s):
        return analyze(s + ".NS", cfg, None, bench, df=prices[s])

    rows, skipped, t0 = [], {}, time.time()
    with ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(one, s): s for s in prices}
        for k, f in enumerate(as_completed(futs), 1):
            s = futs[f]
            try:
                a = f.result()
            except Exception as e:
                skipped[s] = str(e)[:80]
                continue
            p = a["plan"]
            rows.append({
                "s": s, "n": meta[s][0], "i": meta[s][1], "v": a["verdict"], "sc": _n(a["score"], 0), "p": _n(a["price"]),
                "t": a.get("trigger"), "hold": bool(a.get("market_hold")), "mom": bool(a.get("momentum_setup")),
                "b": (a["blockers"] or [None])[0], "nb": len(a["blockers"]),
                "stop": _n(p.get("stop_pct"), 1), "rr": _n(p.get("reward_risk"), 1),
            })
            if k % 50 == 0:
                print(f"{k}/{len(prices)} analysed, {time.time() - t0:.0f}s", flush=True)
    if len(rows) < 600:
        raise RuntimeError(f"only {len(rows)} stocks analysed; refusing to publish a thin scan")
    rows.sort(key=lambda r: (-(r["sc"] or 0)))
    mkt = breadth.load()
    counts = {}
    for r in rows:
        counts[r["v"]] = counts.get(r["v"], 0) + 1
    out = {"asof": str(max(d.index[-1] for d in prices.values()).date()),
           "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "breadth": ({"pct": mkt["breadth_pct"], "asof": mkt["asof"], "min": cfg.get("momentum", {}).get("breadth_min", 60)} if mkt else None),
           "universe": len(syms), "illiquid": illiquid, "short_history": short,
           "counts": counts, "skipped": len(skipped), "rows": rows}
    OUT.write_text(json.dumps(out, separators=(",", ":")) + "\n", encoding="utf-8")
    try:
        import market
        m = market.build(all_prices, prices, meta)
        (HERE / "market.json").write_text(json.dumps(m, separators=(",", ":")) + "\n", encoding="utf-8")
        print("wrote market.json", flush=True)
    except Exception as e:   # the scan itself is still good; keep the previous market.json
        print("market.json not updated:", repr(e)[:200], flush=True)
    print("wrote", OUT.name, counts, "skipped", len(skipped), flush=True)


if __name__ == "__main__":
    main()
