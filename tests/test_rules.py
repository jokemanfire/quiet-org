import time
import unittest

from quietorg.model import new_id  # noqa: F401 - import ensures package is importable
from quietorg.rules import (
    DAY,
    RuleError,
    add_work,
    approve,
    complete_meeting,
    create_proposal,
    decide_due,
    object_to,
    request_meeting,
    resolve_objected,
    sweep_meetings,
)
from quietorg.store import Org

NOW = 1_800_000_000.0


class ProposalRules(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_silence_accepts_after_the_deadline(self):
        p = create_proposal(self.org, "换成异步摘要", "每天的站会改成读 digest", "alice", days=3, now=NOW)
        self.assertEqual(decide_due(self.org, NOW + 1 * DAY), [])
        decisions = decide_due(self.org, NOW + 4 * DAY)
        self.assertEqual(len(decisions), 1)
        self.assertIn("lazy consensus", decisions[0].rationale)
        self.assertEqual(self.org.proposal(p.id).status, "accepted")
        self.assertEqual(self.org.proposal(p.id).decision_id, decisions[0].id)

    def test_objection_escalates_to_a_human(self):
        p = create_proposal(self.org, "取消代码评审", "直接把 PR 合到 main", days=2, now=NOW)
        object_to(self.org, p.id, "线上事故会变多", "bob")
        self.assertEqual(decide_due(self.org, NOW + 3 * DAY), [])
        self.assertEqual(self.org.proposal(p.id).status, "needs_decision")
        self.assertEqual(self.org.decisions, [])

    def test_a_human_resolves_an_objected_proposal(self):
        p = create_proposal(self.org, "取消代码评审", "直接把 PR 合到 main", days=2, now=NOW)
        object_to(self.org, p.id, "线上事故会变多", "bob")
        decide_due(self.org, NOW + 3 * DAY)
        resolve_objected(self.org, p.id, "cto", accept=False, note="评审保留，但只评审关键改动", now=NOW + 4 * DAY)
        self.assertEqual(self.org.proposal(p.id).status, "rejected")
        self.assertEqual(len(self.org.decisions), 1)
        with self.assertRaises(RuleError):
            resolve_objected(self.org, p.id, "cto", accept=True, note="again")

    def test_approval_does_not_shorten_the_clock(self):
        p = create_proposal(self.org, "换发布节奏", "每周二、四两次发布", days=7, now=NOW)
        approve(self.org, p.id, "alice")
        self.assertEqual(decide_due(self.org, NOW + 2 * DAY), [])

    def test_proposal_needs_substance_and_a_short_deadline(self):
        with self.assertRaises(RuleError):
            create_proposal(self.org, "x", "太短", days=1, now=NOW)
        with self.assertRaises(RuleError):
            create_proposal(self.org, "标题够长", "摘要内容也足够长", days=30, now=NOW)


class MeetingRules(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_a_meeting_without_a_decision_or_artifact_is_refused(self):
        with self.assertRaises(RuleError):
            request_meeting(self.org, "每周对齐", "", "", ["a", "b"], now=NOW)
        with self.assertRaises(RuleError):
            request_meeting(self.org, "每周对齐", "决定发布范围", "", ["a", "b"], now=NOW)
        with self.assertRaises(RuleError):
            request_meeting(self.org, "每周对齐", "决定发布范围", "发布清单", [], now=NOW)

    def test_recurring_meetings_expire_unless_renewed(self):
        m = request_meeting(self.org, "每日站会", "今天谁被阻塞", "阻塞清单", ["a", "b"], recurring=True, now=NOW)
        self.assertEqual(sweep_meetings(self.org, NOW + 1 * DAY), [])
        swept = sweep_meetings(self.org, NOW + 40 * DAY)
        self.assertEqual([x.id for x in swept], [m.id])
        self.assertEqual(self.org.meeting(m.id).status, "expired")

    def test_one_off_meetings_do_not_expire(self):
        request_meeting(self.org, "事故复盘", "定出改进项", "改进清单", ["a", "b"], now=NOW)
        self.assertEqual(sweep_meetings(self.org, NOW + 400 * DAY), [])

    def test_completing_records_what_was_produced(self):
        m = request_meeting(self.org, "选数据库", "选主库", "选型记录", ["a", "b"], now=NOW)
        complete_meeting(self.org, m.id, "选择 Postgres 16", now=NOW + 10)
        self.assertEqual(self.org.meeting(m.id).status, "held")
        self.assertEqual(self.org.meeting(m.id).produced, "选择 Postgres 16")


class WorkRules(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_work_needs_an_outcome_and_a_metric(self):
        with self.assertRaises(RuleError):
            add_work(self.org, "优化性能", "", "P95 < 2s", "alice", NOW + DAY, now=NOW)
        with self.assertRaises(RuleError):
            add_work(self.org, "优化性能", "登录快了", "", "alice", NOW + DAY, now=NOW)

    def test_report_only_work_must_serve_a_decision(self):
        with self.assertRaises(RuleError):
            add_work(self.org, "写周报", "大家看到进展", "没人问", "alice", NOW + DAY, now=NOW)
        p = create_proposal(self.org, "周报是否保留", "决定要不要继续写周报", days=1, now=NOW)
        decision = decide_due(self.org, NOW + 2 * DAY)[0]
        item = add_work(self.org, "写周报", "大家看到进展", "没人问", "alice", NOW + DAY, decision_id=decision.id, now=NOW)
        self.assertEqual(item.decision_id, decision.id)

    def test_wip_limit_blocks_parallel_busywork(self):
        add_work(self.org, "修登录超时", "登录变快", "P95 < 2s", "alice", NOW + DAY, now=NOW)
        add_work(self.org, "修缓存命中", "命中率上升", "hit > 0.9", "alice", NOW + DAY, now=NOW)
        with self.assertRaises(RuleError) as ctx:
            add_work(self.org, "第三个活", "又一个结果", "指标", "alice", NOW + DAY, now=NOW)
        self.assertIn("limit", str(ctx.exception))
        # another owner is unaffected
        add_work(self.org, "第三个活", "又一个结果", "指标", "bob", NOW + DAY, now=NOW)

    def test_deadline_must_be_in_the_future(self):
        with self.assertRaises(RuleError):
            add_work(self.org, "过期任务", "结果", "指标", "alice", NOW - 1, now=NOW)


if __name__ == "__main__":
    unittest.main()
