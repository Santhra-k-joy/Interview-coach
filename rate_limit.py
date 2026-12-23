"""Persistent request quotas for the Gemini models used by the coach."""
import asyncio
import json
import sqlite3
import time
from contextvars import ContextVar
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx


MODEL_LIMITS = {
    "gemini-3.5-flash-lite": (12, 450),
    "gemini-3.1-flash-lite": (12, 450),
}
PACIFIC = ZoneInfo("America/Los_Angeles")
quota_progress = ContextVar("quota_progress", default=None)


class DailyQuotaExhausted(Exception):
    pass


class QuotaBusy(Exception):
    pass


def day_bounds(now: float) -> tuple[float, float]:
    today = datetime.fromtimestamp(now, PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0)
    return today.timestamp(), (today + timedelta(days=1)).timestamp()


class QuotaLedger:
    def __init__(self, path: str | Path, limits=None):
        self.path = str(path)
        self.limits = MODEL_LIMITS if limits is None else limits
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TABLE IF NOT EXISTS requests (model TEXT, ts REAL)")
            db.execute("CREATE INDEX IF NOT EXISTS requests_model_ts ON requests(model, ts)")
            db.execute("CREATE TABLE IF NOT EXISTS cooldowns (model TEXT PRIMARY KEY, until REAL)")

    def reserve(self, now: float) -> tuple[str | None, float | None]:
        start, reset = day_bounds(now)
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM requests WHERE ts < ?", (min(start, now - 60),))
            waits = []
            for model, (rpm, rpd) in self.limits.items():
                daily = db.execute("SELECT COUNT(*) FROM requests WHERE model=? AND ts>=?", (model, start)).fetchone()[0]
                if daily >= rpd:
                    continue
                cooldown = db.execute("SELECT until FROM cooldowns WHERE model=?", (model,)).fetchone()
                if cooldown and cooldown[0] >= reset:
                    continue
                wait = max(0, cooldown[0] - now) if cooldown else 0
                recent = db.execute("SELECT ts FROM requests WHERE model=? AND ts>? ORDER BY ts", (model, now - 60)).fetchall()
                if len(recent) >= rpm:
                    wait = max(wait, recent[len(recent) - rpm][0] + 60 - now + 0.1)
                if wait > 0:
                    waits.append(wait)
                    continue
                db.execute("INSERT INTO requests VALUES (?, ?)", (model, now))
                return model, 0
            return None, min(waits) if waits else None

    def cool_down(self, model: str, until: float):
        with sqlite3.connect(self.path, timeout=10) as db:
            db.execute("INSERT INTO cooldowns VALUES (?, ?) ON CONFLICT(model) DO UPDATE SET until=MAX(until, excluded.until)", (model, until))


def daily_error(response: httpx.Response) -> bool:
    text = response.text.lower()
    return any(marker in text for marker in ("perday", "per_day", "per day", "daily quota", "requests/day"))


def retry_seconds(response: httpx.Response) -> float:
    try:
        return max(1, float(response.headers.get("retry-after", "60")))
    except ValueError:
        return 60


class GeminiQuotaClient(httpx.AsyncClient):
    """Throttle individual HTTP calls, including tool and structured-output retries."""

    def __init__(self, ledger: QuotaLedger, **kwargs):
        super().__init__(**kwargs)
        self.ledger = ledger

    async def send(self, request, **kwargs):
        if request.method != "POST" or not request.url.path.endswith("/chat/completions"):
            return await super().send(request, **kwargs)
        payload = json.loads(request.content)
        deadline = time.monotonic() + 180
        while True:
            if time.monotonic() >= deadline:
                raise QuotaBusy("AI capacity is busy. Please retry in a minute.")
            model, wait = self.ledger.reserve(time.time())
            if model is None:
                if wait is None:
                    raise DailyQuotaExhausted("Today's free AI capacity has been reached. Please try after midnight Pacific time (approximately 12:30–1:30 PM IST).")
                progress = quota_progress.get()
                if progress:
                    progress(f"Waiting for AI capacity · about {max(1, round(wait))} seconds")
                await asyncio.sleep(min(wait, 5))
                continue

            progress = quota_progress.get()
            if progress:
                progress("Interview agents are working…")
            payload["model"] = model
            headers = dict(request.headers)
            headers.pop("content-length", None)
            attempt = httpx.Request(request.method, request.url, headers=headers, json=payload, extensions=request.extensions)
            response = await super().send(attempt, **kwargs)
            if response.status_code not in (429, 502, 503, 504):
                return response
            await response.aread()
            if response.status_code == 429 and daily_error(response):
                _, reset = day_bounds(time.time())
                self.ledger.cool_down(model, reset)
            else:
                self.ledger.cool_down(model, time.time() + (retry_seconds(response) if response.status_code == 429 else 5))
            await response.aclose()


def user_facing_error(error: Exception) -> str | None:
    current = error
    while current:
        if isinstance(current, (DailyQuotaExhausted, QuotaBusy)):
            return str(current)
        if getattr(current, "status_code", None) == 429:
            return "AI capacity is busy. Please try again shortly."
        current = current.__cause__ or current.__context__
    return None
