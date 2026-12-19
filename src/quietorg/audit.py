"""Turn the rules into money: what did communication cost, and what was waste."""

from __future__ import annotations

import time

from .model import Meeting
from .rules import DAY, REPORT_ONLY


def _meeting_cost(meeting: Meeting, hourly: float) -> float:
    people = max(1, len(meeting.attendees))
    return people * (meeting.minutes / 60.0) * hourly


def audit(org, hourly: float = 300.0, days: float = 30.0, now: float | None = None) -> dict:
    """Cost of the last ``days`` of meetings, and how much of it broke a rule."""
    now = time.time() if now is None else now
    since = now - days * DAY
    meetings = [m for m in org.meetings if m.created_at >= since]
    cost_total = sum(_meeting_cost(m, hourly) for m in meetings if m.status in ("held", "scheduled"))
    # A held meeting with no produced artifact was a meeting that should not
    # have happened: it spent everyone's time and left no decision behind.
    missing_artifact = [m for m in meetings if m.status == "held" and not (m.produced or "").strip()]
    waste_missing = sum(_meeting_cost(m, hourly) for m in missing_artifact)
    report_like = [m for m in meetings if REPORT_ONLY.search(m.title or "")]
    waste_status = sum(_meeting_cost(m, hourly) for m in report_like)
    expired = [m for m in org.meetings if m.status == "expired"]
    expired_cost = sum(_meeting_cost(m, hourly) for m in expired)

    decisions = list(org.decisions)
    consensus = [d for d in decisions if d.rationale.startswith("lazy consensus")]
    needs_decision = [p for p in org.proposals if p.status == "needs_decision"]
    open_work = [w for w in org.work_items if w.status in ("open", "doing")]
    overdue = [w for w in open_work if w.deadline < now]
    ungoverned = [w for w in open_work if not w.objective_id]
    active_objectives = [o for o in org.objectives if o.status == "active"]
    due_objectives = [o for o in active_objectives if o.review_at <= now]

    waste = waste_missing + waste_status
    return {
        "window_days": days,
        "hourly_rate": hourly,
        "currency": "CNY",
        "meetings": len(meetings),
        "meeting_cost": round(cost_total, 2),
        "meetings_without_artifact": len(missing_artifact),
        "waste_without_artifact": round(waste_missing, 2),
        "report_like_meetings": len(report_like),
        "waste_report_like": round(waste_status, 2),
        "expired_recurring": len(expired),
        "expired_fixed_cost": round(expired_cost, 2),
        "waste_total": round(waste, 2),
        "waste_rate": round(waste / cost_total, 4) if cost_total else 0.0,
        "decisions": len(decisions),
        "decided_by_consensus": len(consensus),
        "proposals_awaiting_a_human": len(needs_decision),
        "open_work": len(open_work),
        "overdue_work": len(overdue),
        "active_objectives": len(active_objectives),
        "objectives_due_review": len(due_objectives),
        "work_without_objective": len(ungoverned),
        "achieved_objectives": sum(1 for o in org.objectives if o.status == "achieved"),
        "abandoned_objectives": sum(1 for o in org.objectives if o.status == "abandoned"),
    }


def render_audit(report: dict) -> str:
    lines = [
        f"沟通审计（最近 {report['window_days']:.0f} 天，时薪 {report['hourly_rate']:.0f}）",
        f"  会议数            {report['meetings']}",
        f"  会议成本          {report['meeting_cost']:.0f}",
        f"  无产出会议        {report['meetings_without_artifact']} 个，浪费 {report['waste_without_artifact']:.0f}",
        f"  汇报/同步类会议   {report['report_like_meetings']} 个，可被 digest 替代 {report['waste_report_like']:.0f}",
        f"  已过期例行会议    {report['expired_recurring']} 个（固定成本 {report['expired_fixed_cost']:.0f}/次）",
        f"  浪费合计          {report['waste_total']:.0f}（占会议成本 {report['waste_rate'] * 100:.1f}%）",
        f"  决策              {report['decisions']} 条，其中 {report['decided_by_consensus']} 条靠沉默通过",
        f"  待人类裁决的提案  {report['proposals_awaiting_a_human']}",
        f"  进行中工作        {report['open_work']}，已过期 {report['overdue_work']}，未挂目标 {report['work_without_objective']}",
        f"  战略目标          活跃 {report['active_objectives']}，待复盘 {report['objectives_due_review']}，"
        f"已达成 {report['achieved_objectives']}，已放弃 {report['abandoned_objectives']}",
    ]
    return "\n".join(lines)
