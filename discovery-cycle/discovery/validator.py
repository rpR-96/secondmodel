"""Stage 2 — Problem Validator.

Turns a pile of signals into a verdict with named checks and a 0-100 score.
Every component is a transparent count of phrases actually present in the
evidence, so a human can re-check the call by reading the cited links.
"""
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import vocab

WEIGHTS = {
    "recurrence": 25,
    "severity": 20,
    "willingness_to_pay": 20,
    "momentum": 15,
    "solvability": 10,
    "gap": 10,
}

RECENT_DAYS = 180   # matches the hunter's default window
FRESH_DAYS = 90     # "posted this quarter"


def parse_date(value):
    """Parse ISO-8601 (HN) or RFC-822 (Google News) dates. Returns aware UTC or None."""
    s = str(value or "").strip()
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = parsedate_to_datetime(s)
        except (TypeError, ValueError, IndexError):
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc)


def age_days(item, now=None):
    """Days between an evidence item's date and now, or None when undated."""
    d = parse_date(item.get("date"))
    if d is None:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - d).total_seconds() / 86400.0)


def _is_fresh(item, now):
    age = age_days(item, now)
    if age is not None:
        return age <= RECENT_DAYS
    return bool(item.get("recent"))


def _age_key(item, now):
    age = age_days(item, now)
    if age is not None:
        return age
    return 0.0 if item.get("recent") else 1e6


def _terms(pattern, texts):
    found = {}
    for t in texts:
        for m in pattern.finditer(t):
            key = m.group(0).lower().strip()
            found.setdefault(key, 0)
            found[key] += 1
    return sorted(found)


def _groups(groups, texts):
    out = {}
    for name, pattern in groups.items():
        hits = []
        for t in texts:
            hits.extend(m.group(0).lower() for m in pattern.finditer(t))
        if hits:
            out[name] = sorted(set(hits))
    return out


def evaluate(evidence, theme=None):
    """Score a theme's evidence. Returns a JSON-serialisable dict."""
    evidence = evidence or []
    pain = [e for e in evidence if e.get("type") == "pain"]
    change = [e for e in evidence if e.get("type") == "change"]
    texts = [e.get("text") or "" for e in evidence]
    titles = [e.get("title") or "" for e in evidence]
    all_text = texts + titles

    now = datetime.now(timezone.utc)
    cost_groups = _groups(vocab.COST_GROUPS, all_text)
    wtp_terms = _terms(vocab.WTP_TERMS, all_text)
    strong_terms = _terms(vocab.STRONG_WTP_TERMS, all_text)
    weak_terms = _terms(vocab.WEAK_WTP_TERMS, all_text)
    momentum_terms = _terms(vocab.MOMENTUM_TERMS, all_text)
    solv_terms = _terms(vocab.SOLVABILITY_TERMS, all_text)
    gap_terms = _terms(vocab.GAP_TERMS, all_text)

    # Evidence quality: recent vs old, repeated vs one-off, buying intent vs discussion.
    fresh = [e for e in evidence if _is_fresh(e, now)]
    fresh_90 = []
    for e in evidence:
        age = age_days(e, now)
        if (age is not None and age <= FRESH_DAYS) or (age is None and _is_fresh(e, now)):
            fresh_90.append(e)
    stale = [e for e in evidence if e not in fresh]
    recent_share = round(len(fresh) / len(evidence), 2) if evidence else 0.0
    fresh_90_share = round(len(fresh_90) / len(evidence), 2) if evidence else 0.0

    # One person posting many complaints is not the same as many people complaining.
    pain_voices = sorted({((e.get("author") or "").strip().lower() or "anon:" + str(e.get("id"))) for e in pain})
    strong_items = [e for e in evidence if vocab.STRONG_WTP_TERMS.search((e.get("title") or "") + " " + (e.get("text") or ""))]
    weak_items = [e for e in evidence if vocab.WEAK_WTP_TERMS.search((e.get("title") or "") + " " + (e.get("text") or ""))]

    if len(pain_voices) >= 2:
        repetition = "repeated complaint (%d voices)" % len(pain_voices)
    elif len(pain) >= 2:
        repetition = "one person complaining %d times" % len(pain)
    elif len(pain) == 1:
        repetition = "one-off post"
    else:
        repetition = "no first-hand complaint"
    share = len(fresh) / len(evidence) if evidence else 0.0
    if not evidence:
        freshness = "no evidence"
    elif share >= 0.6:
        freshness = "mostly recent"
    elif share >= 0.25:
        freshness = "mixed"
    else:
        freshness = "mostly old"
    if strong_items:
        buying = "buying intent in %d item(s)" % len(strong_items)
    elif weak_terms:
        buying = "general discussion only (tools/services mentioned)"
    else:
        buying = "no spending language"

    # Recurrence: distinct voices matter. Repeating one person's post earns little.
    if len(pain_voices) >= 2:
        recurrence = 7 * min(len(pain), 3) + 3 * min(len(change), 4)
    else:
        recurrence = 4 * min(len(pain), 1) + 3 * min(len(change), 4)
    recurrence = min(WEIGHTS["recurrence"], recurrence)
    severity = min(WEIGHTS["severity"], 5 * len(cost_groups))
    # Willingness to pay: explicit buying intent weighs more than mentioning tools in general.
    wtp = min(WEIGHTS["willingness_to_pay"], 6 * len(strong_items) + 2 * len(weak_terms))
    momentum = min(WEIGHTS["momentum"], 5 * len(momentum_terms))
    solvability = min(WEIGHTS["solvability"], 2 * len(solv_terms))
    gap = min(WEIGHTS["gap"], 4 * len(gap_terms))

    components = {
        "recurrence": recurrence,
        "severity": severity,
        "willingness_to_pay": wtp,
        "momentum": momentum,
        "solvability": solvability,
        "gap": gap,
    }
    score = sum(components.values())

    urls = {e.get("url") for e in evidence if e.get("url")}
    sources = sorted({e.get("source") for e in evidence if e.get("source")})

    checks = {
        "real": len(urls) >= 2 and (len(pain) + len(change)) >= 2,
        "recurring": (len(pain_voices) >= 2 and len(pain) >= 2) or (len(pain) >= 1 and len(change) >= 2),
        "repeated": len(pain_voices) >= 2,
        "costly": severity >= 5,
        "worth_paying": wtp >= 5,
        "solvable": solvability >= 4,
        "timely": momentum >= 5 or recent_share >= 0.4,
    }

    if score >= 60 and all(checks.values()):
        verdict = "validated"
    elif score >= 45 and checks["real"]:
        verdict = "promising"
    else:
        verdict = "rejected"

    explanations = {
        "real": "needs at least 2 independent links of evidence",
        "recurring": "needs 2+ pain posts, or 1 pain post plus 2 change signals",
        "repeated": "only one person has described this complaint; look for a second voice",
        "costly": "no time/money/risk/emotion language matched",
        "worth_paying": "no payment, hiring or pricing language matched",
        "solvable": "little sign the work is document/spreadsheet/queue-shaped",
        "timely": "no change language and few recent items",
    }
    missing = [explanations[k] for k, ok in checks.items() if not ok]
    if score < 45:
        missing.append("total score %d is below the 45 threshold" % score)

    return {
        "score": score,
        "verdict": verdict,
        "components": components,
        "checks": checks,
        "missing": missing,
        "counts": {
            "evidence": len(evidence),
            "pain": len(pain),
            "change": len(change),
            "recent": len(fresh),
            "recent_share": recent_share,
            "fresh_90": len(fresh_90),
            "fresh_90_share": fresh_90_share,
            "stale": len(stale),
            "pain_voices": len(pain_voices),
            "sources": sources,
        },
        "quality": {
            "fresh": len(fresh),
            "fresh_90": len(fresh_90),
            "stale": len(stale),
            "recent_share": recent_share,
            "fresh_90_share": fresh_90_share,
            "freshness": freshness,
            "pain_voices": pain_voices,
            "threads": len(urls),
            "repetition": repetition,
            "strong_wtp_items": len(strong_items),
            "weak_wtp_items": len(weak_items),
            "buying": buying,
        },
        "matched": {
            "cost_groups": cost_groups,
            "wtp": wtp_terms,
            "strong_wtp": strong_terms,
            "weak_wtp": weak_terms,
            "momentum": momentum_terms,
            "solvability": solv_terms,
            "gap": gap_terms,
        },
    }


def top_evidence(evidence, limit=6):
    """Evidence worth showing a human: pain first, freshest first, popular first."""
    now = datetime.now(timezone.utc)
    ev = sorted(
        evidence or [],
        key=lambda e: (0 if e.get("type") == "pain" else 1, _age_key(e, now), -(e.get("points") or 0)),
    )
    return ev[:limit]
