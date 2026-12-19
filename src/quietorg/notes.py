"""Turn rough meeting notes into a decision record and work items.

The model only drafts a JSON object; :func:`apply_draft` then runs every item
through the same rules as a human-created one, so AI cannot smuggle in work
without an outcome or a metric.
"""

from __future__ import annotations

import json
import re
import time

from .llm import complete
from .rules import RuleError, add_work
from .model import Decision, WorkItem, new_id

PROMPT = """Turn these meeting notes into a decision record and concrete work items.

Reply with ONLY a JSON object, no prose, using this shape:
{{
  "title": "short decision title",
  "rationale": "why, one or two sentences",
  "owner": "who owns the decision",
  "work_items": [
    {{"title": "...", "outcome": "what changes in the world", "metric": "how we check it", "owner": "who", "days": 3}}
  ]
}}

Rules: a work item without a concrete outcome and a checkable metric must be
omitted. Do not invent people; use the names in the notes.

Notes:
{notes}
"""


class NotesError(ValueError):
    pass


def _extract_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NotesError(f"model reply is not JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise NotesError("model reply must be a JSON object")
    return data


def draft_from_notes(notes: str, complete_fn=None) -> dict:
    """Ask the model for a structured draft and validate its shape."""
    notes = (notes or "").strip()
    if not notes:
        raise NotesError("notes are empty")
    runner = complete_fn or complete
    raw = runner(PROMPT.format(notes=notes))
    data = _extract_json(raw)
    title = str(data.get("title") or "").strip()
    rationale = str(data.get("rationale") or "").strip()
    if len(title) < 2 or len(rationale) < 2:
        raise NotesError("draft needs a title and a rationale")
    items = data.get("work_items") or []
    if not isinstance(items, list):
        raise NotesError("work_items must be a list")
    cleaned: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry = {
            "title": str(item.get("title") or "").strip(),
            "outcome": str(item.get("outcome") or "").strip(),
            "metric": str(item.get("metric") or "").strip(),
            "owner": str(item.get("owner") or data.get("owner") or "someone").strip(),
            "days": float(item.get("days") or 3),
        }
        if len(entry["title"]) >= 2 and len(entry["outcome"]) >= 3 and len(entry["metric"]) >= 2:
            cleaned.append(entry)
    return {
        "title": title,
        "rationale": rationale,
        "owner": str(data.get("owner") or "someone").strip(),
        "work_items": cleaned,
        "dropped": max(0, len(items) - len(cleaned)),
    }


def apply_draft(org, draft: dict, now: float | None = None) -> tuple[Decision, list[WorkItem], list[str]]:
    """Record the draft: one Decision plus rule-checked work items.

    Items that violate a rule (e.g. the owner is at the WIP limit) are reported
    instead of being forced in.
    """
    now = time.time() if now is None else now
    decision = Decision(
        id=new_id("d", draft["title"]),
        title=draft["title"],
        rationale=draft["rationale"],
        owner=draft.get("owner") or "someone",
        decided_at=now,
    )
    org.decisions.append(decision)
    created: list[WorkItem] = []
    refused: list[str] = []
    for item in draft.get("work_items", []):
        try:
            created.append(
                add_work(
                    org,
                    item["title"],
                    item["outcome"],
                    item["metric"],
                    item["owner"],
                    now + float(item.get("days", 3)) * 86400.0,
                    decision_id=decision.id,
                    now=now,
                )
            )
        except RuleError as exc:
            refused.append(f"{item['title']}: {exc}")
    return decision, created, refused
