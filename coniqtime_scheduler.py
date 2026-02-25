"""
ConiqTime scheduler: background daemon that performs clock-in and clock-out at
configured times every weekday (09:00 in, 14:00 out lunch, 15:00 in, 18:00 out).

Uses Europe/Madrid timezone. Polls every 30 seconds and fires each slot once per day.
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from coniqtime_checkin import (
    run_clock_in,
    run_clock_out,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TIMEZONE = "Europe/Madrid"
POLL_INTERVAL_SEC = 30
TOLERANCE_MINUTES = 60  # Fire if current time is within this many minutes of slot time

# (hour, minute), "in" or "out"
SCHEDULE = [
    (9, 0, "in"),   # 09:00 clock in
    (14, 0, "out"), # 14:00 clock out (lunch)
    (15, 0, "in"),  # 15:00 clock in
    (18, 0, "out"), # 18:00 clock out
]

LOG_DIR = Path(__file__).resolve().parent / "logs"
LOG_FILE = LOG_DIR / "coniqtime_scheduler.log"


def setup_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[
            logging.FileHandler(LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )


def now_madrid() -> datetime:
    """Current time in Europe/Madrid (handling DST via zoneinfo if available)."""
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(TIMEZONE))
    except ImportError:
        import datetime as dt
        return datetime.utcnow() + dt.timedelta(hours=1)


def slot_key(day: str, index: int) -> str:
    return f"{day}-{index}"


def main() -> None:
    load_dotenv()
    setup_logging()
    log = logging.getLogger(__name__)

    email = os.getenv("CONIQTIME_EMAIL")
    password = os.getenv("CONIQTIME_PASSWORD")

    if not email or not password:
        log.error("CONIQTIME_EMAIL and CONIQTIME_PASSWORD must be set.")
        return

    log.info("ConiqTime scheduler started (weekdays only, Europe/Madrid)")
    fired_today: set[str] = set()
    last_date: str | None = None

    while True:
        try:
            now = now_madrid()
            today = now.strftime("%Y-%m-%d")

            if last_date != today:
                last_date = today
                fired_today = set()

            if now.weekday() >= 5:
                time.sleep(POLL_INTERVAL_SEC)
                continue

            now_minutes = now.hour * 60 + now.minute

            for i, (h, m, action) in enumerate(SCHEDULE):
                key = slot_key(today, i)
                if key in fired_today:
                    continue

                slot_minutes = h * 60 + m
                if abs(now_minutes - slot_minutes) <= TOLERANCE_MINUTES:
                    log.info("Firing %s at %02d:%02d (slot %d)", action, h, m, i)
                    if action == "in":
                        ok, msg = run_clock_in(email, password)
                    else:
                        ok, msg = run_clock_out(email, password)
                    if ok:
                        log.info("OK: %s", msg)
                        fired_today.add(key)
                    else:
                        log.warning("Failed: %s", msg)

        except Exception as e:
            log.exception("Scheduler error: %s", e)

        time.sleep(POLL_INTERVAL_SEC)


if __name__ == "__main__":
    main()
