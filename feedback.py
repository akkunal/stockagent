"""Feedback storage: appends one line per entry to feedbacks.txt in the GitHub repo.

Needs a GitHub token in the GITHUB_TOKEN environment variable (fine-grained token,
this repository only, Contents: read and write). Optional: GITHUB_REPO (default
akkunal/stockagent) and GITHUB_BRANCH (default main).
For local testing set FEEDBACK_LOCAL=1 to write to feedbacks.local.txt instead.
"""
import base64
import datetime as dt
import os
import re
import time

import requests

API = "https://api.github.com"
PATH = "feedbacks.txt"
HEADER = "# Feedback log (public). One entry per line: UTC time | symbol | rating | message\n"
MAX_FILE = 500_000  # stop accepting feedback if the file grows past this (spam guard)
MIN_SECONDS_ON_PAGE = 3


class FeedbackError(Exception):
    """Raised with a message that is safe to show to the visitor."""

    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def _clean(s, n):
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(s or ""))
    return re.sub(r"\s+", " ", s).strip()[:n]


def build_line(payload):
    if payload.get("website"):  # honeypot field, real users never fill it
        raise FeedbackError("Thanks!", 200)
    try:
        elapsed = float(payload.get("elapsed", 0))
    except (TypeError, ValueError):
        elapsed = 0
    if elapsed < MIN_SECONDS_ON_PAGE * 1000:
        raise FeedbackError("Please take a moment to write your feedback, then send it.")
    msg = _clean(payload.get("message"), 1000)
    if len(msg) < 5:
        raise FeedbackError("Please write at least a few words.")
    ticker = _clean(payload.get("ticker"), 20).upper()
    if ticker and not re.fullmatch(r"[A-Z0-9&.\-]{1,20}", ticker):
        ticker = ""
    try:
        rating = int(payload.get("rating") or 0)
    except (TypeError, ValueError):
        rating = 0
    rating_s = f"{rating}/5" if 1 <= rating <= 5 else "-"
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"{stamp} | {ticker or '-'} | {rating_s} | {msg}"


def _append_local(line):
    with open("feedbacks.local.txt", "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _append_github(line):
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise FeedbackError("Feedback is not set up on this server yet.", 503)
    repo = os.environ.get("GITHUB_REPO", "akkunal/stockagent")
    branch = os.environ.get("GITHUB_BRANCH", "main")
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    url = f"{API}/repos/{repo}/contents/{PATH}"
    for attempt in range(3):
        r = requests.get(url, params={"ref": branch}, headers=h, timeout=10)
        if r.status_code == 200:
            j = r.json()
            text, sha = base64.b64decode(j["content"]).decode("utf-8", "replace"), j["sha"]
        elif r.status_code == 404:
            text, sha = HEADER, None
        else:
            raise FeedbackError("Could not save your feedback right now. Please try again later.", 502)
        if len(text) > MAX_FILE:
            raise FeedbackError("The feedback file is full for now. Please try again later.", 503)
        new = text + ("" if text.endswith("\n") else "\n") + line + "\n"
        body = {"message": "Add feedback", "content": base64.b64encode(new.encode("utf-8")).decode(), "branch": branch}
        if sha:
            body["sha"] = sha
        p = requests.put(url, json=body, headers=h, timeout=10)
        if p.status_code in (200, 201):
            return
        if p.status_code in (409, 422):  # someone else wrote at the same moment, retry with the fresh version
            time.sleep(0.5 * (attempt + 1))
            continue
        raise FeedbackError("Could not save your feedback right now. Please try again later.", 502)
    raise FeedbackError("Busy right now. Please try again in a moment.", 503)


def save(payload):
    line = build_line(payload)
    if os.environ.get("FEEDBACK_LOCAL") == "1":
        _append_local(line)
    else:
        _append_github(line)
