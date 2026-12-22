"""One shared password for the whole site.

The password lives only in the SITE_PASSWORD environment variable (never in the repo, which is public).
If SITE_PASSWORD is not set the gate is OFF, so set it in Vercel before relying on it.

A correct password sets a signed cookie (HMAC keyed with the password itself) that holds the visitor's
display name and lasts one day. Changing the password signs everyone out. No database is needed.
"""
import base64
import hashlib
import hmac
import os
import time

COOKIE = "ss"
DAYS = 1
_fails = {}   # per-instance memory: ip -> (count, last_time). Serverless instances come and go, so this is best effort.


def password():
    return os.environ.get("SITE_PASSWORD", "")


def enabled():
    return bool(password())


def _sig(expiry, name):
    return hmac.new(password().encode("utf-8"), f"v1|{expiry}|{name}".encode(), hashlib.sha256).hexdigest()


def clean_name(raw):
    """Display name: letters, digits, spaces and . ' - _ only, max 30 characters; blank becomes Guest."""
    s = "".join(ch for ch in (raw or "") if ch.isalnum() or ch in " .'-_")
    s = " ".join(s.split())[:30].strip()
    return s or "Guest"


def make_cookie(name="Guest"):
    name = clean_name(name)
    expiry = int(time.time()) + DAYS * 86400
    tag = base64.urlsafe_b64encode(name.encode("utf-8")).decode().rstrip("=")
    return f"{expiry}.{tag}.{_sig(expiry, name)}"


def session_name(value):
    """The signed-in visitor's name, or None if the cookie is missing, forged or expired."""
    try:
        expiry, tag, sig = (value or "").split(".", 2)
        name = base64.urlsafe_b64decode(tag + "=" * (-len(tag) % 4)).decode("utf-8")
        if int(expiry) > time.time() and hmac.compare_digest(sig, _sig(int(expiry), name)):
            return name
    except Exception:
        pass
    return None


def valid_cookie(value):
    return True if not enabled() else session_name(value) is not None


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
