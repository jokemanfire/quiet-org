import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from quietorg.audit import audit
from quietorg.cli import main
from quietorg.digest import build_digest
from quietorg.rules import (
    DAY,
    RuleError,
    add_work,
    create_objective,
    due_objectives,
    review_objective,
)
from quietorg.store import Org

NOW = 1_800_000_000.0


class ObjectiveRules(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_objective_needs_hypothesis_metric_owner_and_a_bounded_horizon(self):
        with self.assertRaises(RuleError):
            create_objective(self.org, "成为第一", "", "市占率", "ceo", now=NOW)
        with self.assertRaises(RuleError):
            create_objective(self.org, "成为第一", "靠价格战", "", "ceo", now=NOW)
        with self.assertRaises(RuleError):
            create_objective(self.org, "成为第一", "靠价格战", "市占率 30%", "", now=NOW)
        with self.assertRaises(RuleError):
            create_objective(self.org, "成为第一", "靠价格战", "市占率 30%", "ceo", weeks=52, now=NOW)

    def test_review_writes_a_decision(self):
        o = create_objective(self.org, "降低沟通成本", "用异步 digest 替代例会", "会议成本月降 40%", "ceo", weeks=8, now=NOW)
        self.assertEqual(due_objectives(self.org, NOW + 7 * DAY), [])
        self.assertEqual([x.id for x in due_objectives(self.org, NOW + 60 * DAY)], [o.id])
        review_objective(self.org, o.id, "continue", "数据看起来有希望，再给 4 周", "ceo", weeks=4, now=NOW + 60 * DAY)
        self.assertEqual(self.org.objective(o.id).status, "active")
        self.assertEqual(len(self.org.decisions), 1)
        self.assertIn("战略复盘", self.org.decisions[0].title)
        self.assertGreater(self.org.objective(o.id).review_at, NOW + 60 * DAY)

    def test_abandoned_and_achieved_are_final(self):
        o = create_objective(self.org, "降低沟通成本", "用异步 digest", "会议成本月降 40%", "ceo", now=NOW)
        review_objective(self.org, o.id, "abandoned", "会议成本没降，反而多了 digest 没人看", "ceo", now=NOW + 90 * DAY)
        self.assertEqual(self.org.objective(o.id).status, "abandoned")
        with self.assertRaises(RuleError):
            review_objective(self.org, o.id, "continue", "再试一次", "ceo", now=NOW + 91 * DAY)

    def test_work_can_link_to_an_objective(self):
        o = create_objective(self.org, "降低沟通成本", "异步 digest", "会议成本月降 40%", "ceo", now=NOW)
        item = add_work(self.org, "搭 digest 流水线", "站会消失", "会议成本 -40%", "alice", NOW + DAY, now=NOW, objective_id=o.id)
        self.assertEqual(item.objective_id, o.id)
        with self.assertRaises(KeyError):
            add_work(self.org, "野活", "结果出现了", "指标", "bob", NOW + DAY, now=NOW, objective_id="o-nope")


class ObjectiveHierarchy(unittest.TestCase):
    def setUp(self):
        self.org = Org()

    def test_child_links_to_its_parent_and_is_indented(self):
        root = create_objective(self.org, "降低沟通成本", "异步 digest", "会议成本 -40%", "ceo", now=NOW)
        child = create_objective(self.org, "减少例会", "砍掉无决策的会", "例会数 -50%", "vp", now=NOW, parent_id=root.id)
        self.assertEqual(child.parent_id, root.id)
        text = build_digest(self.org, now=NOW)
        self.assertIn("降低沟通成本", text)
        self.assertIn("  - [" + child.id + "]", text)

    def test_hierarchy_is_bounded_and_parents_must_be_active(self):
        root = create_objective(self.org, "一层", "假设成立", "指标", "ceo", now=NOW)
        two = create_objective(self.org, "二层", "假设成立", "指标", "vp", now=NOW, parent_id=root.id)
        three = create_objective(self.org, "三层", "假设成立", "指标", "lead", now=NOW, parent_id=two.id)
        with self.assertRaises(RuleError):
            create_objective(self.org, "四层", "假设成立", "指标", "ic", now=NOW, parent_id=three.id)
        with self.assertRaises(KeyError):
            create_objective(self.org, "野孩子", "假设成立", "指标", "ic", now=NOW, parent_id="o-nope")
        review_objective(self.org, root.id, "abandoned", "方向错了", "ceo", now=NOW + 1)
        with self.assertRaises(RuleError):
            create_objective(self.org, "挂到一个放弃的目标", "假设成立", "指标", "vp", now=NOW + 2, parent_id=root.id)

    def test_cli_accepts_parent_and_prints_a_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            org_path = str(Path(tmp) / "org.json")
            out = io.StringIO()
            with redirect_stdout(out):
                main(["--org", org_path, "init"])
                main(["--org", org_path, "objective", "add", "降低沟通成本", "--hypothesis", "异步 digest",
                      "--metric", "会议成本 -40%", "--owner", "ceo"])
                root_id = Org.load(org_path).objectives[0].id
                main(["--org", org_path, "objective", "add", "减少例会", "--hypothesis", "砍掉无决策的会",
                      "--metric", "例会数 -50%", "--owner", "vp", "--parent", root_id])
                main(["--org", org_path, "strategy"])
            text = out.getvalue()
            self.assertIn("  [o-", text)
            self.assertIn("减少例会", text)


class StrategySurface(unittest.TestCase):
    def setUp(self):
        self.org = Org()
        self.o = create_objective(self.org, "降低沟通成本", "异步 digest", "会议成本月降 40%", "ceo", weeks=4, now=NOW)
        add_work(self.org, "搭 digest 流水线", "站会消失", "会议成本 -40%", "alice", NOW + DAY, now=NOW, objective_id=self.o.id)
        add_work(self.org, "没挂目标的活", "做点什么", "有个数", "bob", NOW + DAY, now=NOW)

    def test_audit_reports_ungoverned_work_and_due_objectives(self):
        report = audit(self.org, now=NOW + 1 * DAY)
        self.assertEqual(report["active_objectives"], 1)
        self.assertEqual(report["work_without_objective"], 1)
        self.assertEqual(report["objectives_due_review"], 0)
        later = audit(self.org, now=NOW + 40 * DAY)
        self.assertEqual(later["objectives_due_review"], 1)

    def test_digest_shows_objectives_and_unlinked_work(self):
        text = build_digest(self.org, now=NOW)
        self.assertIn("战略目标", text)
        self.assertIn("降低沟通成本", text)
        self.assertIn("未挂到任何战略目标的工作", text)
        self.assertIn("没挂目标的活", text)

    def test_cli_adds_reviews_and_prints_strategy(self):
        with tempfile.TemporaryDirectory() as tmp:
            org_path = str(Path(tmp) / "org.json")
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["--org", org_path, "init"]), 0)
                self.assertEqual(
                    main(["--org", org_path, "objective", "add", "降低沟通成本", "--hypothesis", "异步 digest",
                          "--metric", "会议成本月降 40%", "--owner", "ceo", "--weeks", "4"]),
                    0,
                )
                self.assertEqual(
                    main(["--org", org_path, "work", "add", "搭 digest 流水线", "--outcome", "站会消失",
                          "--metric", "会议成本 -40%", "--owner", "alice", "--days", "2"]),
                    0,
                )
                self.assertEqual(main(["--org", org_path, "strategy"]), 0)
                self.assertEqual(main(["--org", org_path, "work", "list"]), 0)
            text = out.getvalue()
            self.assertIn("降低沟通成本", text)
            self.assertIn("未挂到任何目标的工作", text)

            org = Org.load(org_path)
            objective = org.objectives[0]
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["--org", org_path, "objective", "review", objective.id, "--outcome", "continue",
                             "--note", "还在看数据", "--owner", "ceo", "--weeks", "4"])
            self.assertEqual(code, 0)
            self.assertEqual(len(Org.load(org_path).decisions), 1)

    def test_cli_objective_missing_metric_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            org_path = str(Path(tmp) / "org.json")
            with redirect_stdout(io.StringIO()):
                main(["--org", org_path, "init"])
            err = io.StringIO()
            with redirect_stderr(err):
                code = main(["--org", org_path, "objective", "add", "成为第一", "--hypothesis", "靠价格", "--metric", "", "--owner", "ceo"])
            self.assertEqual(code, 2)
            self.assertIn("metric", err.getvalue())


if __name__ == "__main__":
    unittest.main()
