# discovery-cycle

A continuous, customer-first discovery agent. It is not an idea generator: every run
moves the same set of problem themes through five stages, records what it found in a
state file, finds the **named people** whose public posts describe the problem, and
only builds a launch package (with drafted, personalised outreach) for a problem whose
evidence holds up.

```
Opportunity Hunter -> Problem Validator -> Customer Finder -> Solution Inventor -> Business Builder
(news + HN posts)     (scores evidence)    (who has the pain)  (offer + pricing)   (one-pager, landing,
                                                                                     outreach, backlog, CRM)
```

There are three ways to drive it:

```bash
python3 -m discovery                 # run one cycle: all 13 themes, 180-day window, builds the top pick
python3 -m discovery interactive     # interactive console (REPL): run, list prospects, draft, mark, next
python3 -m discovery serve           # local web console at http://127.0.0.1:8020/
```

Batch options for `run` (the default subcommand):

```bash
python3 -m discovery run --themes expat_tax,manual_data
python3 -m discovery run --days 365 --no-build --quiet
python3 -m discovery run --base /tmp/elsewhere   # state, outputs and build under another folder
```

Subcommands and flags may be mixed: `python3 -m discovery --themes expat_tax` is
treated as `run`.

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

**3. Customer Finder** (`discovery/prospects.py`)
For every theme that was not rejected, takes the evidence posted by a **named
person** on Hacker News (outlets and anonymous items are skipped) and turns it into
a prospect record: author, the post and quoted text, an intent score 0-100 (money
language, asking how others solve it, cost language, describing pain themselves,
recency) with a `hot` / `warm` / `cold` tier and the reasons for the score. A cold
headline that is only a `change` signal is not a lead and is skipped. Each prospect
gets a drafted first message that references their own post and asks about cost and
what they tried - it is a research note, not a pitch - plus a second "offer" message
that is only shown after they reply. Records are deduplicated by id, so a prospect
is never added twice, and their status is kept across runs.

**4. Solution Inventor** (`discovery/inventor.py`)
For every validated/promising theme it produces a solution spec: working name, form,
wedge, MVP features, three pricing tiers, moat, risks, and the first experiment to run.

**5. Business Builder** (`discovery/builder.py`)
For the top pick of the current run (highest score among non-rejected themes scanned
this run) it writes a launch package to `build/<theme-slug>/`:
`one_pager.md`, `landing.html`, `outreach.md` (a goal, a message template, the
prospect list for that theme with each person's drafted first message and status,
and the public posts found this run that could be replied to), `mvp_backlog.md`,
`experiments.md`, and `solution.json`. Nothing is sent, emailed or published — the
package is for you to review and use.

## Interactive use

**Terminal console** - `python3 -m discovery interactive`:

```
run [theme ...]        fetch, score, find prospects, build package for the top pick
status                 last run, pipeline counts, top opportunities
prospects [theme]      list prospects (untouched first, then by intent)
show <id|#>            one prospect: quote, intent reasons, status history, draft
draft <id|#>           print the drafted first message (and the offer for after a reply)
mark <id|#> <status> [note]   record what you actually did:
                       new | queued | contacted | replied | call | pilot | paid | no_reply | lost
next                   prioritised next actions
build <theme>          build the package for a validated/promising theme
themes                 list theme ids
help | quit
```

Prospects can be named by full id (`p:expat_tax:1a2b3c4d`), the short handle
(`1a2b3c4d`) or the number shown by `prospects` (`#1`).

**Web console** - `python3 -m discovery serve [--host 127.0.0.1] [--port 8020]` -
opens a single-page console on the same state. A fixed summary strip stays on top
(`themes`, `validated`, `promising`, `rejected`, `signals`, `new this run`), and
five horizontal tabs switch between the agent's sections: **Run the cycle**,
**Pipeline** (prospect counts and counts per CRM stage), **Next actions**,
**Opportunities** (ranked table, with build links) and **Prospects** (cards with
quote, intent reasons, the drafted message, one-click status marking with a note,
and filters by theme and status). The open tab is kept in the URL hash (`#prospects`),
and the tab bar works with the arrow, Home and End keys. It binds to loopback only, has **no login** (it is a personal
local tool), rejects requests whose `Host`/`Origin` is not loopback, caps request
bodies at 64 KiB, requires `application/json` on POST, and sends CSP, `nosniff`
and `no-store` headers. Only one cycle runs at a time (a second request gets 409).

**CRM statuses** are set by you and only when you actually did the thing. The agent
never sends a message and never changes a status by itself:
`new` (found), `queued`, `contacted`, `replied`, `call`, `pilot` (paying pilot),
`paid` (recurring), `no_reply`, `lost`. Each change appends to the prospect's
history with timestamp and note, and is reflected in the dashboard and report.

## Outputs

- `data/state.json` — everything the agent remembers: per-theme evidence (capped at
  80 items, newest pain-first), validation history, run history, built packages,
  and the prospect table with statuses and history (capped at 400, never dropping
  someone you already contacted). Written atomically. Delete it to start fresh; a
  corrupt file stops the run instead of being silently overwritten.
- `output/dashboard.html` — self-contained page (no JavaScript): summary tiles
  (`themes`, `validated`, `promising`, `rejected`, `signals`, `new this run`, then
  CRM counts) and horizontal CSS-only tabs for **Top candidate**, **Customer
  pipeline**, **Ranking**, **Detail** and **Runs**.
- `output/latest_report.md` — the same as a Markdown report, including the
  prospect line and pipeline table.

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
  human step — `experiments.md`, `outreach.md`, the drafted messages and the CRM in
  the interactive console are the scripts and tool for it.
- A prospect is only as good as one public post: the intent score is a phrase count,
  not a buying decision, and a person described as `hot` may never reply. Prospects
  come only from Hacker News (Reddit is blocked, news outlets are not people).
- "Paying" in the CRM means you recorded that someone paid; the agent never sees
  money.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

31 offline tests in two files: `tests/test_cycle.py` (18: canned HN/News payloads,
scoring, state merge/dedupe/caps, package generation, dashboard escaping, two-run
pipeline with a fake hunter) and `tests/test_customers.py` (13: intent scoring and
person filter, prospect dedupe and status validation, customer-first pipeline and
outreach, a scripted REPL session, and the web console over real HTTP — assets and
headers, prospect round-trip, malformed/oversize/wrong-type bodies, Host/Origin
rejection, run validation + 409 lock + summary, build endpoint). No network.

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
- `discovery/prospects.py` — customer finder, intent scoring, drafts, CRM statuses
- `discovery/pipeline.py` — runs the five stages in order
- `discovery/repl.py` — interactive terminal console
- `discovery/server.py` — local web console HTTP server (state/run/prospect/build API)
- `discovery/web/` — console page (`index.html`, `console.css`, `console.js`)
- `tests/test_cycle.py`, `tests/test_customers.py` — unit tests
