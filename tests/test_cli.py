import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from quietorg.cli import main


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.org = str(Path(self.tmp.name) / "org.json")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["--org", self.org, *args])
        return code, out.getvalue(), err.getvalue()

    def test_init_and_propose_flow(self):
        self.assertEqual(self.run_cli("init")[0], 0)
        code, out, _ = self.run_cli("propose", "把站会换成摘要", "--summary", "改成异步读 digest", "--days", "3")
        self.assertEqual(code, 0)
        self.assertIn("silence accepts", out)
        code, out, _ = self.run_cli("digest")
        self.assertEqual(code, 0)
        self.assertIn("把站会换成摘要", out)

    def test_init_refuses_to_overwrite(self):
        self.run_cli("init")
        code, _, err = self.run_cli("init")
        self.assertEqual(code, 1)
        self.assertIn("already exists", err)

    def test_rule_violations_exit_2_with_a_reason(self):
        self.run_cli("init")
        code, _, err = self.run_cli(
            "meeting", "request", "每周对齐", "--decision", "同步", "--artifact", "",
            "--attendees", "a,b",
        )
        self.assertEqual(code, 2)
        self.assertIn("artifact", err)
        code, _, err = self.run_cli(
            "work", "add", "写周报", "--outcome", "大家看到", "--metric", "没人问", "--owner", "alice"
        )
        self.assertEqual(code, 2)
        self.assertIn("report", err)

    def test_missing_org_file_exits_2(self):
        code, _, err = self.run_cli("digest")
        self.assertEqual(code, 2)
        self.assertIn("qo init", err)

    def test_meeting_request_and_audit_json(self):
        self.run_cli("init")
        code, out, _ = self.run_cli(
            "meeting", "request", "每日站会", "--decision", "今天谁被阻塞", "--artifact", "阻塞清单",
            "--attendees", "a,b,c", "--minutes", "15", "--recurring",
        )
        self.assertEqual(code, 0)
        self.assertIn("15min x 3", out)
        code, out, _ = self.run_cli("audit", "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(report["report_like_meetings"], 1)
        self.assertAlmostEqual(report["meeting_cost"], 225.0)

    def test_work_wip_limit_via_cli(self):
        self.run_cli("init")
        for title, metric in (("修登录", "P95 < 2s"), ("修缓存", "hit > 0.9")):
            self.assertEqual(self.run_cli("work", "add", title, "--outcome", "结果变了", "--metric", metric, "--owner", "alice")[0], 0)
        code, _, err = self.run_cli("work", "add", "第三个", "--outcome", "结果变了", "--metric", "指标", "--owner", "alice")
        self.assertEqual(code, 2)
        self.assertIn("limit", err)

    def test_audit_ics_prices_a_calendar_export(self):
        fixture = str(Path(__file__).parent / "fixtures" / "sample.ics")
        code, out, _ = self.run_cli("audit", "--ics", fixture, "--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(report["meetings"], 4)
        self.assertGreater(report["meeting_cost"], 0)

    def test_digest_ai_without_model_config_exits_2(self):
        self.run_cli("init")
        env = {k: v for k, v in os.environ.items() if not k.startswith("QO_LLM_")}
        saved = os.environ.copy()
        try:
            os.environ.clear()
            os.environ.update(env)
            code, _, err = self.run_cli("digest", "--ai")
            self.assertEqual(code, 2)
            self.assertIn("QO_LLM_BASE_URL", err)
        finally:
            os.environ.clear()
            os.environ.update(saved)


if __name__ == "__main__":
    unittest.main()
