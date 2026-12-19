import time
import unittest

from quietorg.audit import audit, render_audit
from quietorg.digest import build_digest
from quietorg.rules import add_work, complete_meeting, create_proposal, decide_due, request_meeting
from quietorg.store import Org

NOW = 1_800_000_000.0


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.org = Org()
        # a meeting that produced its artifact
        okay = request_meeting(self.org, "选数据库", "选主库", "选型记录", ["a", "b"], minutes=60, now=NOW - 500)
        complete_meeting(self.org, okay.id, "选 Postgres", now=NOW - 400)
        # a meeting held with no produced artifact
        empty = request_meeting(self.org, "讨论架构", "定架构", "架构图", ["a", "b", "c"], minutes=60, now=NOW - 500)
        complete_meeting(self.org, empty.id, "", now=NOW - 300)
        # status-like recurring meeting
        request_meeting(self.org, "每周站会", "同步进度", "纪要", ["a", "b", "c"], minutes=30, recurring=True, now=NOW - 500)

    def test_audit_computes_cost_and_waste(self):
        report = audit(self.org, hourly=300.0, days=30.0, now=NOW)
        # costs: 2*1h*300 + 3*1h*300 + 3*0.5h*300
        self.assertEqual(report["meetings"], 3)
        self.assertAlmostEqual(report["meeting_cost"], 1950.0)
        self.assertEqual(report["meetings_without_artifact"], 1)
        self.assertAlmostEqual(report["waste_without_artifact"], 900.0)
        self.assertEqual(report["report_like_meetings"], 1)
        self.assertAlmostEqual(report["waste_report_like"], 450.0)
        self.assertAlmostEqual(report["waste_total"], 1350.0)
        self.assertAlmostEqual(report["waste_rate"], round(1350.0 / 1950.0, 4))

    def test_audit_respects_the_window(self):
        report = audit(self.org, hourly=300.0, days=0.00001, now=NOW)
        self.assertEqual(report["meetings"], 0)
        self.assertEqual(report["meeting_cost"], 0)

    def test_render_has_the_numbers(self):
        text = render_audit(audit(self.org, hourly=300.0, days=30.0, now=NOW))
        self.assertIn("无产出会议", text)
        self.assertIn("1350", text)

    def test_audit_counts_decisions_and_work(self):
        p = create_proposal(self.org, "异步提案", "不开会也能决定事情", days=1, now=NOW - 2 * 86400)
        decide_due(self.org, NOW)
        add_work(self.org, "修登录", "登录变快", "P95 < 2s", "alice", NOW - 1, now=NOW - 100)
        report = audit(self.org, now=NOW)
        self.assertEqual(report["decisions"], 1)
        self.assertEqual(report["decided_by_consensus"], 1)
        self.assertEqual(report["overdue_work"], 1)
        self.assertEqual(report["proposals_awaiting_a_human"], 0)


class DigestTests(unittest.TestCase):
    def test_digest_lists_decisions_work_and_meetings(self):
        org = Org()
        create_proposal(org, "异步站会", "用 digest 代替每日站会", days=1, now=NOW - 3 * 86400)
        decide_due(org, NOW - 86400)
        add_work(org, "修登录超时", "登录变快", "P95 < 2s", "alice", NOW + 2 * 86400, now=NOW)
        request_meeting(org, "发布评审", "是否发布", "发布记录", ["a", "b"], now=NOW)
        text = build_digest(org, days=7, now=NOW)
        self.assertIn("异步站会", text)
        self.assertIn("修登录超时", text)
        self.assertIn("发布评审", text)
        self.assertIn("替代一次 30 分钟例会", text)

    def test_digest_marks_overdue_work(self):
        org = Org()
        add_work(org, "过期任务", "应该完成", "指标", "alice", NOW - 100, now=NOW - 200)
        self.assertIn("已过期", build_digest(org, now=NOW))


if __name__ == "__main__":
    unittest.main()
