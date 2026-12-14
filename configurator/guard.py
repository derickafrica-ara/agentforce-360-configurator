"""Keeps a public page cheap and hard to abuse. All limits are environment variables.

    STUDIO_AI_OFF=1              kill switch: every request uses the offline rules
    STUDIO_DAILY_AI_CAP=150      AI runs (design + change) per UTC day, for everyone together
    STUDIO_PER_IP_HOUR=6         AI runs per visitor IP per hour
    STUDIO_CHANGES_PER_BLUEPRINT=5

When a limit is hit the visitor still gets a blueprint, from the crew's rules, with a note.
Counters live in memory: one Heroku dyno, reset on restart. Good enough for a demo.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

_lock = threading.Lock()
_ip_hits: dict[str, deque] = defaultdict(deque)
_day = {"date": "", "count": 0}


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def ai_off() -> bool:
    return os.environ.get("STUDIO_AI_OFF") == "1"


def admit(ip: str) -> tuple[bool, str]:
    """May this visitor use the AI path now? Returns (allowed, reason if not)."""
    if ai_off():
        return False, "Live AI is switched off right now, so the crew's rules drew this blueprint."
    now = time.time()
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    with _lock:
        if _day["date"] != today:
            _day.update(date=today, count=0)
        if _day["count"] >= _int("STUDIO_DAILY_AI_CAP", 150):
            return False, "Today's live AI budget is used up, so the crew's rules drew this blueprint. Try again tomorrow."
        q = _ip_hits[ip]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= _int("STUDIO_PER_IP_HOUR", 6):
            return False, "You've reached this hour's live AI limit, so the crew's rules drew this blueprint."
        q.append(now)
        _day["count"] += 1
        if len(_ip_hits) > 5000:  # forget idle visitors
            for k in [k for k, v in _ip_hits.items() if not v or now - v[-1] > 3600]:
                _ip_hits.pop(k, None)
    return True, ""


def usage() -> dict:
    with _lock:
        return {"date": _day["date"], "ai_runs_today": _day["count"], "daily_cap": _int("STUDIO_DAILY_AI_CAP", 150)}


def reset() -> None:  # tests
    with _lock:
        _ip_hits.clear()
        _day.update(date="", count=0)
