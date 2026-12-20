"""The ``qo`` command line."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from . import __version__
from .audit import audit, render_audit
from .digest import build_digest, objective_tree
from .ics import audit_ics, render_ics_audit
from .llm import LlmNotConfigured, configured, summarize_digest
from .manager import render_report, run_cycle
from .notes import NotesError, apply_draft, draft_from_notes
from .rules import (
    DAY,
    RuleError,
    add_work,
    approve,
    complete_meeting,
    create_objective,
    create_proposal,
    decide_due,
    due_objectives,
    object_to,
    request_meeting,
    resolve_objected,
    review_objective,
    sweep_meetings,
)
from .store import DEFAULT_FILE, Org


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="qo", description="quiet-org: decisions instead of meetings")
    parser.add_argument(
        "--org",
        default=os.environ.get("QO_ORG", DEFAULT_FILE),
        help="path to org.json (default: $QO_ORG or ./org.json)",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="create an empty org.json")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("propose", help="start an async proposal (lazy consensus)")
    p.add_argument("title")
    p.add_argument("--summary", required=True)
    p.add_argument("--author", default="someone")
    p.add_argument("--days", type=float, default=3.0)
    p.set_defaults(func=cmd_propose)

    p = sub.add_parser("approve", help="approve a proposal")
    p.add_argument("ident")
    p.add_argument("--by", default="someone")
    p.set_defaults(func=cmd_approve)

    p = sub.add_parser("object", help="object to a proposal with a reason")
    p.add_argument("ident")
    p.add_argument("--reason", required=True)
    p.add_argument("--by", default="someone")
    p.set_defaults(func=cmd_object)

    p = sub.add_parser("decide", help="close proposals whose deadline has passed")
    p.set_defaults(func=cmd_decide)

    p = sub.add_parser("resolve", help="a human settles a proposal that drew objections")
    p.add_argument("ident")
    p.add_argument("--owner", required=True)
    p.add_argument("--note", required=True)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--accept", action="store_true")
    group.add_argument("--reject", action="store_true")
    p.set_defaults(func=cmd_resolve)

    meeting = sub.add_parser("meeting", help="request or close a meeting")
    msub = meeting.add_subparsers(dest="meeting_command", required=True)
    mp = msub.add_parser("request", help="request a meeting (needs a decision and an artifact)")
    mp.add_argument("title")
    mp.add_argument("--decision", required=True)
    mp.add_argument("--artifact", required=True)
    mp.add_argument("--attendees", required=True, help="comma separated names, organiser included")
    mp.add_argument("--minutes", type=int, default=30)
    mp.add_argument("--recurring", action="store_true")
    mp.set_defaults(func=cmd_meeting_request)
    mp = msub.add_parser("list", help="list meetings")
    mp.set_defaults(func=cmd_meeting_list)
    mp = msub.add_parser("done", help="mark a meeting held and record what it produced")
    mp.add_argument("ident")
    mp.add_argument("--produced", required=True)
    mp.set_defaults(func=cmd_meeting_done)
    mp = msub.add_parser("sweep", help="expire recurring meetings that were not renewed")
    mp.set_defaults(func=cmd_meeting_sweep)

    work = sub.add_parser("work", help="add or list work items")
    wsub = work.add_subparsers(dest="work_command", required=True)
    wp = wsub.add_parser("add", help="add work (needs an outcome and a metric)")
    wp.add_argument("title")
    wp.add_argument("--outcome", required=True)
    wp.add_argument("--metric", required=True)
    wp.add_argument("--owner", required=True)
    wp.add_argument("--days", type=float, default=3.0, help="deadline from now, in days")
    wp.add_argument("--decision", default=None, help="decision this report-only work serves")
    wp.add_argument("--objective", default=None, help="strategy objective this work serves")
    wp.set_defaults(func=cmd_work_add)
    wp = wsub.add_parser("list", help="list work items")
    wp.set_defaults(func=cmd_work_list)

    objective = sub.add_parser("objective", help="strategy objectives that can be falsified")
    osub = objective.add_subparsers(dest="objective_command", required=True)
    op = osub.add_parser("add", help="add an objective (hypothesis + metric + review date)")
    op.add_argument("title")
    op.add_argument("--hypothesis", required=True)
    op.add_argument("--metric", required=True)
    op.add_argument("--owner", required=True)
    op.add_argument("--weeks", type=float, default=12.0)
    op.add_argument("--parent", default=None, help="parent objective id (company -> team -> project)")
    op.set_defaults(func=cmd_objective_add)
    op = osub.add_parser("list", help="list objectives")
    op.set_defaults(func=cmd_objective_list)
    op = osub.add_parser("review", help="review an objective: continue, achieved or abandoned")
    op.add_argument("ident")
    op.add_argument("--outcome", required=True, choices=["continue", "achieved", "abandoned"])
    op.add_argument("--note", required=True)
    op.add_argument("--owner", required=True)
    op.add_argument("--weeks", type=float, default=12.0)
    op.set_defaults(func=cmd_objective_review)

    p = sub.add_parser("strategy", help="objectives, the work linked to them, and work linked to nothing")
    p.set_defaults(func=cmd_strategy)

    p = sub.add_parser("manage", help="run one AI-manager cycle: close rules, nudge deadlines, flag drift")
    p.add_argument("--dry-run", action="store_true", help="show what would happen without writing")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_manage)

    p = sub.add_parser("audit", help="communication cost and waste in a window")
    p.add_argument("--hourly", type=float, default=300.0)
    p.add_argument("--days", type=float, default=30.0)
    p.add_argument("--json", action="store_true")
    p.add_argument("--ics", default=None, help="price an .ics calendar export instead of org.json")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("notes", help="turn meeting notes into a draft decision + work items (needs the configured model)")
    p.add_argument("file")
    p.add_argument("--apply", action="store_true", help="record the draft and the rule-checked work items")
    p.set_defaults(func=cmd_notes)

    p = sub.add_parser("digest", help="one page that replaces the status meeting")
    p.add_argument("--days", type=float, default=7.0)
    p.add_argument("--ai", action="store_true", help="add a 3-line summary from the configured model")
    p.set_defaults(func=cmd_digest)

    return parser


def _load(args) -> Org:
    return Org.load(args.org)


def cmd_init(args) -> int:
    path = Path(args.org)
    if path.exists():
        print(f"qo: {path} already exists", file=sys.stderr)
        return 1
    Org().save(path)
    print(f"created {path}")
    return 0


def cmd_propose(args) -> int:
    org = _load(args)
    proposal = create_proposal(org, args.title, args.summary, args.author, args.days)
    org.save()
    print(f"{proposal.id}  {proposal.title}  (silence accepts on {time.strftime('%Y-%m-%d %H:%M', time.localtime(proposal.deadline))})")
    return 0


def cmd_approve(args) -> int:
    org = _load(args)
    approve(org, args.ident, args.by)
    org.save()
    print(f"approved {args.ident} by {args.by}")
    return 0


def cmd_object(args) -> int:
    org = _load(args)
    object_to(org, args.ident, args.reason, args.by)
    org.save()
    print(f"objection recorded on {args.ident}: {args.reason}")
    return 0


def cmd_decide(args) -> int:
    org = _load(args)
    now = time.time()
    decided = decide_due(org, now)
    swept = sweep_meetings(org, now)
    org.save()
    for decision in decided:
        print(f"accepted by silence: {decision.title} -> {decision.id}")
    for proposal in org.proposals:
        if proposal.status == "needs_decision":
            print(f"needs a human: {proposal.id}  {proposal.title}  ({len(proposal.objections)} objection(s))")
    for meeting in swept:
        print(f"expired recurring meeting: {meeting.id}  {meeting.title}")
    for objective in due_objectives(org, now):
        print(f"objective due for review: {objective.id}  {objective.title}")
    if not decided and not swept:
        print("nothing due")
    return 0


def cmd_resolve(args) -> int:
    org = _load(args)
    proposal = resolve_objected(org, args.ident, args.owner, args.accept, args.note)
    org.save()
    print(f"{proposal.id} {proposal.status}: {proposal.title}")
    return 0


def cmd_meeting_request(args) -> int:
    org = _load(args)
    attendees = [name.strip() for name in args.attendees.split(",") if name.strip()]
    meeting = request_meeting(
        org,
        args.title,
        args.decision,
        args.artifact,
        attendees,
        args.minutes,
        args.recurring,
    )
    org.save()
    print(f"{meeting.id}  {meeting.title}  {meeting.minutes}min x {len(meeting.attendees)} people")
    return 0


def cmd_meeting_list(args) -> int:
    org = _load(args)
    for meeting in org.meetings:
        print(f"{meeting.id}  {meeting.status:<9}  {meeting.title}  -> {meeting.decision}")
    return 0


def cmd_meeting_done(args) -> int:
    org = _load(args)
    meeting = complete_meeting(org, args.ident, args.produced)
    org.save()
    print(f"{meeting.id} held, produced: {meeting.produced}")
    return 0


def cmd_meeting_sweep(args) -> int:
    org = _load(args)
    swept = sweep_meetings(org)
    org.save()
    for meeting in swept:
        print(f"expired: {meeting.id}  {meeting.title}")
    if not swept:
        print("no recurring meeting expired")
    return 0


def cmd_work_add(args) -> int:
    org = _load(args)
    deadline = time.time() + args.days * DAY
    item = add_work(
        org, args.title, args.outcome, args.metric, args.owner, deadline, args.decision,
        objective_id=args.objective,
    )
    org.save()
    print(f"{item.id}  {item.title}  owner={item.owner}")
    return 0


def cmd_work_list(args) -> int:
    org = _load(args)
    for item in org.work_items:
        due = time.strftime("%Y-%m-%d", time.localtime(item.deadline))
        print(f"{item.id}  {item.status:<6}  {item.title}  owner={item.owner}  due={due}")
    return 0


def cmd_objective_add(args) -> int:
    org = _load(args)
    objective = create_objective(
        org, args.title, args.hypothesis, args.metric, args.owner, args.weeks, parent_id=args.parent
    )
    org.save()
    print(
        f"{objective.id}  {objective.title}  review {time.strftime('%Y-%m-%d', time.localtime(objective.review_at))}"
    )
    return 0


def cmd_objective_list(args) -> int:
    org = _load(args)
    for objective in org.objectives:
        due = time.strftime("%Y-%m-%d", time.localtime(objective.review_at))
        print(f"{objective.id}  {objective.status:<9}  {objective.title}  owner={objective.owner}  review={due}")
    return 0


def cmd_objective_review(args) -> int:
    org = _load(args)
    objective = review_objective(
        org, args.ident, args.outcome, args.note, args.owner, args.weeks
    )
    org.save()
    print(f"{objective.id} {objective.status}: {objective.title}")
    return 0


def cmd_strategy(args) -> int:
    org = _load(args)
    now = time.time()
    for objective, depth in objective_tree(org):
        due = "  ⚠ 该复盘了" if objective.status == "active" and objective.review_at <= now else ""
        pad = "  " * depth
        print(f"{pad}[{objective.id}] {objective.title}  ({objective.status}, {objective.owner}){due}")
        print(f"{pad}    指标: {objective.metric}")
        for item in org.work_items:
            if item.objective_id == objective.id and item.status in ("open", "doing"):
                print(f"{pad}    - {item.id} {item.title} ({item.owner})")
    unlinked = [w for w in org.work_items if w.status in ("open", "doing") and not w.objective_id]
    if unlinked:
        print("\n未挂到任何目标的工作:")
        for item in unlinked:
            print(f"  - {item.id} {item.title} ({item.owner}): 要么挂个目标，要么砍掉")
    due = due_objectives(org, now)
    if due:
        print(f"\n{len(due)} 个目标到期需要复盘: " + ", ".join(o.id for o in due))
    return 0


def cmd_manage(args) -> int:
    org = _load(args)
    result = run_cycle(org, dry_run=args.dry_run)
    if not args.dry_run:
        org.save()
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else render_report(result))
    return 0


def cmd_audit(args) -> int:
    if args.ics:
        report = audit_ics(args.ics, args.hourly, args.days)
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else render_ics_audit(report))
        return 0
    org = _load(args)
    report = audit(org, args.hourly, args.days)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else render_audit(report))
    return 0


def cmd_notes(args) -> int:
    text = Path(args.file).read_text(encoding="utf-8")
    try:
        draft = draft_from_notes(text)
    except (NotesError, LlmNotConfigured) as exc:
        print(f"qo: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(draft, ensure_ascii=False, indent=2))
    if args.apply:
        org = _load(args)
        decision, created, refused = apply_draft(org, draft)
        org.save()
        print(f"recorded decision {decision.id}: {decision.title}")
        for item in created:
            print(f"  work {item.id}  {item.title}  owner={item.owner}")
        for line in refused:
            print(f"  refused: {line}", file=sys.stderr)
    return 0


def cmd_digest(args) -> int:
    org = _load(args)
    text = build_digest(org, args.days)
    if args.ai:
        if not configured():
            print("qo: --ai needs QO_LLM_BASE_URL/QO_LLM_MODEL (see README)", file=sys.stderr)
            return 2
        text += "\n## AI 三行摘要\n" + summarize_digest(text) + "\n"
    sys.stdout.write(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (RuleError, KeyError, FileNotFoundError, LlmNotConfigured) as exc:
        print(f"qo: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
