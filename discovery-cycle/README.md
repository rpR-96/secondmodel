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

Willingness to pay is split into **strong** buying intent (explicit spend, hire or
quote language such as "we pay", "would pay", "consultant", "hire") and **weak**
general discussion ("tool", "software", "pricing", "agency"). Each item with
explicit spending or hiring intent earns 6 points (capped at 20), a general mention
of tools earns 2, so a thread that merely mentions SaaS software is not mistaken for
buyers. Alongside the score the validator records an **evidence
quality** block: freshness (share of items dated within 180 days, with a 90-day
subset; undated items fall back to the hunter's `recent` flag), repetition (how many
distinct commenters describe the pain - one person posting five times counts as one
voice, and recurrence is capped accordingly) and buying intent ("buying intent in N
item(s)", "general discussion only", or "no spending language"). These three lines
appear in the dashboard, the report and `one_pager.md`.

**2b. Founder fit and competitor check** (`discovery/founder.py`, `discovery/competitors.py`)
- *Founder fit* scores every theme 0-100 against an editable `PROFILE` (an individual
  with Python/automation skills, under $100/month budget, part-time, wanting a first
  paying customer within 30 days) on five 1-5 levels: skills, budget, time, reach and
  path. The levels and notes per theme are in `FIT`; edit them to match your own
  situation. Fit is reported with its breakdown and never replaces evidence.
- *Competitor check* runs for every theme not rejected, using the curated knowledge
  base `KB` (known products with approximate pricing and the usual customer
  complaint, plus the gap that remains). It counts how often those products are
  mentioned in the evidence, finds gap phrases ("alternative to", "still no ...",
  "too expensive", "doesn't handle"), pulls up to 8 comments mentioning a known
  product, and derives a **saturation** label and a **gap score**: an empty space
  scores 50, a thin space (1-2 known products) 80, competitive (3-4) 60, crowded (5+)
  40, plus 5 per gap phrase (capped 10-95). On real runs (not offline/test runs) up
  to `LIVE_PRODUCTS=2` best-known products are also searched for recent "X
  alternative" comments on Hacker News; this is best-effort and its failure never
  stops a run. Pricing notes were checked in 2026-12 and are approximate - verify on
  the vendor's site before quoting them to a customer.
- *Priority* combines the three numbers: `0.5 * validation + 0.3 * fit + 0.2 * gap`.

**3. Customer Finder** (`discovery/prospects.py`)
For every theme that was not rejected, takes the evidence posted by a **named
person** on Hacker News (outlets and anonymous items are skipped) and turns it into
a prospect record: author, the post and quoted text, an intent score 0-100 (money
language, asking how others solve it, cost language, describing pain themselves,
recency) with a `hot` / `warm` / `cold` tier and the reasons for the score. A post
dated more than 180 days ago loses `STALE_PENALTY` (30) points and gets the reason
"posted in YYYY - old thread, check the person is still active", so a 2018 thread
cannot outrank a fresh one; the post date is shown on every card (`post YYYY-MM-DD`).
A post dated more than `STALE_LEAD_DAYS` (365) ago is never turned into a new prospect
(the evidence still counts for the theme), and on each sync untouched old records
(status `new`, never reviewed) are pruned; records you already marked or reviewed
are kept. Undated posts are not penalised.
A cold headline that is only a `change` signal is not a lead and is skipped. Each prospect
gets a drafted first message that references their own post and asks about cost and
what they tried - it is a research note, not a pitch - plus a second "offer" message
that is only shown after they reply. Records are deduplicated by id, so a prospect
is never added twice, and their status is kept across runs.

**4. Solution Inventor** (`discovery/inventor.py`)
For every validated/promising theme it produces a solution spec: working name, form,
wedge, MVP features, three pricing tiers, moat, risks, and the first experiment to run.

**5. Business Builder** (`discovery/builder.py`)
For the top pick of the current run it writes a launch package to
`build/<theme-slug>/`: `one_pager.md`, `landing.html`, `outreach.md` (a goal, a
message template, the prospect list for that theme with each person's drafted first
message and status, and the public posts found this run that could be replied to),
`mvp_backlog.md`, `experiments.md`, and `solution.json`. The top pick is the
highest-ranked non-rejected theme scanned in this run: recorded paying-customer proof
comes first, then verdict, then priority (validation, founder fit, competitive gap)
and the raw validation score. `one_pager.md` includes the evidence-quality line, the
founder-fit breakdown and the competitor check. Nothing is sent, emailed or published
— the package is for you to review and use.

## Interactive use

**Terminal console** - `python3 -m discovery interactive`:

```
run [theme ...]        fetch, score, find prospects, build package for the top pick
status                 last run, pipeline counts, customer proof, today's outreach budget
prospects [theme]      list prospects (untouched first, then by intent)
show <id|#>            one prospect: quote, intent reasons, review state, status history, draft
draft <id|#>           print the drafted first message (and the offer for after a reply)
review <id|#>          record that you read (and edited) the draft; required before queued/contacted
mark <id|#> <status> [note]   record what you actually did:
                       new | queued | contacted | replied | call | pilot | paid | no_reply | lost
                       add amount=99 for pilot/paid (money actually received)
next                   prioritised next actions
build <theme>          build the package for a validated/promising theme
themes                 list theme ids
help | quit
```

Prospects can be named by full id (`p:expat_tax:1a2b3c4d`), the short handle
(`1a2b3c4d`) or the number shown by `prospects` (`#1`). The handle and full id never
change; `#n` follows the current listing order (untouched first, then by intent), so
it can point at a different person after a status change.

**Web console** - `python3 -m discovery serve [--host 127.0.0.1] [--port 8020]` -
opens a single-page console on the same state. A fixed summary strip stays on top
(`themes`, `validated`, `promising`, `rejected`, `signals`, `new this run`), and
five horizontal tabs switch between the agent's sections: **Run the cycle**,
**Pipeline** (prospect counts, CRM-stage table, proof tiles `pilot cash $` and
`MRR $`, and the outreach safeguard notice), **Next actions**, **Opportunities**
(ranked table with priority, founder fit, competitive gap and customer proof, with
build links) and **Prospects** (cards with quote, intent reasons, the drafted
message, a reviewed / not-reviewed chip, a `$amount` chip, an amount field for
pilots and payments, a "Mark reviewed" button, one-click status marking with a
note, and filters by theme and status). The open tab is kept in the URL hash
(`#prospects`), and the tab bar works with the arrow, Home and End keys. It binds to
loopback only, has **no login** (it is a personal local tool), rejects requests
whose `Host`/`Origin` is not loopback, caps request bodies at 64 KiB, requires
`application/json` on POST, and sends CSP, `nosniff` and `no-store` headers. Only
one cycle runs at a time (a second request gets 409). The API has a matching
`POST /api/review` endpoint; `POST /api/prospect` accepts `amount` (pilot/paid only)
and `review: true` to record review and status in one step.

Every row in **Opportunities** has a **Details** button that opens a dialog with the
full record for that theme, loaded from `GET /api/opportunity?theme=<theme_id>`:
verdict and customer proof, the priority formula with its parts
(`0.5 × demand score + 0.3 × founder fit + 0.2 × competitive gap`), the six score
components and their maxima, the seven validation checks, evidence-quality counts
(freshness, distinct pain voices, repetition, buying intent), matched phrases,
founder fit with each factor's level, competitors with pricing and gap, the solution
spec (customer, value proposition, wedge, MVP features, pricing tiers, moat, risks,
first experiment), and the cited public posts. The endpoint recomputes the solution
from the stored verdict and evidence, so it never goes stale against the inventor;
it answers 400 for an unknown theme id and 404 when the theme has no stored
opportunity yet. Rejected verdicts show no solution, fit uses the neutral fallback
if unscored, and the gap uses 50, so the displayed formula always adds up to the
priority. The dialog closes with its Close button, a click on the backdrop, or Esc.

**CRM statuses** are set by you and only when you actually did the thing. The agent
never sends a message and never changes a status by itself:
`new` (found), `queued`, `contacted`, `replied`, `call`, `pilot` (paying pilot),
`paid` (recurring), `no_reply`, `lost`. Each change appends to the prospect's
history with timestamp and note, and is reflected in the dashboard and report.

Outreach safeguards (enforced in `prospects.set_status`, so the REPL, the web console
and the API all obey them):
- **Human review gate** - `queued` and `contacted` are refused until the current
  draft text has been marked reviewed (`review <id|#>` in the REPL, "Mark reviewed"
  or `review: true` in the console). Editing the draft afterwards changes its hash
  and invalidates the review. Nothing is ever sent by the agent; you send the
  message personally and then log it.
- **Daily first-contact limit** - at most `DAILY_CONTACT_LIMIT` (5) first contacts
  (`contacted`) may be logged per UTC day, counted from prospect history. `status`
  and the console show today's used/remaining budget.
- **Money on the record** - `amount=99` (REPL) or the amount field (console) is only
  accepted with `pilot` or `paid`; it is stored on the prospect and in the history
  entry. Pilot cash = amounts on `pilot` prospects, MRR = amounts on `paid`.
- **Revenue proof outranks phrase counts** - a theme's customer proof level is
  `replied` (1) < `call` (2) < `pilot` (3) < `paid` (4), taken from its current
  prospect statuses. Ranking and the top-pick choice sort by proof level first, then
  verdict, then priority, then validation score, so one recorded paying pilot beats
  any amount of pain-post scoring. Proof is what *you* logged; the agent cannot see
  money.

## Outputs

- `data/state.json` — everything the agent remembers: per-theme evidence (capped at
  80 items, newest pain-first), validation history, run history, built packages,
  and the prospect table with statuses and history (capped at 400, never dropping
  someone you already contacted). Written atomically. Delete it to start fresh; a
  corrupt file stops the run instead of being silently overwritten.
- `output/dashboard.html` — self-contained page (no JavaScript): summary tiles
  (`themes`, `validated`, `promising`, `rejected`, `signals`, `new this run`, then
  prospects, hot leads, contacted, replied+, pilot, paid, `pilot cash $`, `MRR $`)
  and horizontal CSS-only tabs for **Top candidate**, **Customer pipeline**,
  **Ranking**, **Detail** and **Runs**. Old state files without founder fit or a
  competitor check are rendered with neutral fallbacks (fit 60, gap 50) and the
  labels "Founder fit not scored yet" / "No competitor check yet".
- `output/latest_report.md` — the same as a Markdown report: a ranking table with
  priority, founder fit, competitive gap and customer proof, per-opportunity
  evidence-quality / fit / competitor bullets, the prospect line, the pipeline table
  with Reviewed and Amount columns, the outreach-budget line, and the limits.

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
- Evidence quality is a heuristic on top of a heuristic: freshness depends on post
  dates (undated items trust the hunter's flag), repetition counts distinct author
  names on the matched pain items, and buying intent is a phrase match. It tells you
  where to look first; it does not prove anyone will pay.
- Competitor pricing and "complaint" notes in `competitors.py` are a hand-curated
  snapshot (checked 2026-12), not live scrapes of vendor sites or review platforms.
  They can be outdated or wrong for a specific market - verify on the vendor's site
  before quoting them. Live "alternative" reviews come from Hacker News comments
  (so they skew technical) and are skipped when the network is down.
- Founder fit is one assumed profile (`founder.PROFILE` / `FIT`). If your skills,
  budget or time differ, edit the levels; the score is only as good as that edit.
- The builder never contacts anyone. Customer validation (interviews, pilots) is a
  human step — `experiments.md`, `outreach.md`, the drafted messages and the CRM in
  the interactive console are the scripts and tool for it. Drafts stay human-reviewed:
  the tool refuses to log `queued`/`contacted` for an unreviewed draft, caps first
  contacts at 5 per UTC day, and never sends anything itself.
- A prospect is only as good as one public post: the intent score is a phrase count,
  not a buying decision, and a person described as `hot` may never reply. Prospects
  come only from Hacker News (Reddit is blocked, news outlets are not people).
- "Paying" in the CRM means you recorded that someone paid; the agent never sees
  money. Customer proof, pilot cash and MRR are only ever what you logged.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

45 offline tests in three files: `tests/test_cycle.py` (canned HN/News payloads,
scoring, state merge/dedupe/caps, package generation, dashboard escaping, two-run
pipeline with a fake hunter), `tests/test_customers.py` (intent scoring and person
filter, prospect dedupe and status validation, the review gate, draft-edit
invalidation, the daily first-contact limit, amounts and revenue proof, customer-first
pipeline and outreach, a scripted REPL session, and the web console over real HTTP —
assets and headers, reviewed/amount round-trip, malformed/oversize/wrong-type
bodies, Host/Origin rejection, run validation + 409 lock + summary, build endpoint,
the opportunity details endpoint and its formula, rejected/missing themes)
and `tests/test_quality.py` (strong vs weak buying intent, old posts and one-person
repetition, distinct-voice recurrence, founder-fit bounds and priority weighting,
competitor check products/saturation/gap score, proof-first ranking and neutral
fallbacks, old-thread demotion for prospects). No network.

## Files

- `discovery/__main__.py` — CLI (`python3 -m discovery`)
- `discovery/themes.py` — problem themes: queries, relevance terms, playbook
- `discovery/vocab.py` — scoring phrases
- `discovery/hunter.py` — HN + Google News fetchers and classification
- `discovery/validator.py` — evidence scoring, quality block and verdict
- `discovery/founder.py` — founder-fit profile, levels and priority weighting
- `discovery/competitors.py` — competitor knowledge base, saturation and gap score
- `discovery/inventor.py` — solution specs and name seeds
- `discovery/store.py` — state file load/save/merge
- `discovery/builder.py` — launch package writer
- `discovery/dashboard.py` — HTML dashboard and Markdown report
- `discovery/prospects.py` — customer finder, intent scoring, drafts, CRM statuses
- `discovery/pipeline.py` — runs the five stages in order
- `discovery/repl.py` — interactive terminal console
- `discovery/server.py` — local web console HTTP server (state/run/prospect/review/build API)
- `discovery/web/` — console page (`index.html`, `console.css`, `console.js`)
- `tests/test_cycle.py`, `tests/test_customers.py`, `tests/test_quality.py` — unit tests
