"""Vercel serverless function: GET /api/analyze?ticker=TCS[&equity=1000000]"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import webapi  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _send(self, code, body, cache="no-store"):
        raw = json.dumps(body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        q = parse_qs(urlparse(self.path).query)
        ticker = (q.get("ticker") or [""])[0]
        try:
            eq = (q.get("equity") or [None])[0]
            equity = float(eq) if eq else None
        except ValueError:
            return self._send(400, {"error": "equity must be a number"})
        try:
            result = webapi.run(ticker, equity)
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # data source down, unknown symbol, etc.
            return self._send(502, {"error": f"Could not analyse {ticker!r}: {str(e)[:200]}"})
        # cache identical requests briefly to go easy on the free data source
        self._send(200, result, cache="public, s-maxage=600, stale-while-revalidate=600")
