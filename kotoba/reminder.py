"""Daily reminder as a calendar event (iCalendar, RFC 5545): GET /api/reminder.ics

The app has no accounts and no push server, so the one reminder a learner picks is a repeating event that
their own calendar app shows at the chosen time, every day except their weekly rest day.
The time is "floating" (no time zone): the calendar uses the device's local time, also when travelling.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from functools import lru_cache
from pathlib import Path

from .tutor import LANGUAGES, BadRequest

STRINGS = Path(__file__).resolve().parent.parent / "app" / "strings.json"
DAYS = ["SU", "MO", "TU", "WE", "TH", "FR", "SA"]   # index = JavaScript getDay() (0 = Sunday)
_TIME = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_UID = re.compile(r"^[a-z0-9-]{8,64}$")


@lru_cache(maxsize=1)
def _strings() -> dict:
    return json.loads(STRINGS.read_text(encoding="utf-8"))


def check_params(query: dict[str, list[str]]) -> tuple[str, int, str, str]:
    """(time "HH:MM", rest day -1..6, lang, uid) from a parsed query string."""
    one = lambda k: (query.get(k) or [""])[0]
    time, rest, lang, uid = one("time"), one("rest"), one("lang"), one("uid")
    if not _TIME.match(time):
        raise BadRequest("time must be HH:MM")
    if rest not in {str(i) for i in range(-1, 7)}:
        raise BadRequest("rest must be -1..6")
    if lang not in LANGUAGES:
        raise BadRequest("unknown lang")
    if not _UID.match(uid):
        raise BadRequest("bad uid")
    return time, int(rest), lang, uid


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Lines longer than 75 octets continue on the next line after CRLF + space (RFC 5545, 3.1)."""
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def calendar(time: str, rest: int, lang: str, uid: str, now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    s = _strings()[lang]["habits"]
    hh, mm = time.split(":")
    start = now.strftime("%Y%m%d") + f"T{hh}{mm}00"
    rule = "FREQ=DAILY" if rest < 0 else "FREQ=WEEKLY;BYDAY=" + ",".join(d for i, d in enumerate(DAYS) if i != rest)
    summary, desc = _escape(s["ics_title"]), _escape(s["ics_desc"])
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Kotoba Trip//Daily reminder//EN", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid}@kotoba-trip",
        f"SEQUENCE:{int(now.timestamp())}",   # a newer file replaces the older event where the calendar supports it
        "DTSTAMP:" + now.strftime("%Y%m%dT%H%M%SZ"),
        f"DTSTART:{start}",
        "DURATION:PT10M",
        f"RRULE:{rule}",
        f"SUMMARY:{summary}",
        f"DESCRIPTION:{desc}",
        "TRANSP:TRANSPARENT",
        "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{summary}", "TRIGGER:PT0M", "END:VALARM",
        "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
