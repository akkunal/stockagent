"""Download the Nifty 500 list and cache 5y daily prices (parallel, resumable)."""
import io
import os
import pickle
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests

import data as D

OUT = "cache"
os.makedirs(OUT, exist_ok=True)


def constituents():
    r = requests.get("https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
                     headers={"User-Agent": "Mozilla/5.0"}, timeout=30, verify=os.environ.get("CURL_CA_BUNDLE", True))
    r.raise_for_status()
    return pd.read_csv(io.StringIO(r.text))


def get(sym):
    path = os.path.join(OUT, sym.replace("&", "_").replace("-", "_") + ".pkl")
    if os.path.exists(path):
        return sym, True, None
    for attempt in range(3):
        try:
            df = D.load_prices(sym + ".NS", "5y")
            pickle.dump(df, open(path, "wb"))
            return sym, True, None
        except Exception as e:
            err = str(e)[:80]
    return sym, False, err


if __name__ == "__main__":
    cons = constituents()
    cons.to_csv(os.path.join(OUT, "nifty500.csv"), index=False)
    syms = list(cons["Symbol"])
    print(len(syms), "symbols", flush=True)
    bench = D.load_prices("^NSEI", "5y")
    pickle.dump(bench, open(os.path.join(OUT, "_NSEI.pkl"), "wb"))
    ok = bad = 0
    failed = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        for f in as_completed([ex.submit(get, s) for s in syms]):
            s, good, err = f.result()
            ok += good
            bad += (not good)
            if not good:
                failed.append((s, err))
            if (ok + bad) % 50 == 0:
                print(f"{ok + bad}/{len(syms)} done, {bad} failed", flush=True)
    print("DONE", ok, "ok", bad, "failed")
    for s, e in failed:
        print("  failed:", s, e)
