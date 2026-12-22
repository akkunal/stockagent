"""Backtest the momentum profile on cached Nifty 500 histories.

Entry: next open after a setup signal. Exit: initial ATR stop (intraday, gap-aware)
or the first close below the trailing EMA (exit at next open). 0.2% round-trip cost.
Controls: random entries with the same frequency and the same exits.
"""
import glob
import os
import pickle
import sys

import numpy as np
import pandas as pd

import momentum as M

COST = 0.002
COOLDOWN = 5


def load_all():
    bench = pickle.load(open("cache/_NSEI.pkl", "rb"))["Close"]
    out = {}
    for path in glob.glob("cache/*.pkl"):
        name = os.path.basename(path)[:-4]
        if name.startswith("_"):
            continue
        out[name] = pickle.load(open(path, "rb"))
    return out, bench


def simulate(df, f, setup, exit_col="ema_exit"):
    o, h, l, c = (df[k].values for k in ("Open", "High", "Low", "Close"))
    sig, stp, ex = setup.values, f["stop"].values, f[exit_col].values
    idx = df.index
    n = len(df)
    trades = []
    i = 0
    while i < n - 1:
        if not sig[i]:
            i += 1
            continue
        e = i + 1
        entry, stop = o[e], stp[i]
        if not np.isfinite(stop) or entry <= stop:
            i += 1
            continue
        x, why, px = None, "open", c[-1]
        for j in range(e, n):
            if l[j] <= stop:
                x, why, px = j, "stop", min(o[j], stop) if j > e else stop
                break
            if c[j] < ex[j] and j > e:
                if j + 1 < n:
                    x, why, px = j + 1, "trail", o[j + 1]
                else:
                    x, why, px = j, "trail", c[j]
                break
        if x is None:
            x = n - 1
        ret = px / entry - 1 - COST
        trades.append((idx[i], idx[e], idx[x], ret, ret / ((entry - stop) / entry), x - e, why))
        i = x + COOLDOWN
    return trades


def stats(t):
    if len(t) == 0:
        return {}
    r = np.array([x["ret"] for x in t])
    R = np.array([x["R"] for x in t])
    w, lo = r[r > 0], r[r <= 0]
    pf = w.sum() / -lo.sum() if lo.sum() < 0 else np.inf
    return {"trades": len(r), "win%": round((r > 0).mean() * 100, 1), "avg%": round(r.mean() * 100, 2),
            "median%": round(np.median(r) * 100, 2), "avgwin%": round(w.mean() * 100, 1) if len(w) else 0,
            "avgloss%": round(lo.mean() * 100, 1) if len(lo) else 0, "PF": round(pf, 2),
            "avgR": round(R.mean(), 2), "hold_med": int(np.median([x["bars"] for x in t])),
            "worst%": round(r.min() * 100, 1), "best%": round(r.max() * 100, 1)}


def run_variant(data, bench, p, drop=(), only_kind=None, exit_col="ema50", seed=None, rate=None):
    allt, nbars, nsig = [], 0, 0
    rng = np.random.default_rng(seed) if seed is not None else None
    for sym, df in data.items():
        if len(df) < p["min_bars"] + 60:
            continue
        f = M.compute(df, bench, p)
        setup = M.setup_series(f, drop, only_kind)
        if rng is not None:
            setup = pd.Series(rng.random(len(df)) < rate, index=df.index) & f["warm"]
        nbars += int(f["warm"].sum())
        nsig += int(setup.sum())
        for (sd, ed, xd, ret, R, bars, why) in simulate(df, f, setup, exit_col):
            allt.append({"sym": sym, "signal": sd, "ret": ret, "R": R, "bars": bars, "why": why})
    return allt, nsig / max(nbars, 1)


def main():
    data, bench = load_all()
    print(len(data), "stocks loaded; history", min(len(d) for d in data.values()), "-", max(len(d) for d in data.values()), "bars")
    print("Nifty buy and hold over cache:", round((bench.iloc[-1] / bench.iloc[0] - 1) * 100), "%")
    p = M.params()
    rows = []

    def add(name, t):
        s = stats(t)
        if s:
            rows.append({"variant": name, **s})

    res = {}
    for ex_name, ex_col in (("exit EMA20", "ema20"), ("exit EMA50", "ema50")):
        t, rate = run_variant(data, bench, p, exit_col=ex_col)
        res[ex_name] = t
        add(f"FULL, {ex_name}", t)
        for s in (1, 2):
            tr, _ = run_variant(data, bench, p, exit_col=ex_col, seed=s, rate=rate)
            add(f"  random entries (control {s}), {ex_name}", tr)
        print(f"{ex_name}: signal frequency {rate * 100:.2f}% of bars", flush=True)

    # ablations with the EMA20 exit
    for name, kw in [("no RS filter", {"drop": ("rs_ok",)}), ("no near-high filter", {"drop": ("near_high",)}),
                     ("no RSI filter", {"drop": ("rsi_ok",)}), ("no extension filter", {"drop": ("not_ext",)}),
                     ("no Impulse filter", {"drop": ("imp_ok",)}), ("breakout only", {"only_kind": "breakout"}),
                     ("coiled only", {"only_kind": "coiled"}),
                     ("trend + Impulse only (no RS/high/RSI)", {"drop": ("rs_ok", "near_high", "rsi_ok", "not_ext")})]:
        t, _ = run_variant(data, bench, p, **kw)
        add("ABLATION " + name, t)

    pd.set_option("display.width", 250, "display.max_columns", 30, "display.max_colwidth", 60)
    tab = pd.DataFrame(rows)
    print(tab.to_string(index=False))
    tab.to_csv("backtest_summary.csv", index=False)

    # by period for the main variant
    t = pd.DataFrame(res["exit EMA20"])
    t["year"] = t["signal"].dt.year
    t["period"] = np.where(t["signal"] < "2026-06-01", "before Jun 2026 (never used to design rules)", "Jun 2026 onward (overlaps design trades)")
    print("\nBy year (FULL, exit EMA20):")
    print(t.groupby("year").apply(lambda g: pd.Series(stats(g.to_dict("records")))).to_string())
    print("\nBy period:")
    print(t.groupby("period").apply(lambda g: pd.Series(stats(g.to_dict("records")))).to_string())
    print("\nExit reasons:", t["why"].value_counts().to_dict())
    t.to_csv("backtest_trades.csv", index=False)
    # concentration check: top 10 trades share of total profit
    top = t.sort_values("ret", ascending=False)
    print("Top 10 trades' share of total gross profit: %.0f%%" % (top.head(10)["ret"].sum() / t[t["ret"] > 0]["ret"].sum() * 100))
    print("Distinct stocks traded:", t["sym"].nunique())


if __name__ == "__main__":
    main()
