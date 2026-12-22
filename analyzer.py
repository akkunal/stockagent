"""Run every rule module on one stock and build the verdict."""
import data as D
import risk
import verdict
from indicators import atr
import momentum
import breadth
from base import INFO
from rules import darvas, heiken, technicals, elder, fundamentals


def analyze(ticker, cfg, fund_rows=None, bench=None, df=None, use_fundamentals=True, min_bars=260):
    t = D.normalise_ticker(ticker, cfg["market"]["suffix"])
    if df is None:
        df = D.load_prices(t, cfg["market"]["history_period"])
    if len(df) < min_bars:
        raise ValueError(f"{t}: only {len(df)} bars of history, need about {min_bars}")
    liq = cfg["liquidity"]

    res = {}
    res["technicals"] = technicals.evaluate(df, cfg, bench)
    res["darvas"] = darvas.evaluate(df, cfg, liq)
    res["heiken"] = heiken.evaluate(df, cfg, liq)

    entry = float(df["Close"].iloc[-1])
    ex = res["darvas"].extra
    from indicators import channel
    _, upper = channel(df, cfg["elder"]["channel_ema"], cfg["elder"]["channel_lookback"], cfg["elder"]["channel_coverage"])
    target = float(upper.iloc[-1])
    plan = risk.plan(entry, ex["structural_stop"], float(atr(df).iloc[-1]), target if target > entry else None, cfg)

    res["elder"] = elder.evaluate(df, cfg, plan["stop_pct"], plan["reward_risk"])

    base = t.split(".")[0]
    row = (fund_rows or {}).get(base)
    if not use_fundamentals:
        fdata, source = {}, "not used (historical replay)"
    elif row:
        fdata, source = fundamentals.normalise(row), "your file"
    else:
        fdata, source = D.yf_fundamentals(t), "yfinance (best effort)"
    res["fundamentals"] = fundamentals.evaluate(fdata, cfg)
    res["fundamentals"].extra["source"] = source

    v, total, scores, blockers = verdict.decide(res, cfg)
    trigger = verdict.entry_trigger(res)

    # Momentum leader profile (tested on Nifty 500 history, see backtest_momentum.py)
    mom = momentum.evaluate(df, bench, cfg)
    res["momentum"] = mom
    mx = mom.extra
    liquid = (df["Volume"] * df["Close"]).tail(20).mean() >= liq["min_avg_turnover"]
    hard = [b for b in blockers if not b.startswith(("Structural stop", "Price is above the upper channel"))]
    plan["trail_exit"] = None
    plan["exit_rule"] = None
    # Market gate: backtest showed momentum setups work far better when breadth is high
    bmin = cfg.get("momentum", {}).get("breadth_min", 60)
    mkt = breadth.load() if use_fundamentals else None   # historical replays (use_fundamentals=False) skip today's breadth
    market_on = True if mkt is None else mkt["breadth_pct"] >= bmin
    if mkt is None:
        mom.add("Market breadth (share of Nifty 500 above 50 EMA)", INFO, "not available right now, so the market gate is skipped")
    else:
        mom.add(f"Market breadth at least {bmin}% (Nifty 500 stocks above their 50 EMA)", market_on,
                f"{mkt['breadth_pct']:.0f}% on {mkt['asof']}")
    if cfg["verdict"].get("buy_setup_enabled") and mx["setup"] and liquid and not hard and v != "AVOID" and market_on:
        v = "BUY SETUP"
        trigger = "Momentum " + mx["setup_kind"]
        stop = mx["stop"]
        rps = entry - stop
        plan.update(stop=stop, stop_pct=mx["stop_pct"], risk_per_share=rps, target=None, reward_risk=None,
                    stop_ok=True, trail_exit=mx["trail_exit"],
                    exit_rule=f"close below the {cfg.get('momentum', {}).get('exit_ema', momentum.DEFAULTS['exit_ema'])} EMA")
        plan["shares"] = int(plan["max_rupee_risk"] // rps) if rps > 0 else 0
        plan["position_value"] = plan["shares"] * entry
        plan["breakeven_trigger"] = None
    return {
        "ticker": t, "verdict": v, "score": total, "module_scores": scores,
        "blockers": blockers, "plan": plan, "results": res, "price": entry,
        "asof": df.index[-1].date(), "df": df,
        "momentum_setup": mx["setup"], "market": mkt, "market_on": market_on,
        "market_hold": bool(mx["setup"] and liquid and not hard and v != "AVOID" and not market_on),
        "breadth_min": bmin, "trigger": trigger, "exit_signal": res["heiken"].extra.get("exit_signal"),
        "slingshot": res["heiken"].extra.get("slingshot_scan"),
    }
