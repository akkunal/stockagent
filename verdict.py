"""Combine module scores into Strong / Watch / Avoid."""


def decide(results, cfg):
    w = cfg["weights"]
    num = den = 0.0
    scores = {}
    for name, res in results.items():
        s = res.score
        scores[name] = s
        if s is not None:
            num += s * w.get(name, 0)
            den += w.get(name, 0)
    total = num / den if den else 0.0
    blockers = [b for res in results.values() for b in res.blockers]
    v = cfg["verdict"]
    if blockers:
        verdict = "AVOID" if total < v["watch_min"] or len(blockers) >= 2 else "WATCH"
    elif total >= v["strong_min"]:
        verdict = "STRONG"
    elif total >= v["watch_min"]:
        verdict = "WATCH"
    else:
        verdict = "AVOID"
    return verdict, total, scores, blockers


def entry_trigger(results):
    """Live entry evidence: a recent Darvas breakout that is not extended, or the
    CM Slingshot scan firing today. Returns a short description or None."""
    d = results["darvas"]
    if d.extra.get("breakout_index") is not None:
        extended_ok = any(c.label.startswith("Not extended") and c.status == "PASS" for c in d.checks)
        if extended_ok:
            return "Darvas breakout"
    if results["heiken"].extra.get("slingshot_scan"):
        return "Slingshot scan"
    return None
