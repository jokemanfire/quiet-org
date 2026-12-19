"""Optional AI layer: any OpenAI-compatible endpoint, configured by env vars.

    QO_LLM_BASE_URL=http://localhost:8000/v1
    QO_LLM_API_KEY=...
    QO_LLM_MODEL=deepseek-chat

With no configuration the CLI uses deterministic rules and never calls a model.
"""

from __future__ import annotations

import json
import os
import urllib.request


class LlmNotConfigured(RuntimeError):
    pass


def configured() -> bool:
    return bool(os.environ.get("QO_LLM_BASE_URL") and os.environ.get("QO_LLM_MODEL"))


def complete(prompt: str, system: str = "You are a concise chief of staff.", timeout: float = 30.0) -> str:
    if not configured():
        raise LlmNotConfigured(
            "set QO_LLM_BASE_URL, QO_LLM_API_KEY and QO_LLM_MODEL to use --ai"
        )
    base = os.environ["QO_LLM_BASE_URL"].rstrip("/")
    body = json.dumps(
        {
            "model": os.environ["QO_LLM_MODEL"],
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode()
    request = urllib.request.Request(
        f"{base}/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {os.environ.get('QO_LLM_API_KEY', '')}",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - explicit operator config
        payload = json.loads(response.read().decode())
    return payload["choices"][0]["message"]["content"].strip()


def summarize_digest(digest: str) -> str:
    return complete(
        "Summarize this company digest in at most 3 bullet points for a busy engineer; "
        "say only what needs a human decision or is overdue:\n\n" + digest
    )
