"""Run every rule module on one stock and build the verdict."""
import data as D
import risk
import verdict
from indicators import atr
from rules import darvas, heiken, technicals, elder, fundamentals


def analyze(ticker, cfg, fund_rows=None, bench=None):
    t = D.normalise_ticker(ticker, cfg["market"]["suffix"])
    df = D.load_prices(t, cfg["market"]["history_period"])
    if len(df) < 260:
        raise ValueError(f"{t}: only {len(df)} bars of history, need about 260")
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
    if row:
        fdata, source = fundamentals.normalise(row), "your file"
    else:
        fdata, source = D.yf_fundamentals(t), "yfinance (best effort)"
    res["fundamentals"] = fundamentals.evaluate(fdata, cfg)
    res["fundamentals"].extra["source"] = source

    v, total, scores, blockers = verdict.decide(res, cfg)
    trigger = verdict.entry_trigger(res)
    rr = plan["reward_risk"]
    if (cfg["verdict"].get("buy_setup_enabled") and v == "STRONG" and trigger
            and rr is not None and rr >= cfg["elder"]["min_reward_risk"] and plan["stop_ok"]):
        v = "BUY SETUP"
    return {
        "ticker": t, "verdict": v, "score": total, "module_scores": scores,
        "blockers": blockers, "plan": plan, "results": res, "price": entry,
        "asof": df.index[-1].date(), "df": df,
        "trigger": trigger, "exit_signal": res["heiken"].extra.get("exit_signal"),
        "slingshot": res["heiken"].extra.get("slingshot_scan"),
    }
