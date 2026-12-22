"""One shared password for the whole site.

The password lives only in the SITE_PASSWORD environment variable (never in the repo, which is public).
If SITE_PASSWORD is not set the gate is OFF, so set it in Vercel before relying on it.

A correct password sets a signed cookie (HMAC keyed with the password itself), so changing the password
signs everyone out. No database is needed.
"""
import hashlib
import hmac
import os
import time

COOKIE = "ss"
DAYS = 30
_fails = {}   # per-instance memory: ip -> (count, last_time). Serverless instances come and go, so this is best effort.


def password():
    return os.environ.get("SITE_PASSWORD", "")


def enabled():
    return bool(password())


def _sig(expiry):
    return hmac.new(password().encode("utf-8"), f"v1|{expiry}".encode(), hashlib.sha256).hexdigest()


def make_cookie():
    expiry = int(time.time()) + DAYS * 86400
    return f"{expiry}.{_sig(expiry)}"


def valid_cookie(value):
    if not enabled():
        return True
    try:
        expiry, sig = (value or "").split(".", 1)
        return int(expiry) > time.time() and hmac.compare_digest(sig, _sig(int(expiry)))
    except Exception:
        return False


def check_password(given):
    return enabled() and hmac.compare_digest(hashlib.sha256((given or "").encode()).digest(),
                                             hashlib.sha256(password().encode()).digest())


def penalty(ip, ok):
    """Sleep longer after repeated wrong passwords from the same address (capped at 8 s)."""
    n, _ = _fails.get(ip, (0, 0))
    if ok:
        _fails.pop(ip, None)
        return
    n += 1
    _fails[ip] = (n, time.time())
    if len(_fails) > 2000:
        _fails.clear()
    time.sleep(min(1.0 * n, 8.0))


def safe_next(n):
    """Only allow a relative path on this site as the post-login destination."""
    return n if isinstance(n, str) and n.startswith("/") and not n.startswith("//") and "\\" not in n else "/"
