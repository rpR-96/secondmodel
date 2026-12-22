# Market Research: 10 Emerging Problems (as of 22 Dec 2026)

Method: scanned the Hacker News front page and Algolia Ask/Show archive for 2025–2026,
cross-checked regulatory topics against Google News RSS. Sources are cited as HN item IDs
(`news.ycombinator.com/item?id=…`) and headline/date where from news. Nothing here is a
*finding of demand* — it is qualitative signal. Validation status is marked on every row.

Evidence date: **22 December 2026**. The dominant signal in the tech world this week is
**frontier-model over-refusal**: five of the top 16 HN stories are about legitimate work
being blocked by safety layers, and one is about cancelling a subscription over it.

---

## 1. AI guardrail over-refusal is breaking professional work and production AI pipelines

**Who:** security researchers / pentesters, app developers running security audits,
genealogists, mathematicians, ML engineers, AI product teams with automated workloads.
**Evidence (Dec 2026):**
- "I can't give you that tokenizer" — 2,412 pts, 678 comments (HN 50999227). Claude Opus 5.6
  refused to write a basic BPE tokenizer after Anthropic's expanded research safeguards.
- "Claude won't finish an XSS audit on my own website without 'Defense Access'" — 1,051 pts
  (HN 51002442). Commenters report refusals on local WASM debugging, router patches,
  reverse-engineering projects; "Codex has been this annoying for many months now, I can't
  sec review my own code with it."
- "Anthropic and Opus 5.6 safeguards block researching your own family tree" — 625 pts
  (HN 51000903). Multiple "blocked 5 times in 5 hours" reports, on crash-dump debugging,
  VAT-number edits, server config.
- "I'm canceling my Anthropic Max subscription" — 731 pts (HN 51002983); "Ask HN: Where did
  you move to from Claude Code" (665 pts).
- News: "Artificial Analysis Flags AI Over-Refusal" (Dec 19); "Expanding our safeguards on
  AI research" — Anthropic (Dec 19); "Claude Blocks Game Clones" (Oct 31);
  "Hugging Face uses open-weights GLM to battle attacker after commercial frontier model
  refusal" (Jul 20); "Why is Claude refusing cryptography and math questions?" (Dec 8).

**Frequency:** daily for affected users; for production teams it is an outage-class risk:
"Can you imagine putting a workload in production based on Anthropic models and then one
day they just start randomly refusing to do it every now and then?"
**Pain:** blocked deliverables, lost hours, cancelled $100–$200/mo plans, wasted API spend
(one report: $737 in a session that ended in refusal).
**Today's workaround:** manually rotate to another subscription / open-weight model
(DeepSeek, Kimi, GLM, Qwen); prompt-craft; "CVP"/"Defense Access" programs; disable agents.
**Why inadequate:** guardrails change overnight with each model release; no systematic
detection, failover, or telemetry; manual switching doesn't work inside an API pipeline.
**Who pays:** AI product teams and agencies with automated workloads on frontier APIs;
security consultancies; regulated-domain AI builders.
**Trend:** growing fast; the topic went mainstream between Dec 8 and Dec 22, 2026.
**Solo-feasible:** yes — an OpenAI-compatible proxy is a few hundred lines; BYOK removes
capex. Key risk: trust (sees prompts) → mitigated by open source + self-host.

## 2. EU/UK e-invoicing mandates are pushing SMBs and niche software vendors into a validation gap

**Who:** SMBs, accountants, and the long tail of vertical invoicing/ERP tools.
**Evidence:**
- HN "Ask HN: How are you preparing for PEPPOL?" — 67 pts, 76 comments (HN 42777669):
  "Access to the PEPPOL network is not free… they all seem complex and expensive."
  Commenters noted the thread was already the #2 search result for "PEPPOL" — thin
  consumer-facing information. A founder of a freelancer/SME SaaS: "Basic invoicing tools
  that offer PDF are not sufficient anymore… the economics of doing [an access point] for
  a single person doesn't make sense."
- News (2026): Germany clarifies e-invoicing rules ahead of January 2027 deadline (Oct 20);
  Poland KSeF 2027 final implementation stage (Nov 18); France publishes updated technical
  standards (Dec 17); UK Budget 2026 e-invoicing roadmap and 2029 mandate; Croatia ends B2B
  penalty freeze (Nov 20); "Germany's e-invoice paradox: is a failed invoice still a valid
  VAT invoice?" (Nov 2); "The end of PDF invoices is approaching" (Nov 24).
**Pain:** cryptic XML validation errors, rejected invoices, uncertainty about which standard
applies (EN 16931 / UBL / CII / Factur-X / local profiles), access-point cost.
**Who pays:** SMBs (per invoice / per seat) and small SaaS vendors (API calls).
**Trend:** deadline-driven and expanding country by country.
**Solo-feasible:** validation/repair is feasible; being an access point is not (audit +
certification). Legal-accuracy risk is real.

## 3. Late B2B payments: chasing overdue invoices is manual and awkward for SMBs

**Who:** SMB owners, freelancers, agencies. **Evidence:** HN "Ask HN: How do you handle
clients who don't pay on time?" — 39 pts, 50 comments (HN 47638685). OP: chasing is
"manual, awkward, and nobody has a good system"; WhatsApp "gets read, gets replies — but
it's completely manual." Commenters describe net-30 + auto-reminder + manual WhatsApp.
**Why inadequate:** accounting auto-reminders get ignored; WhatsApp works but is manual;
relationship weight stops escalation. **Who pays:** SMBs/freelancers. **Trend:** stable
(buyers exist forever, late-payment rules tighten in EU). **Solo-feasible:** yes, but
WhatsApp Business API onboarding, message quality and incumbents (Chaser, Upflow, QBO/Xero
built-ins) make differentiation hard.

## 4. Payment-processor account closures are opaque and existential for small merchants

**Who:** small online merchants and "high-risk-looking" SaaS. **Evidence:** "Ask HN:
Stripe closed us after one $1,500 invoice and never asked for evidence" — 182 pts, 88
comments (HN 50510042); commenters report 4.5k losses and appeal rejections. **Today's
workaround:** dashboard appeals, public escalation, switching processors. **Why inadequate:**
risk decisions are black-box; no pre-flight review; tiny businesses have no compliance
staff. **Solo-feasible:** only as an audit/playbook service; recurring WTP uncertain.

## 5. AI subscription and tool sprawl costs

**Who:** SMBs and dev teams paying for several AI plans. **Evidence:** HN 51002983
(cancelling Max), HN 51002896 "Where did you move to from Claude Code" (665 pts).
**Market:** spend-management tools exist (enterprise-first); a solo tool would be a
seat-audit utility, hardly a moat. **Verdict:** real but crowded, weak defensibility.

## 6. Teams cannot trust AI-generated code, and security review is being blocked

**Who:** engineering teams. **Evidence:** HN "Teams using AI – how do you prevent it from
breaking your codebase?" (40 pts, 57 comments, 42701745); "Anyone struggling to get value
out of coding LLMs?" (345 pts, 44095189); "Anyone else struggling with AI and work?" (48225837).
**Verdict:** large, but CI code-review/SAST is a crowded enterprise category (CodeRabbit,
Greptile, Snyk, Semgrep) with long sales cycles — poor fit for a solo start.

## 7. AI agent observability and evals

**Who:** teams running agents / local models. **Evidence:** HN Show HN "Forge – Guardrails
take an 8B model from 53% to 99% on agentic tasks" (687 pts, 48192383); "Upload your agent
logs to accelerate open-source LLM research" (843 pts, 50996047). **Verdict:** growing
market but very crowded (Langfuse, Braintrust, LangSmith), and the solo angle is weak.

## 8. US-expats' cross-border tax filing with US investments

**Who:** Americans abroad with US brokerage accounts. **Evidence:** HN 45500937 comment:
"I would pay $1–2k a year for a service like that" (TurboTax-quality, dual filing).
**Verdict:** high willingness to pay, but needs licensed tax expertise, seasonal revenue and
professional liability — not a software-only solo start.

## 9. AI-slop filtering for communities and reviews

**Who:** readers, platforms. **Evidence:** HN 45500937 ("spam filter for AI content on
Reddit"); AI-detection mentions in HN 50510042 comments. **Verdict:** weak willingness to
pay from consumers; detectors are unreliable and contested. Reject.

## 10. Small-business phone calls and appointment reschedule sync

**Who:** local service businesses. **Evidence:** HN 46218455 (phone calls), 46512745
(appointment reminders; "the real problem is managing cancellations and reschedules").
**Verdict:** real pain but crowded (AI receptionists, vertical CRMs) and sales-heavy.

---

## Opportunity scoring (0–100, weights in brackets)

| # | Problem | Severity /20 | WTP /20 | Market /15 | Ease /15 | Moat /10 | Revenue /10 | Scale /10 | **Total** |
|---|---------|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | AI over-refusal / guardrail resilience | 18 | 15 | 14 | 12 | 6 | 7 | 9 | **81** |
| 2 | E-invoicing validation & repair for SMBs | 18 | 17 | 14 | 8 | 5 | 7 | 8 | **77** |
| 3 | Late-payment recovery (WhatsApp-first) | 14 | 12 | 11 | 10 | 4 | 6 | 7 | **64** |
| 6 | AI-code review / trust | 14 | 14 | 14 | 5 | 3 | 6 | 7 | **63** |
| 5 | AI subscription spend audit | 11 | 11 | 12 | 10 | 4 | 6 | 6 | **60** |
| 10 | SMB call handling / reschedule sync | 12 | 13 | 10 | 8 | 3 | 6 | 6 | **58** |
| 4 | Payment-processor closure defense | 13 | 11 | 9 | 10 | 4 | 5 | 5 | **57** |
| 7 | Agent observability / evals | 12 | 13 | 13 | 8 | 3 | 6 | 8 | **63** |
| 8 | US-expats' cross-border tax filing | 15 | 17 | 8 | 4 | 6 | 8 | 5 | **63** |
| 9 | AI-slop filter | 7 | 4 | 8 | 9 | 3 | 3 | 4 | **38** (reject) |

## Top 3

1. **#1 — Guardrail-aware failover for AI workloads (81).** Highest severity + perfect
   timing; cheapest to build; public distribution (HN/GitHub). Weak moat → must build brand
   and data early.
2. **#2 — E-invoicing validator/fixer for SMBs (77).** Highest WTP (mandates, fines) but
   harder for a solo builder (domain rules, legal accuracy) and big compliance vendors
   already sell to the mid-market.
3. **#3 — Late-payment recovery via WhatsApp (64).** Simple, durable, but crowded and
   integration-heavy.

`#6/#7/#8` all score 63: strong pain, but either enterprise sales (6, 7) or licensed
expertise (8) block a solo start.

## Decision

**Build #1: SecondModel — guardrail-aware failover for AI workloads.**
Full plan in [`BUSINESS_PLAN.md`](./BUSINESS_PLAN.md). Working MVP in this folder.

### What the evidence does NOT prove
- No customer interviews, no paid pre-orders, no revenue yet. All demand signal is public
  complaints and comment threads (high volume, self-selected audience).
- Provider refusal behavior can change at any release; the product must therefore sell
  *portability and telemetry*, not "beating one vendor's rules".
- I could not query Reddit (403 from this workspace) or run live provider APIs (no keys),
  so cross-community and live-refusal data remain unverified.
