"""The AI manager: it runs the process, never judges the people.

A cycle does the management nobody should have to do by hand:

* close proposals whose deadline passed (silence accepts, objections escalate);
* expire recurring meetings and flag overdue work to their owner;
* nudge work that serves no objective and owners at the WIP limit;
* ask for a review when an objective's review date arrives.

What it does not do: score people, rank them, change an owner, extend a
deadline, or make a personnel decision. Every action is written to the journal
with its reason and can be overridden by a human (`qo manage --dry-run` shows
what it would do without touching the record).
"""

from __future__ import annotations

import copy
import time
from typing import Any

from .audit import audit
from .rules import (
    WIP_LIMIT,
    decide_due,
    due_objectives,
    sweep_meetings,
)


def run_cycle(org, now: float | None = None, dry_run: bool = False) -> dict[str, Any]:
    """One manager pass. Returns the actions taken (or proposed in dry-run)."""
    now = time.time() if now is None else now
    target = copy.deepcopy(org) if dry_run else org
    actions: list[dict[str, Any]] = []

    def note(kind: str, target_id: str | None, owner: str | None, message: str) -> None:
        actions.append(
            {"kind": kind, "target": target_id, "owner": owner, "message": message, "at": now}
        )

    # 1. deadlines and expiries that the rules already define
    decisions = decide_due(target, now)
    for decision in decisions:
        note("accepted_by_silence", decision.proposal_id, decision.owner,
             f"提案到期无反对，按沉默通过：{decision.title}")
    for proposal in target.proposals:
        if proposal.status == "needs_decision":
            note("needs_human", proposal.id, None,
                 f"{len(proposal.objections)} 条反对待人类裁决：{proposal.title}")
    for meeting in sweep_meetings(target, now):
        note("expired_meeting", meeting.id, None, f"例行会议到期未续，自动失效：{meeting.title}")

    # 2. follow-ups: the manager reminds, it does not punish
    for item in target.work_items:
        if item.status not in ("open", "doing"):
            continue
        if item.objective_id is None:
            note("ungoverned_work", item.id, item.owner,
                 f"本工作没有挂到任何战略目标：{item.title}（挂个目标，或者砍掉）")
        if item.deadline < now:
            note("overdue_work", item.id, item.owner, f"已过期：{item.title}")
    for objective in due_objectives(target, now):
        note("review_due", objective.id, objective.owner,
             f"目标到期需要复盘（continue / achieved / abandoned）：{objective.title}")

    # 3. capacity signal only — never an assignment or a penalty
    load: dict[str, int] = {}
    for item in target.work_items:
        if item.status in ("open", "doing"):
            load[item.owner] = load.get(item.owner, 0) + 1
    for owner, count in sorted(load.items()):
        if count >= WIP_LIMIT:
            note("at_wip_limit", None, owner, f"{owner} 已有 {count} 个进行中的工作项（上限 {WIP_LIMIT}）")

    report = audit(target, now=now)
    result = {
        "at": now,
        "dry_run": dry_run,
        "actions": actions,
        "counts": {
            "accepted_by_silence": sum(1 for a in actions if a["kind"] == "accepted_by_silence"),
            "needs_human": sum(1 for a in actions if a["kind"] == "needs_human"),
            "expired_meeting": sum(1 for a in actions if a["kind"] == "expired_meeting"),
            "overdue_work": sum(1 for a in actions if a["kind"] == "overdue_work"),
            "review_due": sum(1 for a in actions if a["kind"] == "review_due"),
            "ungoverned_work": sum(1 for a in actions if a["kind"] == "ungoverned_work"),
            "at_wip_limit": sum(1 for a in actions if a["kind"] == "at_wip_limit"),
        },
        "audit": report,
    }
    if not dry_run:
        target.journal.extend(actions)
        target.journal = target.journal[-2000:]
    return result


def render_report(result: dict[str, Any]) -> str:
    lines = [
        f"AI 管理者执行报告（{'演练，不写入' if result['dry_run'] else '已执行'}）",
    ]
    if not result["actions"]:
        lines.append("  没有需要处理的事项")
    for action in result["actions"]:
        who = f" @{action['owner']}" if action["owner"] else ""
        lines.append(f"  [{action['kind']}]{who} {action['message']}")
    return "\n".join(lines)
