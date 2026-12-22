# SecondModel — Business Plan

> **When one model refuses, your app keeps working.**
> Guardrail-aware failover and refusal telemetry for AI workloads.

Working name: **SecondModel** (rename freely; no domain purchased, nothing registered).
Status: **prototype built, not launched, no customers, no revenue.** Everything below is a
plan to earn the first dollar, in order.

---

## 1. The problem (validated only by public evidence so far)

Frontier models now ship aggressive safety layers that *silently change*. In December 2026
Anthropic expanded "AI research" safeguards and the Hacker News front page filled with
professionals whose legitimate work started getting refused (see `MARKET_RESEARCH.md` §1):

- a security engineer told to get "Defense Access" before auditing **his own** website's XSS;
- a researcher refused a **BPE tokenizer**; genealogists blocked on their **own family tree**;
- a user refused when editing the VAT number on **his own invoice**; crash-dump debugging,
  a Wi-Fi router patch, a 30M-param joke model — all refused;
- one thread: a $737 session that ended in a refusal; another: "I'm cancelling my Max
  subscription" (731 points).

For an individual this is an annoyance. For a team that has put an AI workflow in production
(a nightly security review, an agent, a data pipeline, a support classifier), it is an
**outage you didn't schedule and can't see coming**: no error code, no telemetry, no
automatic fallback. Their only options today are manual (rotate subscriptions, hand-tweak
prompts) or switch to a weaker/ riskier provider and lose quality.

**Why now:** the pain went mainstream in the last two weeks (Dec 8–22, 2026) and directly
follows the provider policy change on Dec 19. Search/GitHub for tooling that treats a
*policy refusal* as a routing event is essentially empty; adjacent products route on errors,
rate limits and cost — not on "the model refused a benign task".

## 2. What we sell

**SecondModel** is a drop-in OpenAI-compatible endpoint (`base_url` swap) in front of the
providers a team already uses. Per request it:

1. **Scores refusal risk** of the prompt (explainable, category-based) before sending.
2. **Routes**: sends to the requested model; if the provider refuses (stop reason, safety
   block, refusal text), it logs the event and retries on the next provider in the team's
   chain — optionally with an honest *reframe* that adds authorization/scope context
   (no jailbreaks, no deception).
3. **Shows it**: per-model, per-workflow refusal rate, failover rate, and alerts when a
   provider's refusal rate jumps after a policy change.
4. **Proves it**: exportable refusal report (CSV/JSON) for a provider's trust & safety team,
   procurement, or a public "Refusal Index" benchmark.

**Positioning guardrails (non-negotiable):** we do not help with harmful requests, we do
not strip safety, we do not write jailbreak prompts. We make *benign* work observable and
portable, and we route to providers whose published policies allow the use (e.g. a
provider's defense/security program, or an open-weight model the customer self-hosts).
The engine distinguishes "refused + ownership/defensive signals present" (likely false
positive) from genuine high-risk requests and never auto-reroutes the latter.

### Target customer (beachhead, in order)
1. **Security consultancies and AppSec engineers** — highest pain, daily refusals, will
   trial a proxy from a GitHub repo, can expense $29–$99/mo.
2. **Solo builders and small teams (2–30) shipping AI features** on frontier APIs with
   unattended workflows (code review, agents, extraction).
3. **AI-heavy research/health/legal ops teams** that need an audit trail of what was
   refused and why. (Enterprise/self-host comes later.)

**Buyer is the engineer who hit the refusal; the payer is their team lead** (or the
consultancy's owner). That makes bottom-up adoption through GitHub/HN the right channel.

## 3. Value proposition and differentiation

| Alternative today | Gap |
|---|---|
| OpenRouter / LiteLLM / Portkey / Cloudflare AI Gateway | Route on errors, rate limits, cost, or guardrail *enforcement*; none treat a semantic refusal of a benign prompt as a routing signal, correlate it, and alert on policy changes. LiteLLM is a building block we can even sit behind. |
| Manual: "just use DeepSeek / open-weight" | Loses quality/consistency; no record; doesn't work inside an existing pipeline. |
| Direct provider support | Slow, opaque; a report with 100 logged refusal examples is the leverage customers lack. |
| "Defense Access" / CVP programs | Right destination, but you must know you need it and prove the use case — our telemetry is that proof. |

**Moat we intend to build (none exists yet):**
1. **Refusal Index** — a public, reproducible benchmark (50–100 benign professional prompts
   × models × dates). Marketing engine + quotable evidence + SEO, and a data asset that
   compounds every month.
2. **Policy profiles updated on every release** — which model/route refuses what today.
3. **Distribution as the neutral watchdog** — open-source core creates trust; the benchmark
   creates the brand; the dashboard creates the paid habit.
4. **Integration surface**: every workflow using our base URL adds refusal events; the
   dataset gets better with use (content is hashed/redacted by default).

## 4. Revenue model

Usage-based SaaS + free open-source core. BYOK: the customer keeps their provider keys;
we charge for routing, telemetry and alerts (not for tokens — no margin conflict).

| Plan | Price | Includes |
|---|---|---|
| Radar (free) | $0 | Manual scan tool (this prototype), 1 seat, public Refusal Index |
| Starter | **$29/mo** | 50k routed requests, 3 providers, 30-day event log, email alerts, CSV export |
| Team | **$99/mo** | 250k requests, unlimited providers, 90-day analytics, workspace, Slack webhook, priority routing |
| Scale | **$299/mo** | 1M requests, SSO, custom policy profiles, audit export, support SLA |
| Self-host license | **$4,900/yr** | Docker/Helm, customer-run, no prompt leaves their VPC (only after 10+ paid cloud teams) |

Overage: $0.40 per 1,000 requests. Annual prepay: 2 months free.
Free plan: 5k routed requests/month, 1 fallback, 7-day logs (volume driver).

**Unit economics (assumption, not measured):** marginal cost ≈ $0.02–$0.10 per 1k requests
(compute + our own classifier); Starter/Team are >90% gross margin if the classifier is
rule-based and rewrites use the customer's own model. Target: 200 paying accounts × avg
$55 = **$11k MRR** within 12 months; breakeven is a few hundred dollars/month of infra.

## 5. Competition (honest)

- **OpenRouter** — huge marketplace, error/rate-limit model fallback; could add
  refusal-aware routing. *Response:* go deeper on refusal taxonomy, telemetry, alerts,
  reports, and own the benchmark; don't compete on model breadth or price.
- **LiteLLM** — open-source router, self-hosted, fallbacks on exceptions. *Response:*
  integrate with it, sell the layer it lacks (semantic refusal classification, history,
  alerts). Coexistence is fine.
- **Portkey / Cloudflare AI Gateway** — enterprise/observability; guardrails mean
  *blocking*, not *restoring benign work*. *Response:* speed, price, developer focus.
- **Provider fixes** — if providers eliminate false positives, the category still needs
  multi-provider failover (uptime, cost, policy portability). *Response:* broaden from
  "refusal failover" to "policy portability" — never depend on one vendor staying strict.

## 6. MVP (built in this repo; see README for run instructions)

Implemented now, no external dependencies (`python3 app.py`):
- **Refusal Radar**: explainable risk score for any prompt — matched categories, why,
  mitigations found, per-provider refusal probability, suggested routing chain, and
  category-specific honest reframes. Deterministic heuristic, not a vendor guarantee.
- **Route simulator**: user-defined provider chain + threshold; shows each attempt, the
  failover, which model served it, and logs the event.
- **Event dashboard**: totals, refusal rate, failover share, per-model breakdown, recent
  events; clear/export.
- **Landing page + pricing**.

Deliberately **not** in the MVP: live provider calls (needs keys — the adapter points are
documented), billing, auth, Slack alerts, the full EN/UL benchmark. The simulator is for
validating the UX and the taxonomy with users, not for claiming live routing.

## 7. Development plan (next 6 weeks, solo, ~0 capex)

| Week | Build | Ship / learn |
|---|---|---|
| 1 | Live proxy path behind the same API (`/v1/chat/completions`), OpenAI-compatible adapters (OpenRouter, DeepSeek, Moonshot/Kimi, Zhipu/GLM, local Ollama), keys via env, refusal detectors on `finish_reason` + phrase taxonomy, hash-only prompt storage | Public GitHub repo (MIT core) + "Show HN: I logged every refusal from my 12-model benchmark" |
| 2 | Refusal Index v1: 60 benign prompts (security audit, tokenizer, genealogy, VAT edit, math proof, game mechanic, etc.), automated runner, published report + charts | Landing page waitlist; DM 30 people from the Dec 2026 threads offering a free "Refusal Report" |
| 3 | Email/Slack alerts, chain config UI, team workspace (magic link), Stripe/Lemon Squeezy checkout | 5 design-partner interviews; pre-sell $19/mo founders price |
| 4 | Per-workflow analytics, CSV export, reframe history (opt-in), SOC2-lite security page | Publish 3 case studies (even anonymized) |
| 5 | Docs, SDKs (Python/TS), self-host Docker, reliability hardening | Launch on Product Hunt + r/LocalLLaMA + relevant Discord/Slack |
| 6 | Pricing experiments, annual plan, first "Refusal Report" for a security client | Hit the 30-day gate below |

**30-day go/no-go gate:** ≥8 recorded interviews with affected teams, ≥30 waitlist emails,
≥3 paying accounts (any price), ≥1 customer who ran real traffic ≥3 days. If not: pivot
the same engine into the narrower high-WTP service — "Refusal Due Diligence" report for
security firms (one-off $499) — before writing more software.

## 8. Customer validation strategy

- **Source**: every HN thread cited in `MARKET_RESEARCH.md` contains named people who
  hit this exact problem in public (HN usernames/X links). Reach out one at a time:
  *"I built a refusal scanner because of your tokenizer post — can I run your blocked
  prompt and send you a one-page report? No signup."*
- **Concierge test**: for 10 volunteers, take 5 blocked prompts each, produce risk
  breakdown + honest reframes + recommended fallback route; ask "would you pay $29/mo to
  have this at the API layer?" and "what would it replace?"
- **Waitlist + pricing test**: landing page with $29/$99/$299 cards and a "Reserve
  founders price $19/mo" button (Lemon Squeezy payment link); count clicks per price.
- **Landing-page copy test**: "guardrail failover" vs "refusal measurement" headline.
- **Falsification**: if 70% of interviewees say "we just switch to DeepSeek manually and
  don't care to log it", the pain is too thin → stop and keep the scan tool as a lead magnet.
- **Success metrics**: 30 waitlist / 8 interviews / 3 payers in 30 days; activation =
  first 100 routed requests inside 48h.

## 9. Marketing & sales strategy

**Message:** "A provider's policy update should never silently break your product."
Lead with the evidence (their own stories), not the technology.

- **Launch artifacts:** open-source core (Apache/MIT) + the *Refusal Index Dec 2026* report
  (60 prompts × 8 models). This is a story HN will upvote because it is the front page's
  own topic with data instead of complaints.
- **Channels (ranked):** GitHub/HN Show HN → SEO ("why does Claude refuse X", "model
  refusal fallback", "LLM gateway failover") → r/LocalLLaMA, r/ClaudeAI, DevOps/security
  Slack & Discords → X/LinkedIn posts by refusals and outputs → partnerships with small
  AI agencies who hit refusals for clients (20% referral for 12 months).
- **Direct sales (Team plan):** list 30 small AI product teams / security shops with
  public refusal complaints; 10-minute demo: paste their own refused prompt into Radar,
  show failover in the simulator, offer free 30-day trial with their BYOK key.
- **Content engine:** weekly "Refusal Watch" — what changed in provider guardrails this
  week, measured with our fixed prompt set. Cheap to produce from an automated runner,
  makes us the category's publication, and every post is a landing page for the product.
- **First 10 customers path:** (1) 3 from the Dec 2026 HN threads as design partners
  (free for 30 days, store their quotes); (2) 4 from Show HN + GitHub; (3) 3 from direct
  outreach to security consultancies. Charge the $19 founders plan from customer #4 onward.
- **Do not** sell against the provider; pitch "we make your provider's guardrails visible
  and give your team a second route", so procurement doesn't read it as a bypass tool.

## 10. Launch plan (step by step)

1. Day 1–2: harden this app → live proxy + BYOK + tests; publish repo; add SECURITY.md and
   acceptable-use policy (no harmful use, no jailbreaks).
2. Day 3–5: build Refusal Index v1 runner; run with trial keys from each provider; write
   the report; publish landing page waiting list.
3. Day 6–7: post Show HN (title: "Show HN: We measured 8 models on 60 legitimate prompts —
   here's what they refuse") and the report; reply with the Radar demo link.
4. Day 8–21: 10 interviews (concierge reports), 15 outreach emails, waitlist nurture;
   ship alerts + chain UI; charge first founders.
5. Day 22–30: publish 2 case notes; launch Team plan; measure the go/no-go gate above.
6. After gate: annual plan, self-host license, partnerships, "Refusal Watch" weekly.

## 11. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Providers reduce false positives / add failover | Sell *portability + policy telemetry + evidence*; move up to enterprise compliance export; keep OpenRouter/LiteLLM integration so the product survives as a layer. |
| "Bypass tool" perception | Strict acceptable-use policy; the engine only reframes benign, authorized work and flags genuine high-risk prompts for human review; never generates jailbreaks; partner with provider programs. |
| Trust: proxy sees prompts | Self-host/OSS core; BYOK; prompts hashed by default, only categories stored; transparent data policy; no training on customer data. |
| Low moat / fast follower | Benchmark brand + open-source community + speed; continuous policy-profile freshness; lock-in through workflow history/alerts, not data hostage-taking. |
| Refusal classifier errors | Deterministic detectors + user-tunable phrases; never suppress the original response; show confidence. |
| Platform API changes | Abstract providers (OpenAI-compatible is the standard); tests per adapter; health checks. |
| Solo founder bandwidth | Narrow MVP; no billing until 3 payers; no enterprise features until asked. |

## 12. Roadmap to $10k MRR

- **Months 1–2:** Radar + live failover + alerts; 30 design partners; Refusal Index v1.
- **Months 3–4:** Team workspace, Slack/email alerts, usage billing; 25 paying accounts;
  weekly Refusal Watch; 2 consulting partnerships.
- **Months 5–6:** SDKs + docs; enterprise self-host license; benchmark subscription
  ($49/mo per seat for compliance/security teams); 60 accounts.
- **Months 7–12:** 200 accounts @ ~$55 avg + 4 self-host licenses = ~$11–12k MRR; hire no
  one; optionally expand into "AI provider due diligence" reports (same data asset).

## 13. Assumptions to challenge

- That teams with unattended AI workloads will trust a small proxy (self-host option is
  the hedge; test with 30-day trials).
- That refusal rates are high enough inside real production traffic to trigger alerts (the
  Index and design partners measure this; if production refusal rates are <0.5%, alerts are
  a nice-to-have and the product must lead with the audit/benchmark instead).
- That at least 3 of the public complainants convert to paying (untested; the 30-day gate
  decides).
- Pricing: benchmarked against developer tools ($29–$299), not verified by a paid customer.
