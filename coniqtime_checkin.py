"""
ConiqTime (coniqtime.vercel.app): login and time-entry check-in via the web API.

Uses NextAuth (email + password) and REST API for time entries. Domain logic is
separate from the CLI.

Usage:
  export CONIQTIME_EMAIL=your_email
  export CONIQTIME_PASSWORD=your_password

  # Clock in (start time entry now)
  python coniqtime_checkin.py --clock-in

  # Clock out (end current open time entry)
  python coniqtime_checkin.py --clock-out

  # List today's time entries
  python coniqtime_checkin.py --list
"""

from __future__ import annotations

import argparse
import os
from datetime import datetime, timezone
from typing import Any, Optional

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = os.getenv("CONIQTIME_BASE_URL", "https://coniqtime.vercel.app").rstrip("/")

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


# ---------------------------------------------------------------------------
# Domain layer: session, NextAuth login, time entries
# ---------------------------------------------------------------------------


def create_session() -> requests.Session:
    """Create a requests session with browser-like headers."""
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
        "Accept-Language": "en-GB,en;q=0.9",
        "Origin": BASE_URL,
        "Referer": f"{BASE_URL}/login",
    })
    return session


def get_csrf(session: requests.Session) -> Optional[str]:
    """Fetch CSRF token from NextAuth (GET /api/auth/csrf)."""
    r = session.get(f"{BASE_URL}/api/auth/csrf", timeout=15)
    if r.status_code != 200:
        return None
    try:
        data = r.json()
        return data.get("csrfToken")
    except (ValueError, TypeError):
        return None


def login(
    session: requests.Session,
    email: str,
    password: str,
) -> tuple[bool, str]:
    """
    Log in via NextAuth credentials provider.
    POST /api/auth/callback/credentials with csrfToken, email, password.
    Returns (success, message).
    """
    csrf = get_csrf(session)
    if not csrf:
        return False, "Could not get CSRF token."

    payload = {
        "csrfToken": csrf,
        "email": email,
        "password": password,
        "redirect": "false",
        "json": "true",
    }

    r = session.post(
        f"{BASE_URL}/api/auth/callback/credentials",
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"{BASE_URL}/login",
        },
        allow_redirects=False,
        timeout=15,
    )

    if r.status_code != 200:
        return False, f"Login HTTP {r.status_code}"

    try:
        data = r.json()
        url = data.get("url", "")
        if "signin" in url or "csrf=true" in url:
            return False, "Invalid email or password."
        return True, "OK"
    except (ValueError, TypeError):
        return False, "Invalid login response."


def list_time_entries(session: requests.Session) -> tuple[bool, list[dict[str, Any]], str]:
    """
    GET /api/time-entries. Returns (success, entries, message).
    Entries are raw API objects (id, startTime, endTime, creationMethod, etc.).
    """
    r = session.get(f"{BASE_URL}/api/time-entries", timeout=15)
    if r.status_code != 200:
        return False, [], f"HTTP {r.status_code}"
    try:
        entries = r.json()
        if not isinstance(entries, list):
            return False, [], "Unexpected response format."
        return True, entries, "OK"
    except (ValueError, TypeError):
        return False, [], "Invalid JSON response."


def clock_in(session: requests.Session) -> tuple[bool, str]:
    """
    Start a new time entry (clock in). POST /api/time-entries with action clock-in.
    Returns (success, message).
    """
    r = session.post(
        f"{BASE_URL}/api/time-entries",
        json={"action": "clock-in"},
        headers={"Content-Type": "application/json"},
        timeout=15,
    )

    if r.status_code == 201:
        try:
            data = r.json()
            start = data.get("startTime", "")
            return True, f"Clock-in recorded at {start}."
        except (ValueError, TypeError):
            return True, "Clock-in recorded."
    if r.status_code == 400:
        try:
            err = r.json()
            msg = err.get("error", "") or err.get("message", str(err))
            if "already have a time entry" in msg.lower():
                return False, "Already clocked in. Clock out first."
            return False, msg
        except (ValueError, TypeError):
            pass
    return False, f"HTTP {r.status_code}: {r.text[:200]}"


def get_open_entry(session: requests.Session) -> Optional[dict[str, Any]]:
    """Return the current open time entry (endTime is None), or None."""
    ok, entries, _ = list_time_entries(session)
    if not ok:
        return None
    for e in entries:
        if e.get("endTime") is None:
            return e
    return None


def clock_out(session: requests.Session) -> tuple[bool, str]:
    """
    End the current open time entry (clock out). Finds open entry and PATCHes endTime to now.
    Returns (success, message).
    """
    open_entry = get_open_entry(session)
    if not open_entry:
        return False, "No open time entry. Clock in first."

    entry_id = open_entry.get("id")
    if not entry_id:
        return False, "Invalid open entry (no id)."

    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

    r = session.patch(
        f"{BASE_URL}/api/time-entries/{entry_id}",
        json={"endTime": now_iso},
        headers={"Content-Type": "application/json"},
        timeout=15,
    )

    if r.status_code == 200:
        return True, f"Clock-out recorded for entry {entry_id}."
    if r.status_code == 400:
        try:
            err = r.json()
            msg = err.get("error", "") or err.get("message", str(err))
            return False, msg
        except (ValueError, TypeError):
            pass
    return False, f"HTTP {r.status_code}: {r.text[:200]}"


def run_clock_in(email: str, password: str) -> tuple[bool, str]:
    """Full flow: login, then clock in. Returns (success, message)."""
    session = create_session()
    ok, msg = login(session, email, password)
    if not ok:
        return False, msg
    return clock_in(session)


def run_clock_out(email: str, password: str) -> tuple[bool, str]:
    """Full flow: login, then clock out. Returns (success, message)."""
    session = create_session()
    ok, msg = login(session, email, password)
    if not ok:
        return False, msg
    return clock_out(session)


def run_list(email: str, password: str) -> tuple[bool, list[dict[str, Any]], str]:
    """Full flow: login, then list time entries. Returns (success, entries, message)."""
    session = create_session()
    ok, msg = login(session, email, password)
    if not ok:
        return False, [], msg
    return list_time_entries(session)


# ---------------------------------------------------------------------------
# CLI (presentation layer)
# ---------------------------------------------------------------------------


def _format_entries(entries: list[dict[str, Any]]) -> str:
    lines = []
    for e in entries:
        eid = e.get("id", "?")[:12]
        start = e.get("startTime", "")
        end = e.get("endTime") or "open"
        method = e.get("creationMethod", "")
        lines.append(f"  {eid}  {start}  ->  {end}  ({method})")
    return "\n".join(lines) if lines else "  No time entries."


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(
        description="ConiqTime: clock in, clock out, list time entries."
    )
    parser.add_argument("--clock-in", action="store_true", help="Start time entry (clock in)")
    parser.add_argument("--clock-out", action="store_true", help="End current time entry (clock out)")
    parser.add_argument("--list", action="store_true", help="List time entries")
    args = parser.parse_args()

    email = os.getenv("CONIQTIME_EMAIL")
    password = os.getenv("CONIQTIME_PASSWORD")

    if not email or not password:
        print("Error: set CONIQTIME_EMAIL and CONIQTIME_PASSWORD (e.g. in .env).")
        return

    if args.clock_in:
        ok, msg = run_clock_in(email, password)
        if ok:
            print(msg)
        else:
            print("Error:", msg)
        return

    if args.clock_out:
        ok, msg = run_clock_out(email, password)
        if ok:
            print(msg)
        else:
            print("Error:", msg)
        return

    if args.list:
        ok, entries, msg = run_list(email, password)
        if not ok:
            print("Error:", msg)
            return
        print("Time entries:")
        print(_format_entries(entries))
        return

    parser.print_help()


if __name__ == "__main__":
    main()
