import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import quietorg.notes as notes_mod
from quietorg.cli import main
from quietorg.llm import LlmNotConfigured
from quietorg.notes import NotesError, apply_draft, draft_from_notes
from quietorg.rules import add_work
from quietorg.store import Org

NOW = 1_800_000_000.0
GOOD = json.dumps(
    {
        "title": "把每日站会换成摘要",
        "rationale": "站会只同步进度，改读 digest，阻塞才开会",
        "owner": "alice",
        "work_items": [
            {"title": "生成 digest 模板", "outcome": "每天 9 点有摘要", "metric": "连续 5 天按时发出", "owner": "alice", "days": 2},
            {"title": "写周报", "outcome": "", "metric": "", "owner": "bob", "days": 1},
        ],
    },
    ensure_ascii=False,
)


class NotesTests(unittest.TestCase):
    def test_draft_keeps_only_items_with_outcome_and_metric(self):
        draft = draft_from_notes("一些会议纪要", complete_fn=lambda prompt: GOOD)
        self.assertEqual(draft["title"], "把每日站会换成摘要")
        self.assertEqual(len(draft["work_items"]), 1)
        self.assertEqual(draft["dropped"], 1)

    def test_fenced_json_is_accepted(self):
        draft = draft_from_notes("notes", complete_fn=lambda prompt: "```json\n" + GOOD + "\n```")
        self.assertEqual(draft["owner"], "alice")

    def test_bad_replies_are_reported(self):
        with self.assertRaises(NotesError):
            draft_from_notes("notes", complete_fn=lambda prompt: "I think we should meet")
        with self.assertRaises(NotesError):
            draft_from_notes("", complete_fn=lambda prompt: GOOD)
        with self.assertRaises(NotesError):
            draft_from_notes("notes", complete_fn=lambda prompt: "[]")

    def test_apply_records_decision_and_rule_checked_work(self):
        org = Org()
        draft = draft_from_notes("notes", complete_fn=lambda prompt: GOOD)
        decision, created, refused = apply_draft(org, draft, now=NOW)
        self.assertEqual(decision.title, "把每日站会换成摘要")
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].decision_id, decision.id)
        self.assertEqual(refused, [])

    def test_apply_refuses_work_over_the_wip_limit(self):
        org = Org()
        draft = draft_from_notes("notes", complete_fn=lambda prompt: GOOD)
        # alice already has two open items, so the drafted one must be refused
        for title in ("活一", "活二"):
            add_work(org, title, "结果变了", "指标", "alice", NOW + 86400, now=NOW)
        decision, created, refused = apply_draft(org, draft, now=NOW)
        self.assertEqual(created, [])
        self.assertEqual(len(refused), 1)
        self.assertIn("limit", refused[0])

    def test_cli_notes_apply_with_fake_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            org_path = str(Path(tmp) / "org.json")
            notes_path = Path(tmp) / "notes.txt"
            notes_path.write_text("今天讨论了站会的问题", encoding="utf-8")
            main(["--org", org_path, "init"])
            saved = notes_mod.complete
            notes_mod.complete = lambda prompt: GOOD
            try:
                out = io.StringIO()
                with redirect_stdout(out):
                    code = main(["--org", org_path, "notes", str(notes_path), "--apply"])
                self.assertEqual(code, 0)
                self.assertIn("recorded decision", out.getvalue())
                digest_out = io.StringIO()
                with redirect_stdout(digest_out):
                    again = main(["--org", org_path, "digest"])
                self.assertEqual(again, 0)
                self.assertIn("把每日站会换成摘要", digest_out.getvalue())
            finally:
                notes_mod.complete = saved

    def test_cli_notes_without_model_config_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes_path = Path(tmp) / "notes.txt"
            notes_path.write_text("notes", encoding="utf-8")
            code = main(["--org", str(Path(tmp) / "org.json"), "notes", str(notes_path)])
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
