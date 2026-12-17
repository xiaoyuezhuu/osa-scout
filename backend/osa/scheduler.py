"""In-process scheduler for hosts without cron: nightly crawl, weekly feed. Enabled with OSA_SCHEDULE=1.
Times are in the TZ environment variable (set TZ=America/Costa_Rica on the service)."""
from __future__ import annotations

import threading
import time

from . import config as C

SCRAPE_AT = (3, 30)          # every day
FEED_AT = (0, 4, 30)         # Monday 04:30 (weekday 0 = Monday)
_state = {"last_scrape_day": None, "last_feed_day": None}


def _log(m: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [scheduler] {m}"
    print(line, flush=True)
    try:
        (C.DATA_DIR / "logs").mkdir(parents=True, exist_ok=True)
        with open(C.DATA_DIR / "logs" / "scheduler.log", "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _tick() -> None:
    now = time.localtime()
    day = time.strftime("%Y-%m-%d", now)
    if (now.tm_hour, now.tm_min) >= SCRAPE_AT and _state["last_scrape_day"] != day:
        _state["last_scrape_day"] = day
        from .scrapers.run import run as scrape_run
        _log("nightly crawl starting")
        try:
            scrape_run(log=_log)
        except Exception as e:  # noqa: BLE001
            _log(f"crawl failed: {e!r}")
    if now.tm_wday == FEED_AT[0] and (now.tm_hour, now.tm_min) >= FEED_AT[1:] and _state["last_feed_day"] != day:
        _state["last_feed_day"] = day
        from . import feed
        _log("weekly feed starting")
        try:
            feed.run(log=_log)
        except Exception as e:  # noqa: BLE001
            _log(f"feed failed: {e!r}")


def start() -> None:
    # Do not "catch up" on a time that already passed before the process started; otherwise every
    # deploy after 03:30 would kick off an hour-long crawl immediately.
    now = time.localtime()
    day = time.strftime("%Y-%m-%d", now)
    if (now.tm_hour, now.tm_min) >= SCRAPE_AT:
        _state["last_scrape_day"] = day
    if now.tm_wday == FEED_AT[0] and (now.tm_hour, now.tm_min) >= FEED_AT[1:]:
        _state["last_feed_day"] = day

    def loop():
        _log("scheduler on: crawl daily 03:30, feed Mondays 04:30 (local time)")
        while True:
            try:
                _tick()
            except Exception as e:  # noqa: BLE001
                _log(f"tick failed: {e!r}")
            time.sleep(60)

    threading.Thread(target=loop, daemon=True, name="osa-scheduler").start()
