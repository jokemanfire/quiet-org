"""Registers: proposals, meetings, work items and decisions.

Everything is plain dataclasses over JSON so a company's operating record is
one diffable file, not a SaaS database.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import asdict, dataclass, field
from typing import Any

PROPOSAL_STATUSES = ("open", "accepted", "rejected", "withdrawn", "needs_decision")
WORK_STATUSES = ("open", "doing", "done", "dropped")
MEETING_STATUSES = ("scheduled", "held", "cancelled", "expired")


def new_id(prefix: str, seed: str) -> str:
    digest = hashlib.sha1(f"{prefix}:{seed}:{time.time_ns()}".encode()).hexdigest()[:6]
    return f"{prefix}-{digest}"


def _from_dict(cls, data: dict[str, Any]):
    names = {f.name for f in cls.__dataclass_fields__.values()}
    return cls(**{k: v for k, v in data.items() if k in names})


@dataclass
class Proposal:
    """An async request for a decision.

    Lazy consensus: if nobody objects before ``deadline`` it is accepted; an
    objection must name a reason and escalates to a human decision owner.
    """

    id: str
    title: str
    summary: str
    author: str = "someone"
    created_at: float = 0.0
    deadline: float = 0.0
    status: str = "open"
    objections: list[dict[str, str]] = field(default_factory=list)
    approvals: list[str] = field(default_factory=list)
    decision_id: str | None = None
    decided_at: float | None = None

    to_dict = asdict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Proposal":
        return _from_dict(cls, data)


@dataclass
class Meeting:
    """A meeting request. Both ``decision`` and ``artifact`` are mandatory."""

    id: str
    title: str
    decision: str
    artifact: str
    attendees: list[str] = field(default_factory=list)
    minutes: int = 30
    recurring: bool = False
    created_at: float = 0.0
    expires_at: float | None = None
    status: str = "scheduled"
    held_at: float | None = None
    produced: str | None = None

    to_dict = asdict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Meeting":
        return _from_dict(cls, data)


@dataclass
class WorkItem:
    """Work must name the outcome it produces and how success is checked."""

    id: str
    title: str
    outcome: str
    metric: str
    owner: str
    deadline: float
    status: str = "open"
    decision_id: str | None = None
    objective_id: str | None = None
    created_at: float = 0.0

    to_dict = asdict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkItem":
        return _from_dict(cls, data)


@dataclass
class Objective:
    """A strategy item that can be falsified.

    It must say what changes (hypothesis), how we will know (metric), who
    owns it, and when it gets reviewed -- a goal without a review date is a
    wish, not a strategy.
    """

    id: str
    title: str
    hypothesis: str
    metric: str
    owner: str
    created_at: float = 0.0
    review_at: float = 0.0
    status: str = "active"  # active | achieved | abandoned
    parent_id: str | None = None
    review_decision_id: str | None = None

    to_dict = asdict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Objective":
        return _from_dict(cls, data)


@dataclass
class Decision:
    id: str
    title: str
    rationale: str
    owner: str
    decided_at: float = 0.0
    proposal_id: str | None = None

    to_dict = asdict

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Decision":
        return _from_dict(cls, data)
