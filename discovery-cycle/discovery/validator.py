"""Stage 2 — Problem Validator.

Turns a pile of signals into a verdict with named checks and a 0-100 score.
Every component is a transparent count of phrases actually present in the
evidence, so a human can re-check the call by reading the cited links.
"""
import re

from . import vocab

WEIGHTS = {
    "recurrence": 25,
    "severity": 20,
    "willingness_to_pay": 20,
    "momentum": 15,
    "solvability": 10,
    "gap": 10,
}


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

    cost_groups = _groups(vocab.COST_GROUPS, all_text)
    wtp_terms = _terms(vocab.WTP_TERMS, all_text)
    momentum_terms = _terms(vocab.MOMENTUM_TERMS, all_text)
    solv_terms = _terms(vocab.SOLVABILITY_TERMS, all_text)
    gap_terms = _terms(vocab.GAP_TERMS, all_text)

    # Recurrence: distinct pain posts (max 21) plus change signals (max 12).
    recurrence = min(WEIGHTS["recurrence"], 7 * min(len(pain), 3) + 3 * min(len(change), 4))
    severity = min(WEIGHTS["severity"], 5 * len(cost_groups))
    wtp = min(WEIGHTS["willingness_to_pay"], 5 * len(wtp_terms))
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
    recent = [e for e in evidence if e.get("recent")]
    recent_share = round(len(recent) / len(evidence), 2) if evidence else 0.0
    sources = sorted({e.get("source") for e in evidence if e.get("source")})

    checks = {
        "real": len(urls) >= 2 and (len(pain) + len(change)) >= 2,
        "recurring": len(pain) >= 2 or (len(pain) >= 1 and len(change) >= 2),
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
        "costly": "no time/money/risk/emotion language matched",
        "worth_paying": "no payment/hiring/software language matched",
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
            "recent": len(recent),
            "recent_share": recent_share,
            "sources": sources,
        },
        "matched": {
            "cost_groups": cost_groups,
            "wtp": wtp_terms,
            "momentum": momentum_terms,
            "solvability": solv_terms,
            "gap": gap_terms,
        },
    }


def top_evidence(evidence, limit=6):
    """Evidence worth showing a human: pain first, recent first."""
    ev = sorted(
        evidence or [],
        key=lambda e: (0 if e.get("type") == "pain" else 1, 0 if e.get("recent") else 1, -(e.get("points") or 0)),
    )
    return ev[:limit]
