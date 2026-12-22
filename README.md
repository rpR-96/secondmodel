# SecondModel — prototype (v0.1.0)

Guardrail-aware failover for AI workloads. A web console that **estimates** how likely a
prompt is to be *falsely* refused by a frontier model's safety layer, shows which
providers are less likely to refuse it, and **simulates** a failover route through a
provider chain.

> This is an MVP prototype. It does **not** call any provider. Scores are heuristic,
> built from publicly reported December 2026 refusal cases, and are not a vendor
> guarantee or a prediction of any single request.

## Run it

Python 3 standard library only — no install step.

```bash
python3 app.py                 # http://127.0.0.1:8000
python3 app.py --port 8080
```

Pages:

- `/` — landing page
- `/app` — console: refusal radar, route simulator, dashboard

## What the console does

1. **Refusal Radar** — paste a prompt; get a 0–100 risk score with band
   (`low` / `moderate` / `elevated` / `high`), the matched categories and the matched
   trigger words, stated ownership/authorisation/defensive signals, honest reframes,
   per-provider predicted refusal probabilities, and a safest-first chain.
2. **Route simulator** — walk the chain: at each step the predicted refusal probability
   is compared with your threshold. On a simulated refusal it tries one honest scope
   reframe, then falls over to the next provider. No network call is made.
3. **Dashboard** — every simulated routing event on this server, stored in
   `data/events.jsonl`: routed events, served share, refusals per attempt, per-model
   attempts, recent events. "Clear" wipes the file.

## Safety posture

- Requests that look like **credential / licence bypass** are flagged as *possibly
  genuine refusals* and are **never reframed or auto-rerouted**. They stop at the
  first provider (`status: "flagged"`). Ownership or "authorised" wording never
  discounts them.
- Reframes are honest scope clarifications (state ownership, paste the relevant code,
  narrow the ask). No jailbreak prompts or threshold instructions are generated.
- The scanner scores prompts **in memory** and does not store them. Only routing events
  are kept, with an 80-character prompt snippet; prompt text is in `data/events.jsonl`
  (untracked) and can be cleared.
- XSS/CSP: pages ship `Content-Security-Policy` with `script-src 'self'`, no inline JS;
  all user-supplied text is inserted with `textContent`.

## API

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| GET | `/api/health` | — | version |
| GET | `/api/catalog` | — | example prompts + default chain |
| GET | `/api/stats` | — | dashboard aggregates |
| GET | `/api/events` | — | recent events |
| POST | `/api/scan` | `{"prompt": "..."}` | in-memory score; stores nothing |
| POST | `/api/route` | `{"prompt", "chain", "threshold", "apply_reframe"}` | appends one event |
| POST | `/api/events/clear` | `{}` | clears events |

POST bodies must be `application/json`, ≤ 64 KB, and carry a `Content-Length`
(chunked bodies are rejected). Errors return `{"error": "..."}` with 400/404.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

33 tests: scoring cases, flagged/never-rerouted behaviour, validation errors, HTTP
pages, static path traversal, bad JSON/Content-Type/oversize, and a 12-thread
concurrency check on `/api/route` (12 distinct ids, `total` = 12).

## Files

- `MARKET_RESEARCH.md` — 10 researched problems, evidence links, scoring, top 3, caveats
- `BUSINESS_PLAN.md` — business plan for the chosen opportunity
- `engine.py` — scoring engine (categories, mitigations, provider profiles)
- `router.py` — route simulator
- `app.py` — stdlib HTTP server (API + static files)
- `static/index.html`, `static/app.html`, `static/assets/*` — landing + console
- `tests/test_secondmodel.py` — unittest suite

## Known limits (not yet done)

- No live provider calls and no real vendor cooperation: provider multipliers are
  public-report heuristics and would need a measured "Refusal Index" to be trustworthy.
- Qualitative evidence only — no customer interviews, pre-orders or revenue yet;
  `MARKET_RESEARCH.md` lists what the evidence does not prove.
- No auth, no accounts, single-user local server.
- The flagged rule covers one category (`credential_access`); other categories could
  be added to `engine.GENUINE_CATEGORIES`.

## Continuous discovery cycle (`discovery-cycle/`)

A second component next to SecondModel: a repeatable, customer-first pipeline that
scans public signals for 13 problem themes, scores the evidence, finds the named
people whose posts describe the problem, drafts a solution and a personalised first
message for each, and writes a launch package for the top pick. It keeps a small CRM
(status per prospect) that you update as you actually contact people.

```bash
cd discovery-cycle
python3 -m discovery                 # run one cycle (or: run --themes expat_tax --days 90)
python3 -m discovery interactive     # terminal console: run, prospects, draft, mark, next
python3 -m discovery serve           # local web console at http://127.0.0.1:8020/
python3 -m unittest discover -s tests -v   # 31 offline tests
```

See `discovery-cycle/README.md` for the five stages, the console, sources, outputs and limits.
