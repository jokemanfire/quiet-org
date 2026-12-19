"""A small iCalendar reader used to measure the meeting cost before adoption.

Only what an audit needs: VEVENT start/end, attendees, summary and whether the
event repeats. No recurrence expansion: an RRULE counts as recurring and its
first occurrence is priced once, which is what a baseline needs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from .rules import REPORT_ONLY

_UNFOLD = re.compile(r"\r?\n[ \t]")
_DURATION = re.compile(r"^P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


@dataclass
class CalendarEvent:
    summary: str
    start: float
    end: float
    attendees: int = 0
    recurring: bool = False
    all_day: bool = False

    @property
    def minutes(self) -> int:
        return max(0, int(round((self.end - self.start) / 60.0)))


def _unfold(text: str) -> list[str]:
    return _UNFOLD.sub("", text.replace("\r\n", "\n")).splitlines()


def _unescape(value: str) -> str:
    return (
        value.replace("\\n", "\n")
        .replace("\\N", "\n")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
    )


def _parse_dt(value: str) -> tuple[float, bool]:
    """Return (epoch, all_day). Naive times are read as UTC for determinism."""
    value = value.strip()
    if len(value) == 8:  # all-day: YYYYMMDD
        dt = datetime.strptime(value, "%Y%m%d").replace(tzinfo=timezone.utc)
        return dt.timestamp(), True
    fmt = "%Y%m%dT%H%M%SZ" if value.endswith("Z") else "%Y%m%dT%H%M%S"
    dt = datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
    return dt.timestamp(), False


def _parse_duration(value: str) -> int:
    match = _DURATION.match(value.strip())
    if not match:
        return 0
    weeks, days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return ((weeks * 7 + days) * 86400) + hours * 3600 + minutes * 60 + seconds


def _line(line: str) -> tuple[str, dict[str, str], str]:
    """Split ``NAME;PARAM=..:VALUE`` into name, params and value."""
    head, _, value = line.partition(":")
    parts = head.split(";")
    name = parts[0].upper()
    params = {}
    for part in parts[1:]:
        key, _, val = part.partition("=")
        params[key.upper()] = val.strip('"')
    return name, params, value


def parse_ics(path: str | Path) -> list[CalendarEvent]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    events: list[CalendarEvent] = []
    current: dict | None = None
    for raw in _unfold(text):
        if raw.upper() == "BEGIN:VEVENT":
            current = {"attendees": 0, "recurring": False, "all_day": False}
            continue
        if raw.upper() == "END:VEVENT":
            if current and "start" in current:
                start = current["start"]
                end = current.get("end", start)
                events.append(
                    CalendarEvent(
                        summary=current.get("summary", ""),
                        start=start,
                        end=end,
                        attendees=max(0, current["attendees"]),
                        recurring=current["recurring"],
                        all_day=current["all_day"],
                    )
                )
            current = None
            continue
        if current is None:
            continue
        name, params, value = _line(raw)
        if name == "SUMMARY":
            current["summary"] = _unescape(value)
        elif name == "DTSTART":
            start, all_day = _parse_dt(value)
            current["start"] = start
            current["all_day"] = all_day
        elif name == "DTEND":
            end, _ = _parse_dt(value)
            current["end"] = end
        elif name == "DURATION":
            current["duration"] = _parse_duration(value)
        elif name == "ATTENDEE":
            current["attendees"] = current.get("attendees", 0) + 1
        elif name == "RRULE":
            current["recurring"] = True
        if "duration" in current and "start" in current and "end" not in current:
            current["end"] = current["start"] + current["duration"]
    return events


def audit_ics(path: str | Path, hourly: float = 300.0, days: float = 30.0, now: float | None = None) -> dict:
    """The same cost model as :func:`quietorg.audit.audit`, applied to an .ics export."""
    import time

    now = time.time() if now is None else now
    since = now - days * 86400.0
    events = [e for e in parse_ics(path) if since <= e.start <= now]
    timed = [e for e in events if not e.all_day]
    skipped_all_day = len(events) - len(timed)
    cost = sum(max(1, e.attendees) * (e.minutes / 60.0) * hourly for e in timed)
    recurring = [e for e in timed if e.recurring]
    report_like = [e for e in timed if REPORT_ONLY.search(e.summary or "")]
    report_cost = sum(max(1, e.attendees) * (e.minutes / 60.0) * hourly for e in report_like)
    attendee_minutes = sum(max(1, e.attendees) * e.minutes for e in timed)
    return {
        "source": str(path),
        "window_days": days,
        "hourly_rate": hourly,
        "currency": "CNY",
        "meetings": len(timed),
        "skipped_all_day": skipped_all_day,
        "attendee_hours": round(attendee_minutes / 60.0, 2),
        "meeting_cost": round(cost, 2),
        "recurring_meetings": len(recurring),
        "recurring_cost": round(sum(max(1, e.attendees) * (e.minutes / 60.0) * hourly for e in recurring), 2),
        "report_like_meetings": len(report_like),
        "report_like_cost": round(report_cost, 2),
    }


def render_ics_audit(report: dict) -> str:
    lines = [
        f"日历基线审计（最近 {report['window_days']:.0f} 天，时薪 {report['hourly_rate']:.0f}）",
        f"  来源              {report['source']}",
        f"  会议数            {report['meetings']}（另有 {report['skipped_all_day']} 个全天事件未计）",
        f"  参会人时          {report['attendee_hours']:.1f} 小时",
        f"  会议成本          {report['meeting_cost']:.0f}",
        f"  例行会议          {report['recurring_meetings']} 个，成本 {report['recurring_cost']:.0f}",
        f"  汇报/同步类会议   {report['report_like_meetings']} 个，可被 digest 替代 {report['report_like_cost']:.0f}",
    ]
    return "\n".join(lines)
