"""Position sizing and risk (guide 6.10, 7.3, 8.8, 8.9)."""
import math


def plan(entry, structural_stop, atr_value, target, cfg):
    """Entry/stop/size using the Iron Triangle. Prefers the Darvas structural
    stop; if it is wider than the limit the plan is flagged, not widened."""
    acct, dv = cfg["account"], cfg["darvas"]
    stop = structural_stop if structural_stop and structural_stop < entry else entry - 2 * atr_value
    stop = min(stop, entry - atr_value)  # keep the stop at least 1 ATR away (outside noise)
    risk_ps = entry - stop
    stop_pct = risk_ps / entry * 100
    max_rupee = acct["equity"] * acct["risk_pct"] / 100
    cap = acct["equity"] * acct["monthly_risk_cap_pct"] / 100 - acct["open_risk"]
    allowed = max(0.0, min(max_rupee, cap))
    shares = math.floor(allowed / risk_ps) if risk_ps > 0 else 0
    rr = (target - entry) / risk_ps if risk_ps > 0 and target else None
    return {
        "entry": entry, "stop": stop, "stop_pct": stop_pct, "risk_per_share": risk_ps,
        "max_rupee_risk": allowed, "shares": shares, "position_value": shares * entry,
        "target": target, "reward_risk": rr,
        "stop_ok": stop_pct <= dv["stop_max_pct"],
        "six_pct_rule_ok": cap > 0,
        "breakeven_trigger": entry + (target - entry) / 3 if target else None,
    }
