# discovery-cycle

A continuous problem-discovery agent. It is not an idea generator: every run moves
the same set of problem themes through four stages, records what it found in a state
file, and only builds a launch package for a problem whose evidence holds up.

```
Opportunity Hunter  ->  Problem Validator  ->  Solution Inventor  ->  Business Builder
(news + HN posts)       (scores evidence)      (offer + pricing)      (one-pager, landing,
                                                                       outreach, backlog, experiments)
```

Run one cycle:

```bash
python3 -m discovery                 # all 13 themes, 180-day window, builds the top pick
python3 -m discovery --themes expat_tax,manual_data
python3 -m discovery --days 365 --no-build --quiet
python3 -m discovery --base /tmp/elsewhere   # state, outputs and build under another folder
```

A full 13-theme run took about 20 seconds and made 108 HTTP requests. Run it again
later: evidence is merged by stable id, so you see what is new (`+N new`) instead of
duplicate posts, and scores can move as the evidence base changes.

## Stages

**1. Opportunity Hunter** (`discovery/hunter.py`, themes in `discovery/themes.py`)
Scans Hacker News (Algolia API: stories and comments, both relevance- and
date-sorted) and Google News RSS for each theme's queries. Each item is kept only if
its title/text contains one of the theme's `relevance` terms (so a post only about
"refused" does not count as AI over-refusal evidence) and is classified as `pain`
(someone describing a cost or frustration) or `change` (a rule, deadline, or new
product in that space).

**2. Problem Validator** (`discovery/validator.py`, phrases in `discovery/vocab.py`)
Scores the theme's accumulated evidence 0-100 by counting distinct phrases that are
actually present in the cited text: recurrence 25, severity 20, willingness to pay
20, momentum 15, solvability 10, competition gap 10. A theme is `validated` only if
it passes every check (enough distinct sources, more than one month, a cost, a
change signal, a willingness-to-pay signal, recency); otherwise `promising` or
`rejected`, with the missing checks listed in the report.

**3. Solution Inventor** (`discovery/inventor.py`)
For every validated/promising theme it produces a solution spec: working name, form,
wedge, MVP features, three pricing tiers, moat, risks, and the first experiment to run.

**4. Business Builder** (`discovery/builder.py`)
For the top pick of the current run (highest score among non-rejected themes scanned
this run) it writes a launch package to `build/<theme-slug>/`:
`one_pager.md`, `landing.html`, `outreach.md` (a goal, a message template, and the
public posts found this run that could be replied to), `mvp_backlog.md`,
`experiments.md`, and `solution.json`. Nothing is sent, emailed or published — the
package is for you to review and use.

## Outputs

- `data/state.json` — everything the agent remembers: per-theme evidence (capped at
  80 items, newest pain-first), validation history, and run history. Written
  atomically. Delete it to start fresh; a corrupt file stops the run instead of
  being silently overwritten.
- `output/dashboard.html` — self-contained page: run summary, ranked opportunities,
  per-opportunity evidence, top candidate.
- `output/latest_report.md` — the same as a Markdown report.

Exit code is 0 if at least one fetch succeeded, 1 otherwise.

## Last full run (2026-12-22, 180 days)

108/108 fetches ok, 197 signals, 0 errors. Validated: expat tax (77), AI-generated
code review (76), compliance questionnaires (70), manual data entry (63). Promising:
late payments, grant writing, processor closures, AI slop, e-invoicing. Rejected:
the five remaining themes, including AI guardrail refusals (42) — its earlier win in
`MARKET_RESEARCH.md` was scored by hand on broader evidence, and with this narrower
query/relevance filter it no longer clears the bar. Top pick built: `ExpatPack`.

## Limits and honest caveats

- Evidence is public posts and headlines, not interviews, invoices, or revenue.
- Sources not scanned: Reddit (returns 403 from this environment), G2/Capterra reviews,
  App Store reviews, paid industry reports.
- Phrase scoring is simple and auditable, not semantic: it under-counts paraphrased
  pain and can pick up a weak match; treat scores as triage, then read the evidence.
- No LLM is called: names, offers and pricing come from the playbooks in
  `inventor.py`/`themes.py`; edit those to change the outputs.
- The builder never contacts anyone. Customer validation (interviews, pilots) is a
  human step — `experiments.md` and `outreach.md` are the scripts for it.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

18 offline tests (canned HN/News payloads, scoring, state merge/dedupe/caps, package
generation, dashboard escaping, two-run pipeline with a fake hunter). No network.

## Files

- `discovery/__main__.py` — CLI (`python3 -m discovery`)
- `discovery/themes.py` — problem themes: queries, relevance terms, playbook
- `discovery/vocab.py` — scoring phrases
- `discovery/hunter.py` — HN + Google News fetchers and classification
- `discovery/validator.py` — evidence scoring and verdict
- `discovery/inventor.py` — solution specs and name seeds
- `discovery/store.py` — state file load/save/merge
- `discovery/builder.py` — launch package writer
- `discovery/dashboard.py` — HTML dashboard and Markdown report
- `discovery/pipeline.py` — runs the four stages in order
- `tests/test_cycle.py` — unit tests
