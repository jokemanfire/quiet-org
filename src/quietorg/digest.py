"""The digest: one page that replaces the status meeting."""

from __future__ import annotations

import time

from .rules import DAY


def objective_tree(org) -> list[tuple[object, int]]:
    """Objectives in parent-before-child order, with their depth."""
    ids = {o.id for o in org.objectives}
    roots = [o for o in org.objectives if not o.parent_id or o.parent_id not in ids]
    out: list[tuple[object, int]] = []
    seen: set[str] = set()

    def walk(objective, depth: int) -> None:
        if objective.id in seen:
            return
        seen.add(objective.id)
        out.append((objective, depth))
        for child in org.objectives:
            if child.parent_id == objective.id:
                walk(child, depth + 1)

    for root in roots:
        walk(root, 0)
    for objective in org.objectives:  # cycles/orphans: still list them
        walk(objective, 0)
    return out


def build_digest(org, days: float = 7.0, now: float | None = None) -> str:
    now = time.time() if now is None else now
    since = now - days * DAY
    lines = [f"# 组织摘要（{time.strftime('%Y-%m-%d', time.localtime(now))}）", ""]

    recent = [d for d in org.decisions if d.decided_at and d.decided_at >= since]
    lines.append("## 最近的决定")
    if recent:
        for decision in recent:
            lines.append(f"- {decision.title} — {decision.rationale}（{decision.owner}）")
    else:
        lines.append("- 无")
    lines.append("")

    pending = [p for p in org.proposals if p.status == "needs_decision"]
    upcoming = [p for p in org.proposals if p.status == "open"]
    lines.append("## 需要人类裁决")
    lines.extend([f"- [{p.id}] {p.title}：{len(p.objections)} 条反对，{p.summary}" for p in pending] or ["- 无"])
    lines.append("")
    lines.append("## 进行中的提案（到期沉默即通过）")
    if upcoming:
        for p in sorted(upcoming, key=lambda p: p.deadline):
            left = max(0.0, p.deadline - now) / DAY
            lines.append(f"- [{p.id}] {p.title}：还剩 {left:.1f} 天，{len(p.objections)} 反对")
    else:
        lines.append("- 无")
    lines.append("")

    active = [o for o in org.objectives if o.status == "active"]
    lines.append("## 战略目标")
    if active:
        active_ids = {o.id for o in active}
        for objective, depth in objective_tree(org):
            if objective.id not in active_ids:
                continue
            due = "（该复盘了）" if objective.review_at <= now else ""
            linked = sum(1 for w in org.work_items if w.objective_id == objective.id and w.status in ("open", "doing"))
            indent = "  " * depth
            lines.append(
                f"{indent}- [{objective.id}] {objective.title} — {objective.metric}（{objective.owner}，"
                f"{linked} 项工作，复盘 {time.strftime('%Y-%m-%d', time.localtime(objective.review_at))}{due}）"
            )
    else:
        lines.append("- 无")
    lines.append("")

    unlinked = [w for w in org.work_items if w.status in ("open", "doing") and not w.objective_id]
    if unlinked:
        lines.append("## 未挂到任何战略目标的工作")
        lines.extend(f"- [{w.id}] {w.title} — {w.owner}：要么挂个目标，要么砍掉" for w in unlinked)
        lines.append("")

    work = [w for w in org.work_items if w.status in ("open", "doing")]
    lines.append("## 正在做的事")
    if work:
        for item in work:
            due = "（已过期）" if item.deadline < now else ""
            lines.append(f"- [{item.id}] {item.title} — {item.owner}：{item.metric}{due}")
    else:
        lines.append("- 无")
    lines.append("")

    meetings = [m for m in org.meetings if m.status == "scheduled"]
    lines.append("## 已安排的会议（能读摘要就不必开）")
    if meetings:
        for meeting in meetings:
            lines.append(f"- [{meeting.id}] {meeting.title}：要决定「{meeting.decision}」，产出「{meeting.artifact}」")
    else:
        lines.append("- 无")
    lines.append("")
    lines.append("_这份摘要替代一次 30 分钟例会；看完能异步回答的，就不开会。_")
    return "\n".join(lines) + "\n"
