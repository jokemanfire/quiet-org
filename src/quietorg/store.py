"""One JSON file holds the operating record: proposals, meetings, work, decisions."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .model import Decision, Meeting, Objective, Proposal, WorkItem

DEFAULT_FILE = "org.json"


class Org:
    """The in-memory view of ``org.json``."""

    def __init__(self, path: Path | None = None, data: dict[str, Any] | None = None):
        self.path = Path(path) if path is not None else None
        data = data or {}
        self.proposals = [Proposal.from_dict(item) for item in data.get("proposals", [])]
        self.meetings = [Meeting.from_dict(item) for item in data.get("meetings", [])]
        self.work_items = [WorkItem.from_dict(item) for item in data.get("work_items", [])]
        self.decisions = [Decision.from_dict(item) for item in data.get("decisions", [])]
        self.objectives = [Objective.from_dict(item) for item in data.get("objectives", [])]
        # Manager journal: what the AI manager did or flagged, newest last.
        self.journal: list[dict] = list(data.get("journal", []))

    # -- lookups ---------------------------------------------------------
    def proposal(self, ident: str) -> Proposal:
        for item in self.proposals:
            if item.id == ident:
                return item
        raise KeyError(f"unknown proposal: {ident}")

    def meeting(self, ident: str) -> Meeting:
        for item in self.meetings:
            if item.id == ident:
                return item
        raise KeyError(f"unknown meeting: {ident}")

    def work(self, ident: str) -> WorkItem:
        for item in self.work_items:
            if item.id == ident:
                return item
        raise KeyError(f"unknown work item: {ident}")

    def objective(self, ident: str) -> Objective:
        for item in self.objectives:
            if item.id == ident:
                return item
        raise KeyError(f"unknown objective: {ident}")

    def decision(self, ident: str) -> Decision:
        for item in self.decisions:
            if item.id == ident:
                return item
        raise KeyError(f"unknown decision: {ident}")

    # -- persistence -----------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "proposals": [p.to_dict() for p in self.proposals],
            "meetings": [m.to_dict() for m in self.meetings],
            "work_items": [w.to_dict() for w in self.work_items],
            "decisions": [d.to_dict() for d in self.decisions],
            "objectives": [o.to_dict() for o in self.objectives],
            "journal": list(self.journal),
        }

    def save(self, path: Path | None = None) -> Path:
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ValueError("no path to save to")
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".org-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self.to_dict(), handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        self.path = target
        return target

    @classmethod
    def load(cls, path: str | Path) -> "Org":
        target = Path(path)
        if not target.is_file():
            raise FileNotFoundError(f"no org file at {target}; run `qo init` first")
        return cls(path=target, data=json.loads(target.read_text(encoding="utf-8")))
