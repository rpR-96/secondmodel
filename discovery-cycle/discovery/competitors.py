"""Competitor check: who already sells a fix, at what price, what buyers complain about, what gap remains.

PRODUCTS / GAPS are a curated knowledge base. Names and pricing notes are approximate
(checked 2026-12); verify current pricing on the vendor's site before quoting it to a
customer. Reviews are real public comments fetched from Hacker News Algolia at run time,
so they only appear when the network is available.
"""
import datetime
import html
import json
import re
import urllib.parse
import urllib.request

CHECKED_ON = "2026-12"
REVIEW_WINDOW_DAYS = 365
REVIEWS_PER_PRODUCT = 3
LIVE_PRODUCTS = 2          # only the two best-known products are searched live
SATURATION_BASE = {"empty": 50, "thin": 80, "competitive": 60, "crowded": 40}

GAP_PATTERNS = [re.compile(p, re.I) for p in [
    r"still no \w+", r"alternative to \w+", r"nothing (?:does|works|fits|handles)",
    r"does(?:n'?t| not) (?:do|handle|support|exist)", r"no (?:tool|software|app|service) (?:does|for|that)",
    r"wish (?:there was|it|someone)", r"overkill", r"too expensive", r"gap in the market",
]]

# theme_id -> {"gap": one-paragraph gap, "products": [{"name", "pricing", "complaint"}]}
KB = {
    "ai_overrefusal": {
        "gap": "Gateways sell failover and routing, but few treat safety refusals as a separate, auditable routing signal with per-request logs.",
        "products": [
            {"name": "OpenRouter", "pricing": "usage-based markup + free BYOK tier", "complaint": "routing and fallbacks; refusal handling is basic"},
            {"name": "Portkey", "pricing": "free tier, paid from ~$49/mo", "complaint": "config-heavy; refusal logic is DIY"},
            {"name": "LiteLLM", "pricing": "open source, paid proxy tier", "complaint": "generic fallbacks, no refusal policy"},
            {"name": "Helicone", "pricing": "free tier, usage-based paid", "complaint": "observability-first; routing is secondary"},
            {"name": "Not Diamond", "pricing": "usage-based", "complaint": "picks the best model, not how to handle a refusal"},
        ],
    },
    "e_invoicing": {
        "gap": "Big suites cover mandate countries; small cross-border freelancers and accounting firms stuck on manual PEPPOL mapping have no cheap path.",
        "products": [
            {"name": "Avalara", "pricing": "enterprise quote", "complaint": "expensive, slow onboarding"},
            {"name": "Storecove", "pricing": "per-document / subscription", "complaint": "built for developers, not end businesses"},
            {"name": "Sovos", "pricing": "enterprise quote", "complaint": "overkill for small firms"},
            {"name": "Zoho Books", "pricing": "included in paid plans", "complaint": "only covers some countries and formats"},
            {"name": "QuickBooks", "pricing": "included in paid plans", "complaint": "limited e-invoicing coverage"},
        ],
    },
    "late_payment": {
        "gap": "Reminder tools all plug into major accounting platforms and send template emails; thin-margin SMBs and freelancers who are not on Xero or QuickBooks are underserved.",
        "products": [
            {"name": "Chaser", "pricing": "per month, quote", "complaint": "priced for established finance teams"},
            {"name": "Upflow", "pricing": "free tier, paid per month", "complaint": "needs a real billing system"},
            {"name": "Invoiced", "pricing": "free tier, paid per month", "complaint": "replaces billing rather than nudging it"},
            {"name": "Satago", "pricing": "free tier, paid per month", "complaint": "UK-focused, accounting integrations required"},
            {"name": "Paidnice", "pricing": "per month", "complaint": "Xero/QuickBooks only"},
        ],
    },
    "processor_closures": {
        "gap": "No product helps a small business assemble an honest appeal or find an alternative processor after a frozen account; only brokers who charge setup fees.",
        "products": [
            {"name": "Soar Payments", "pricing": "merchant account setup and per-transaction fees", "complaint": "a high-risk broker, not an appeal helper"},
            {"name": "Durango Merchant Services", "pricing": "merchant account setup and per-transaction fees", "complaint": "sales-led, high fees"},
            {"name": "Stripe", "pricing": "per-transaction fees", "complaint": "the original processor; not an intermediary"},
            {"name": "PayPal", "pricing": "per-transaction fees", "complaint": "not an appeal channel"},
        ],
    },
    "ai_spend": {
        "gap": "Enterprise FinOps tools price for large cloud bills; small teams shipping LLM features have no cheap per-project cost view and anomaly alert.",
        "products": [
            {"name": "Vantage", "pricing": "free tier, paid per month", "complaint": "cloud billing focused"},
            {"name": "Finout", "pricing": "enterprise quote", "complaint": "enterprise pricing"},
            {"name": "CloudZero", "pricing": "enterprise quote", "complaint": "enterprise pricing"},
            {"name": "Helicone", "pricing": "free tier, usage-based paid", "complaint": "observability, cost is a side view"},
            {"name": "Portkey", "pricing": "free tier, paid from ~$49/mo", "complaint": "gateway with budget caps"},
        ],
    },
    "ai_code_review": {
        "gap": "Review bots are cheap and everywhere, but teams complain about noise: teams need triage/ranking of bot comments rather than yet another comment bot.",
        "products": [
            {"name": "CodeRabbit", "pricing": "free for open source, paid per seat", "complaint": "noisy, many low-value comments"},
            {"name": "Qodo", "pricing": "free tier, paid per seat", "complaint": "broad suite, needs configuration"},
            {"name": "Graphite Diamond", "pricing": "free tier, paid per seat", "complaint": "pairing with Graphite stack"},
            {"name": "Greptile", "pricing": "paid per seat", "complaint": "repo-wide context is its pitch"},
            {"name": "GitHub Copilot review", "pricing": "bundled in paid Copilot plans", "complaint": "generic comments"},
        ],
    },
    "agent_evals": {
        "gap": "Evaluation platforms are built for ML engineers and priced per seat; small product teams shipping prompts have no lightweight way to run a fixed regression set on every release.",
        "products": [
            {"name": "Braintrust", "pricing": "free tier, paid per seat", "complaint": "built for larger ML teams"},
            {"name": "LangSmith", "pricing": "free tier, paid per seat", "complaint": "tied to the LangChain ecosystem"},
            {"name": "Langfuse", "pricing": "open source, paid cloud", "complaint": "self-host needed for cheap use"},
            {"name": "promptfoo", "pricing": "open source, paid cloud", "complaint": "CLI-first, config heavy"},
            {"name": "Arize Phoenix", "pricing": "open source, paid cloud", "complaint": "observability suite"},
        ],
    },
    "ai_slop": {
        "gap": "AI detectors are distrusted and trigger-happy; there is a gap for context-specific noise filters (e.g. inbound applications or review queues) that explain decisions instead of scoring 'AI-ness'.",
        "products": [
            {"name": "GPTZero", "pricing": "free tier, paid per month", "complaint": "false positives, students dispute results"},
            {"name": "Originality.ai", "pricing": "pay per credit", "complaint": "unreliable on short text"},
            {"name": "Copyleaks", "pricing": "paid per month, quote", "complaint": "enterprise-focused"},
            {"name": "Turnitin", "pricing": "institutional license", "complaint": "education only"},
            {"name": "Hive Moderation", "pricing": "API usage-based", "complaint": "enterprise moderation API"},
        ],
    },
    "smb_phone": {
        "gap": "AI receptionists exist for U.S. English-speaking trades; non-English-speaking local services and unusual call flows (multi-location, quote-heavy) are still poorly served.",
        "products": [
            {"name": "Smith.ai", "pricing": "per month + per call", "complaint": "human receptionists, per-call cost"},
            {"name": "Ruby", "pricing": "per month, quote", "complaint": "expensive for tiny businesses"},
            {"name": "AnswerConnect", "pricing": "per month, quote", "complaint": "U.S.-oriented"},
            {"name": "Dialpad AI", "pricing": "paid per seat", "complaint": "full phone system needed"},
            {"name": "OpenPhone", "pricing": "paid per seat", "complaint": "voicemail transcription only"},
        ],
    },
    "expat_tax": {
        "gap": "Filing software exists, but questions about a specific treaty position, a move year, or a freelancer with two countries' clients still end in a paid consultation; a plain-English triage tool is missing.",
        "products": [
            {"name": "MyExpatTaxes", "pricing": "per return", "complaint": "guided forms, not advice"},
            {"name": "Expatfile", "pricing": "per return", "complaint": "simple returns only"},
            {"name": "Greenback", "pricing": "per return, accounting add-ons", "complaint": "upsells to accounting"},
            {"name": "BrightTax", "pricing": "quote per return", "complaint": "human service, medium-high price"},
            {"name": "Sprintax", "pricing": "per return", "complaint": "student and nonresident focused"},
        ],
    },
    "manual_data": {
        "gap": "Big data-entry tools price per seat and need setup; small firms with one recurring document type (invoices, supplier PDFs, shipping lists) have no one to hand it to for a small monthly fee.",
        "products": [
            {"name": "Zapier", "pricing": "free tier, paid per month", "complaint": "no native document understanding; tasks add up"},
            {"name": "Make", "pricing": "free tier, paid per month", "complaint": "flow editor is steep for non-technical users"},
            {"name": "n8n", "pricing": "open source, paid cloud", "complaint": "needs self-hosting or technical setup"},
            {"name": "Docparser", "pricing": "paid per month, per document", "complaint": "template setup left to the customer"},
            {"name": "Rossum", "pricing": "enterprise quote", "complaint": "enterprise pricing"},
        ],
    },
    "compliance_questionnaires": {
        "gap": "Security-questionnaire platforms are priced for SaaS companies with security reviewers; freelancers and tiny vendors facing a 50-question spreadsheet from one client just need drafted answers from their own documents.",
        "products": [
            {"name": "Vanta", "pricing": "annual quote, often $10k+", "complaint": "compliance-led, expensive for small vendors"},
            {"name": "Drata", "pricing": "annual quote", "complaint": "needs a real security program"},
            {"name": "Conveyor", "pricing": "quote per month", "complaint": "sales-led"},
            {"name": "Loopio", "pricing": "enterprise quote", "complaint": "for sales proposal teams"},
            {"name": "SafeBase", "pricing": "enterprise quote", "complaint": "trust-center first"},
        ],
    },
    "grant_writing": {
        "gap": "Grant databases and AI writers target nonprofit grant teams; tiny nonprofits and solo founders applying to 1-2 grants a year have no affordable way to find the grant and draft the narrative.",
        "products": [
            {"name": "Instrumentl", "pricing": "paid per month", "complaint": "priced for grant teams"},
            {"name": "Grantable", "pricing": "free tier, paid per month", "complaint": "writing help only, no search"},
            {"name": "GrantStation", "pricing": "annual membership", "complaint": "database only"},
            {"name": "Submittable", "pricing": "paid per month", "complaint": "for funders receiving applications"},
            {"name": "GrantWatch", "pricing": "paywalled listings", "complaint": "listings only"},
        ],
    },
}

_STRIP = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


def _clean(text):
    text = html.unescape(_STRIP.sub(" ", text or ""))
    return _WS.sub(" ", text).strip()


def _mentions(text, name):
    return len(re.findall(r"\b" + re.escape(name) + r"\b", text or "", flags=re.I))


def products_for(theme_id):
    return list(KB.get(theme_id, {}).get("products", []))


def gap_for(theme_id):
    return KB.get(theme_id, {}).get("gap", "")


def saturation_of(count):
    if count <= 0:
        return "empty"
    if count < 3:
        return "thin"
    if count < 5:
        return "competitive"
    return "crowded"


def find_gap_evidence(evidence, limit=5):
    """Phrases in the evidence that point at a remaining gap."""
    found = []
    seen = set()
    for e in evidence or []:
        blob = ((e.get("title") or "") + " " + (e.get("text") or "")).replace("\n", " ")
        for rx in GAP_PATTERNS:
            m = rx.search(blob)
            if m:
                phrase = m.group(0).strip().lower()
                if phrase not in seen:
                    seen.add(phrase)
                    found.append({
                        "phrase": phrase,
                        "text": _clean(blob)[:220],
                        "url": e.get("url", ""),
                        "author": e.get("author", ""),
                        "date": e.get("date", ""),
                    })
                break
        if len(found) >= limit:
            break
    return found


def check(theme, evidence=None, reviews=None):
    """Offline competitor check: known products, mention counts, reviews, saturation and gap."""
    theme = theme or {}
    tid = theme.get("id", "")
    prods = products_for(tid)
    evidence = evidence or []
    reviews = list(reviews or [])
    blob = "\n".join(((e.get("title") or "") + " " + (e.get("text") or "")) for e in evidence)

    items = []
    mention_total = 0
    for p in prods:
        n = _mentions(blob, p["name"])
        mention_total += n
        items.append({
            "name": p["name"], "pricing": p["pricing"], "complaint": p["complaint"], "mentions": n,
        })

    sat = saturation_of(len(prods))
    gap_ev = find_gap_evidence(evidence)
    gap_score = SATURATION_BASE[sat] + 5 * min(len(gap_ev), 6)
    gap_score = max(10, min(95, gap_score))
    gap_text = gap_for(tid) or "No competitor map yet for this theme; check the market by hand before building."

    # Reviews that are already in the evidence (mentioning a known product).
    for e in evidence:
        text = _clean(((e.get("title") or "") + " " + (e.get("text") or "")))
        hit = next((p["name"] for p in prods if _mentions(text, p["name"])), None)
        if hit and len(reviews) < 8:
            reviews.append({
                "text": text[:240], "url": e.get("url", ""), "author": e.get("author", ""),
                "date": e.get("date", ""), "product": hit,
            })

    return {
        "theme_id": tid,
        "checked_on": CHECKED_ON,
        "products": items,
        "product_count": len(items),
        "mention_count": mention_total,
        "reviews": reviews[:8],
        "saturation": sat,
        "gap": gap_text,
        "gap_evidence": gap_ev,
        "gap_score": gap_score,
        "note": "Pricing is approximate; verify on the vendor's site before quoting.",
    }


def live_reviews(theme, days=REVIEW_WINDOW_DAYS, per_product=REVIEWS_PER_PRODUCT, timeout=10):
    """Fetch public HN comments about alternatives to the best-known products."""
    tid = (theme or {}).get("id", "")
    names = [p["name"] for p in products_for(tid)][:LIVE_PRODUCTS]
    since = int((datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).timestamp())
    out = []
    seen = set()
    for name in names:
        query = urllib.parse.urlencode({
            "query": '"%s" alternative' % name,
            "tags": "comment",
            "hitsPerPage": per_product,
            "numericFilters": "created_at_i>%d" % since,
        })
        url = "https://hn.algolia.com/api/v1/search_by_date?" + query
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception:
            continue
        for h in data.get("hits", []):
            oid = str(h.get("objectID", ""))
            if not oid or oid in seen:
                continue
            seen.add(oid)
            out.append({
                "text": _clean(h.get("comment_text") or "")[:240],
                "url": "https://news.ycombinator.com/item?id=%s" % oid,
                "author": h.get("author") or "",
                "date": h.get("created_at") or "",
                "product": name,
            })
    return out[:8]
