"""Web app for Vercel (Flask). Serves the page at / and the JSON API at /api/analyze."""
import html
import os
from urllib.parse import quote

from flask import Flask, jsonify, make_response, redirect, request, send_from_directory

import feedback
import gate
import webapi

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
OPEN_PATHS = {"/login", "/assets/bg.webp"}   # reachable without the password (the login page uses the background)


@app.before_request
def require_login():
    if not gate.enabled() or request.path in OPEN_PATHS:
        return None
    if gate.valid_cookie(request.cookies.get(gate.COOKIE)):
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="Please sign in."), 401
    dest = request.path + ("?" + request.query_string.decode("utf-8", "ignore") if request.query_string else "")
    return redirect("/login?next=" + quote(dest, safe=""))


@app.after_request
def keep_private(resp):
    """Never let a shared cache (Vercel's CDN) store a response that is behind the password."""
    if gate.enabled() and request.path not in OPEN_PATHS and "private" not in resp.headers.get("Cache-Control", ""):
        resp.headers["Cache-Control"] = "private, no-cache"
    if gate.enabled():
        resp.headers["X-Robots-Tag"] = "noindex"
    return resp


def _cache(resp, seconds):
    resp.headers["Cache-Control"] = (f"private, max-age={seconds}" if gate.enabled()
                                     else f"public, s-maxage={seconds}, stale-while-revalidate={seconds}")
    return resp


def _login_page(nxt, error="", status=200, name=""):
    page = open(os.path.join(HERE, "web", "login.html"), encoding="utf-8").read()
    page = page.replace("__NAME__", html.escape(name, quote=True)).replace("__NEXT__", html.escape(gate.safe_next(nxt), quote=True)).replace(
        "__ERROR__", f'<div class="err" role="alert">{html.escape(error)}</div>' if error else "")
    resp = make_response(page, status)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/login", methods=["GET", "POST"])
def login():
    if not gate.enabled():
        return redirect("/")
    nxt = request.values.get("next", "/")
    if request.method == "GET":
        return _login_page(nxt)
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or request.remote_addr or "?")
    name = gate.clean_name(request.form.get("name", "")) if request.form.get("name", "").strip() else ""
    ok = gate.check_password(request.form.get("password", ""))
    gate.penalty(ip, ok)
    if not ok:
        return _login_page(nxt, "Wrong password. Please try again.", 401, name)
    resp = redirect(gate.safe_next(nxt))
    resp.set_cookie(gate.COOKIE, gate.make_cookie(name), max_age=gate.DAYS * 86400, httponly=True, samesite="Lax",
                    secure=request.is_secure or request.headers.get("x-forwarded-proto", "") == "https")
    return resp


@app.get("/api/me")
def me():
    """Who is signed in (null when the password gate is off, so the pages show no user chip)."""
    if not gate.enabled():
        return jsonify(name=None)
    return jsonify(name=gate.session_name(request.cookies.get(gate.COOKIE)))


@app.get("/logout")
def logout():
    resp = redirect("/login")
    resp.delete_cookie(gate.COOKIE)
    return resp


@app.get("/")
def index():
    return send_from_directory(os.path.join(HERE, "web"), "index.html")


@app.get("/api/analyze")
def analyze():
    ticker = request.args.get("ticker", "")
    eq = request.args.get("equity")
    try:
        equity = float(eq) if eq else None
    except ValueError:
        return jsonify(error="equity must be a number"), 400
    try:
        result = webapi.run(ticker, equity)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:  # data source down, unknown symbol, etc.
        return jsonify(error=f"Could not analyse {ticker!r}: {str(e)[:200]}"), 502
    # cache identical requests briefly to go easy on the free data source
    return _cache(jsonify(result), 600)


@app.get("/api/news")
def news_for():
    """Latest headlines for one stock (title, source, link only); soft-fails to an empty list."""
    import re
    sym = request.args.get("symbol", "").upper().replace(".NS", "")
    if not re.fullmatch(r"[A-Z0-9&\-]{1,20}", sym):
        return jsonify(error="bad symbol"), 400
    try:
        import news
        items = news.stock(sym)
    except Exception:
        return _cache(jsonify(items=[], ok=False), 120)
    return _cache(jsonify(items=items, ok=True), 1800)


@app.get("/api/whatif")
def whatif():
    """Closing price on/after a past date and the latest close, for the 'if you had invested' box."""
    import re, datetime as dt
    sym = request.args.get("symbol", "").upper().replace(".NS", "")
    day = request.args.get("date", "")
    if not re.fullmatch(r"[A-Z0-9&\-]{1,20}", sym) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        return jsonify(error="bad input"), 400
    try:
        start = dt.date.fromisoformat(day)
    except ValueError:
        return jsonify(error="bad date"), 400
    if start > dt.date.today() or start < dt.date(2000, 1, 1):
        return jsonify(error="Pick a date between 2000 and today."), 400
    try:
        import yfinance as yf
        h = yf.Ticker(sym + ".NS").history(start=str(start), auto_adjust=True)["Close"].dropna()
    except Exception as e:
        return jsonify(error="Price data is unavailable right now."), 502
    if len(h) == 0:
        return jsonify(error="No prices on or after that date (the stock may not have been listed yet)."), 404
    return _cache(jsonify(buy_date=h.index[0].strftime("%Y-%m-%d"), buy=round(float(h.iloc[0]), 2),
                          now_date=h.index[-1].strftime("%Y-%m-%d"), now=round(float(h.iloc[-1]), 2)), 600)


@app.get("/assets/<path:name>")
def assets(name):
    return send_from_directory(os.path.join(HERE, "web"), name, max_age=86400)


@app.get("/scan")
def scan_page():
    return send_from_directory(os.path.join(HERE, "web"), "scan.html")


def _published(name, env, missing_msg):
    """Daily JSON published on GitHub (refreshed by the Action), else the copy bundled with the deploy."""
    import json
    d = None
    try:
        import requests
        r = requests.get(os.environ.get(env, f"https://raw.githubusercontent.com/akkunal/stockagent/main/{name}"), timeout=6)
        if r.ok:
            d = r.json()
    except Exception:
        d = None
    if d is None:
        try:
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return jsonify(error=missing_msg), 404
    return _cache(jsonify(d), 300)


@app.get("/api/scan")
def scan_data():
    return _published("scan.json", "SCAN_URL", "The scan has not been published yet. Please check back after the market close.")


@app.get("/api/ipo")
def ipo_data():
    return _published("ipo.json", "IPO_URL", "IPO data is not available yet.")


@app.get("/api/live")
def live_data():
    """Near-live market overview from NSE (cached about a minute); the page falls back to the daily data on error."""
    try:
        import live
        d = live.get(60)
    except Exception:
        return jsonify(error="Live data is unavailable right now."), 502
    resp = jsonify(d)
    resp.headers["Cache-Control"] = "private, max-age=30" if gate.enabled() else "public, s-maxage=30, stale-while-revalidate=30"
    return resp


@app.get("/api/market")
def market_data():
    return _published("market.json", "MARKET_URL", "Market overview is not available yet.")


@app.post("/api/feedback")
def send_feedback():
    data = request.get_json(silent=True) or {}
    try:
        feedback.save(data)
    except feedback.FeedbackError as e:
        if e.status == 200:  # honeypot: pretend success
            return jsonify(ok=True)
        return jsonify(error=str(e)), e.status
    return jsonify(ok=True)
