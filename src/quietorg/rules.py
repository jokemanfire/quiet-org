"""The four rules that keep management from turning into busywork.

1. No meeting without a decision and an artifact it must produce.
2. No work without an outcome and a way to check it; report-only tasks must
   point at a decision, otherwise they are not work.
3. A proposal passes by lazy consensus unless someone objects with a reason
   before its deadline -- silence is consent, objections are not vetoes but
   escalations.
4. Recurring meetings expire unless renewed.

Each function raises :class:`RuleError` with a message a human can act on.
"""

from __future__ import annotations

import re
import time
from typing import Iterable

from .model import Decision, Meeting, Proposal, WorkItem, new_id

DAY = 86400.0
PROPOSAL_DEFAULT_DAYS = 3
PROPOSAL_MAX_DAYS = 14
RECURRING_MEETING_DAYS = 28
WIP_LIMIT = 2

#: Titles that describe input ("do a report") rather than a change in the world.
REPORT_ONLY = re.compile(r"(汇报|报告|PPT|摘要|总结|对齐|同步会|站会|例会|日报|周报|月报|status|report|sync|standup)", re.I)


class RuleError(ValueError):
    """A request that violates one of the company rules."""


def _text(value: str, field: str, minimum: int = 1) -> str:
    text = (value or "").strip()
    if len(text) < minimum:
        raise RuleError(f"{field} is required")
    return text


# -- proposals: lazy consensus -------------------------------------------
def create_proposal(
    org,
    title: str,
    summary: str,
    author: str = "someone",
    days: float = PROPOSAL_DEFAULT_DAYS,
    now: float | None = None,
) -> Proposal:
    now = time.time() if now is None else now
    title = _text(title, "title", 2)
    summary = _text(summary, "summary", 5)
    if days <= 0:
        raise RuleError("days must be positive")
    if days > PROPOSAL_MAX_DAYS:
        raise RuleError(f"a proposal may stay open at most {PROPOSAL_MAX_DAYS} days; shorten it and decide")
    proposal = Proposal(
        id=new_id("p", title),
        title=title,
        summary=summary,
        author=author,
        created_at=now,
        deadline=now + days * DAY,
    )
    org.proposals.append(proposal)
    return proposal


def object_to(org, ident: str, reason: str, by: str = "someone") -> Proposal:
    proposal = org.proposal(ident)
    if proposal.status != "open":
        raise RuleError(f"proposal {ident} is {proposal.status}")
    reason = _text(reason, "objection reason", 2)
    proposal.objections.append({"by": by, "reason": reason})
    return proposal


def approve(org, ident: str, by: str = "someone") -> Proposal:
    proposal = org.proposal(ident)
    if proposal.status != "open":
        raise RuleError(f"proposal {ident} is {proposal.status}")
    if by not in proposal.approvals:
        proposal.approvals.append(by)
    return proposal


def decide_due(org, now: float | None = None) -> list[Decision]:
    """Close proposals whose deadline has passed.

    No objections -> accepted without a meeting. Objections -> ``needs_decision``
    so a named human decides; consensus is cheap, veto-by-absence is not.
    """
    now = time.time() if now is None else now
    created: list[Decision] = []
    for proposal in org.proposals:
        if proposal.status != "open" or proposal.deadline > now:
            continue
        if proposal.objections:
            proposal.status = "needs_decision"
            continue
        decision = Decision(
            id=new_id("d", proposal.id),
            title=proposal.title,
            rationale=f"lazy consensus: no objection in {max(0.0, now - proposal.created_at) / DAY:.1f} days",
            owner=proposal.author,
            decided_at=now,
            proposal_id=proposal.id,
        )
        org.decisions.append(decision)
        proposal.status = "accepted"
        proposal.decided_at = now
        proposal.decision_id = decision.id
        created.append(decision)
    return created


def resolve_objected(org, ident: str, owner: str, accept: bool, note: str = "", now: float | None = None) -> Proposal:
    """A human with authority settles a proposal that drew objections."""
    now = time.time() if now is None else now
    proposal = org.proposal(ident)
    if proposal.status != "needs_decision":
        raise RuleError(f"proposal {ident} is {proposal.status}, not awaiting a decision")
    owner = _text(owner, "decision owner", 2)
    note = _text(note, "decision note", 2)
    decision = Decision(
        id=new_id("d", proposal.id),
        title=proposal.title,
        rationale=note,
        owner=owner,
        decided_at=now,
        proposal_id=proposal.id,
    )
    org.decisions.append(decision)
    proposal.status = "accepted" if accept else "rejected"
    proposal.decided_at = now
    proposal.decision_id = decision.id
    return proposal


# -- meetings ------------------------------------------------------------
def request_meeting(
    org,
    title: str,
    decision: str,
    artifact: str,
    attendees: Iterable[str],
    minutes: int = 30,
    recurring: bool = False,
    now: float | None = None,
) -> Meeting:
    now = time.time() if now is None else now
    title = _text(title, "title", 2)
    decision = _text(decision, "the decision this meeting makes", 2)
    artifact = _text(artifact, "artifact this meeting must produce", 2)
    people = [str(a) for a in attendees]
    if not people:
        raise RuleError("a meeting needs at least one attendee besides the organiser")
    if minutes <= 0 or minutes > 240:
        raise RuleError("meeting minutes must be between 1 and 240")
    meeting = Meeting(
        id=new_id("m", title),
        title=title,
        decision=decision,
        artifact=artifact,
        attendees=people,
        minutes=int(minutes),
        recurring=recurring,
        created_at=now,
        expires_at=now + RECURRING_MEETING_DAYS * DAY if recurring else None,
    )
    org.meetings.append(meeting)
    return meeting


def complete_meeting(org, ident: str, produced: str, now: float | None = None) -> Meeting:
    now = time.time() if now is None else now
    meeting = org.meeting(ident)
    meeting.status = "held"
    meeting.held_at = now
    # Recording an empty production is allowed: the audit needs to see meetings
    # that happened without the artifact they promised.
    meeting.produced = (produced or "").strip()
    return meeting


def sweep_meetings(org, now: float | None = None) -> list[Meeting]:
    """Expire recurring meetings that were not renewed."""
    now = time.time() if now is None else now
    expired: list[Meeting] = []
    for meeting in org.meetings:
        if meeting.status == "scheduled" and meeting.expires_at and meeting.expires_at <= now:
            meeting.status = "expired"
            expired.append(meeting)
    return expired


# -- work items ----------------------------------------------------------
def add_work(
    org,
    title: str,
    outcome: str,
    metric: str,
    owner: str,
    deadline: float,
    decision_id: str | None = None,
    now: float | None = None,
) -> WorkItem:
    now = time.time() if now is None else now
    title = _text(title, "title", 2)
    outcome = _text(outcome, "outcome (what changes in the world)", 3)
    metric = _text(metric, "metric (how we know it worked)", 2)
    owner = _text(owner, "owner", 2)
    if deadline <= now:
        raise RuleError("deadline must be in the future")
    if REPORT_ONLY.search(title) and not decision_id:
        raise RuleError(
            "that title describes a report, not a change: link it to a decision (--decision) or drop it"
        )
    if decision_id is not None:
        org.decision(decision_id)
    active = [w for w in org.work_items if w.owner == owner and w.status in ("open", "doing")]
    if len(active) >= WIP_LIMIT:
        raise RuleError(
            f"{owner} already has {len(active)} open work items (limit {WIP_LIMIT}); finish one before taking another"
        )
    item = WorkItem(
        id=new_id("w", title),
        title=title,
        outcome=outcome,
        metric=metric,
        owner=owner,
        deadline=deadline,
        decision_id=decision_id,
        created_at=now,
    )
    org.work_items.append(item)
    return item
