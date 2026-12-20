# quiet-org

> The most expensive thing a company pays for is ineffective communication; the most hidden waste is management performed to look busy.

`quiet-org` is an AI-first company operating system. It does not decide for people and does not monitor them. Four hard rules and a money-denominated audit push down the communication tax (meetings, reports, "sync" calls) so work goes back to **outcomes**.

Rules:

1. **No meeting without a decision and an artifact** — a meeting request must name what will be decided and what must come out of it.
2. **No work without an outcome and a metric** — report-like titles ("write the weekly report", "sync") must be linked to a decision or they are refused.
3. **Silence accepts** — a proposal passes automatically at its deadline unless someone objects with a reason; objections escalate to a human.
4. **Recurring meetings expire** — after 28 days they vanish unless renewed. Plus: at most 2 open work items per person.

```bash
python3 -m pip install -e .
qo init
qo propose "Replace standup with a digest" --summary "Async digest; meetings only for blockers" --days 3
qo work add "Fix login timeout" --outcome "Login P95 from 8s to 2s" --metric "P95 < 2s" --owner alice --days 3
qo decide
qo digest
qo audit --hourly 300 --days 30
```

AI can also turn meeting notes into a draft decision plus work items (`qo notes FILE [--apply]`); every item still goes through the outcome/metric/WIP rules, and invalid ones are dropped or refused.

AI is optional: deterministic rules by default; set `QO_LLM_BASE_URL`, `QO_LLM_API_KEY`, `QO_LLM_MODEL` and use `qo digest --ai`. AI only drafts, classifies and summarizes — it never scores people or makes org decisions.

Before adopting anything, price the status quo from a calendar export:

```bash
qo audit --ics calendar.ics --hourly 300 --days 30
```

`qo manage` runs one AI-manager cycle: it settles due proposals, expires recurring meetings, nudges overdue or ungoverned work and owners at the WIP limit, and journals every action with a reason (`--dry-run` writes nothing). It never scores or ranks people, never changes owners or deadlines, and never makes personnel decisions.

Strategy is part of the record too: `qo objective add "Cut comms cost" --hypothesis "digest replaces standups" --metric "meeting cost -40%/month" --owner ceo --weeks 12`, link work with `--objective`, and `qo strategy` shows objectives, the work under them, and work linked to nothing. Reviews (`qo objective review`) record continue/achieved/abandoned as a decision.

State is one diffable `org.json` (or `$QO_ORG`). See `README.md` (Chinese) for the full guide. MIT.
