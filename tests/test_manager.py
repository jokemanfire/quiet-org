import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from quietorg.cli import main
from quietorg.manager import render_report, run_cycle
from quietorg.rules import (
    DAY,
    add_work,
    create_objective,
    create_proposal,
    request_meeting,
)
from quietorg.store import Org

NOW = 1_800_000_000.0


def populated(org):
    # a proposal whose deadline passed with no objection -> silence accepts
    create_proposal(org, "换成摘要", "每天异步读 digest 代替站会", "alice", days=1, now=NOW - 2 * DAY)
    # an objected, still open? needs a human after decide_due
    p = create_proposal(org, "取消评审", "所有 PR 直接合并", "bob", days=1, now=NOW - 2 * DAY)
    from quietorg.rules import object_to

    object_to(org, p.id, "线上事故会变多", "carol")
    # recurring meeting already expired
    request_meeting(org, "每日站会", "今天谁被阻塞", "阻塞清单", ["a", "b"], recurring=True, now=NOW - 40 * DAY)
    # overdue work, ungoverned
    add_work(org, "过期任务", "结果变了", "指标", "alice", NOW - DAY, now=NOW - 3 * DAY)
    # linked work, two for bob -> at WIP limit
    objective = create_objective(org, "降低沟通成本", "异步 digest", "会议成本 -40%", "ceo", weeks=1, now=NOW - 10 * DAY)
    add_work(org, "搭流水线", "摘要自动发", "每天 9 点", "bob", NOW + DAY, now=NOW, objective_id=objective.id)
    add_work(org, "写模板", "模板可用", "有人用", "bob", NOW + DAY, now=NOW, objective_id=objective.id)
    return objective


class ManagerCycleTests(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_cycle_does_the_routine_management(self):
        populated(self.org)
        result = run_cycle(self.org, now=NOW)
        kinds = {a["kind"] for a in result["actions"]}
        self.assertIn("accepted_by_silence", kinds)
        self.assertIn("needs_human", kinds)
        self.assertIn("expired_meeting", kinds)
        self.assertIn("overdue_work", kinds)
        self.assertIn("ungoverned_work", kinds)
        self.assertIn("review_due", kinds)
        self.assertIn("at_wip_limit", kinds)
        # the silent proposal really became a decision; the objected one did not
        self.assertTrue(any(p.status == "accepted" for p in self.org.proposals))
        self.assertTrue(any(p.status == "needs_decision" for p in self.org.proposals))
        self.assertEqual(len(self.org.decisions), 1)
        # actions are journaled
        self.assertEqual(len(self.org.journal), len(result["actions"]))

    def test_dry_run_changes_nothing(self):
        populated(self.org)
        before = self.org.to_dict()
        result = run_cycle(self.org, now=NOW, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertTrue(result["actions"])
        self.assertEqual(self.org.to_dict(), before)

    def test_second_cycle_does_not_repeat_settled_work(self):
        populated(self.org)
        run_cycle(self.org, now=NOW)
        settled = {p.id for p in self.org.proposals if p.status == "accepted"}
        second = run_cycle(self.org, now=NOW)
        accepted = {a["target"] for a in second["actions"] if a["kind"] == "accepted_by_silence"}
        self.assertEqual(accepted, set())
        self.assertEqual(self.org.decisions[0].proposal_id in settled, True)

    def test_manager_never_rewrites_people_or_deadlines(self):
        populated(self.org)
        snapshot = {
            w.id: (w.owner, w.deadline, w.title)
            for w in self.org.work_items
        }
        run_cycle(self.org, now=NOW)
        again = {w.id: (w.owner, w.deadline, w.title) for w in self.org.work_items}
        self.assertEqual(snapshot, again)
        self.assertFalse(any("score" in a["kind"] or "rank" in a["kind"] for a in self.org.journal))

    def test_render_report_lists_actions(self):
        populated(self.org)
        text = render_report(run_cycle(self.org, now=NOW, dry_run=True))
        self.assertIn("演练", text)
        self.assertIn("needs_human", text)


class ManageCliTests(unittest.TestCase):
    def test_cli_manage_dry_run_and_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            org_path = str(Path(tmp) / "org.json")
            out = io.StringIO()
            with redirect_stdout(out):
                main(["--org", org_path, "init"])
            org = Org.load(org_path)
            create_proposal(org, "换成摘要", "每天异步读 digest 代替站会", "alice", days=1, now=1700000000.0 - 2 * DAY)
            org.save()
            before = Org.load(org_path).to_dict()
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["--org", org_path, "manage", "--dry-run", "--json"])
            self.assertEqual(code, 0)
            result = json.loads(out.getvalue())
            self.assertTrue(result["dry_run"])
            self.assertEqual(Org.load(org_path).to_dict(), before)

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["--org", org_path, "manage"]), 0)
            self.assertIn("AI 管理者执行报告", out.getvalue())
            self.assertNotEqual(Org.load(org_path).to_dict(), before)


if __name__ == "__main__":
    unittest.main()
