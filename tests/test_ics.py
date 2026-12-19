import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from quietorg.ics import audit_ics, parse_ics, render_ics_audit

FIXTURE = Path(__file__).parent / "fixtures" / "sample.ics"
NOW = datetime(2026, 12, 19, tzinfo=timezone.utc).timestamp()


class IcsParseTests(unittest.TestCase):
    def test_parses_core_fields(self):
        events = {e.summary: e for e in parse_ics(FIXTURE)}
        standup = events["每日站会"]
        self.assertEqual(standup.minutes, 15)
        self.assertEqual(standup.attendees, 3)
        self.assertTrue(standup.recurring)
        self.assertFalse(standup.all_day)

    def test_duration_is_used_when_dtend_is_absent(self):
        events = {e.summary: e for e in parse_ics(FIXTURE)}
        self.assertEqual(events["写周报"].minutes, 30)
        self.assertEqual(events["1:1 对齐"].minutes, 45)

    def test_all_day_events_are_flagged(self):
        events = {e.summary: e for e in parse_ics(FIXTURE)}
        self.assertTrue(events["季度规划（全天）"].all_day)

    def test_folded_lines_are_joined(self):
        import tempfile

        raw = (
            "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nSUMMARY:很长的标题\r\n 继续\r\n"
            "DTSTART:20261218T090000Z\r\nDTEND:20261218T093000Z\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".ics", delete=False, encoding="utf-8") as fh:
            fh.write(raw)
            path = fh.name
        try:
            self.assertEqual(parse_ics(path)[0].summary, "很长的标题继续")
        finally:
            Path(path).unlink(missing_ok=True)


class IcsAuditTests(unittest.TestCase):
    def test_baseline_costs_timed_events_in_the_window(self):
        report = audit_ics(FIXTURE, hourly=300.0, days=30.0, now=NOW)
        # 站会 3*0.25h + 架构评审 4*1h + 周报 2*0.5h + 1:1 2*0.75h = 6.5h * 300
        self.assertEqual(report["meetings"], 4)
        self.assertEqual(report["skipped_all_day"], 1)
        self.assertAlmostEqual(report["attendee_hours"], 7.25)
        self.assertAlmostEqual(report["meeting_cost"], 2175.0)

    def test_recurring_and_report_like_are_split_out(self):
        report = audit_ics(FIXTURE, hourly=300.0, days=30.0, now=NOW)
        # 每日站会 + 写周报 + 1:1 对齐 all match the status/report pattern
        self.assertEqual(report["recurring_meetings"], 1)
        self.assertAlmostEqual(report["recurring_cost"], 225.0)
        self.assertEqual(report["report_like_meetings"], 3)
        self.assertAlmostEqual(report["report_like_cost"], 225.0 + 300.0 + 450.0)

    def test_events_outside_the_window_are_ignored(self):
        report = audit_ics(FIXTURE, hourly=300.0, days=2.0, now=NOW)
        # only the 12-18 and 12-17 events fall inside the last two days
        self.assertEqual(report["meetings"], 2)

    def test_render_lists_the_numbers(self):
        text = render_ics_audit(audit_ics(FIXTURE, hourly=300.0, days=30.0, now=NOW))
        self.assertIn("日历基线审计", text)
        self.assertIn("2175", text)


if __name__ == "__main__":
    unittest.main()
