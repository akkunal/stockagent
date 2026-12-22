"""Web app for Vercel (Flask). Serves the page at / and the JSON API at /api/analyze."""
import os

from flask import Flask, jsonify, request, send_from_directory

import feedback
import webapi

HERE = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)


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
    resp = jsonify(result)
    # cache identical requests briefly to go easy on the free data source
    resp.headers["Cache-Control"] = "public, s-maxage=600, stale-while-revalidate=600"
    return resp


@app.get("/assets/<path:name>")
def assets(name):
    return send_from_directory(os.path.join(HERE, "web"), name, max_age=86400)


@app.get("/scan")
def scan_page():
    return send_from_directory(os.path.join(HERE, "web"), "scan.html")


@app.get("/api/scan")
def scan_data():
    """Latest Nifty 500 scan: the published scan.json on GitHub (refreshed daily), else the bundled copy."""
    import json
    d = None
    try:
        import requests
        r = requests.get(os.environ.get("SCAN_URL", "https://raw.githubusercontent.com/akkunal/stockagent/main/scan.json"), timeout=6)
        if r.ok:
            d = r.json()
    except Exception:
        d = None
    if d is None:
        try:
            with open(os.path.join(HERE, "scan.json"), encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return jsonify(error="The scan has not been published yet. Please check back after the market close."), 404
    resp = jsonify(d)
    resp.headers["Cache-Control"] = "public, s-maxage=900, stale-while-revalidate=900"
    return resp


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
