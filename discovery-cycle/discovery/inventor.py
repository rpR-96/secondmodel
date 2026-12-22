"""Stage 3 — Solution Inventor.

Turns a validated (or promising) problem into a concrete solution spec: name,
form, wedge, pricing, why-now and the one experiment that would kill it.
Deterministic and offline: theme playbook + evidence signals in, solution out.
"""

NAME_SEEDS = {
    "ai_overrefusal": "SecondModel",
    "e_invoicing": "InvoiceGuard",
    "late_payment": "ChaseMate",
    "processor_closures": "AppealKit",
    "ai_spend": "StackTrim",
    "ai_code_review": "DiffSentry",
    "agent_evals": "ReplayBench",
    "ai_slop": "SlopFilter",
    "smb_phone": "CallBack",
    "expat_tax": "ExpatPack",
    "manual_data": "RowHand",
    "compliance_questionnaires": "AnswerVault",
    "grant_writing": "GrantLoop",
}


def _why_now(validation):
    m = validation.get("matched") or {}
    terms = (m.get("momentum") or [])[:4]
    recent = (validation.get("counts") or {}).get("recent_share", 0)
    parts = []
    if terms:
        parts.append("change language in evidence: " + ", ".join(terms))
    parts.append("%d%% of evidence is recent (<= 180 days)" % int(round(recent * 100)))
    return "; ".join(parts)


def invent(theme, validation, fit=None, competition=None):
    """Build the solution spec for one theme + its validation result."""
    tid = theme["id"]
    name = NAME_SEEDS.get(tid, theme["label"])
    features = list(theme.get("features") or [])
    tiers = [{"name": n, "price": p, "includes": i} for n, p, i in (theme.get("pricing") or [])]
    wedge = features[0] if features else "A one-workflow tool that removes the manual step"
    counts = validation.get("counts") or {}
    m = validation.get("matched") or {}
    gap_terms = (m.get("gap") or [])[:3]
    competition = competition or {}
    fit = fit or {}

    value_prop = "For %s: %s removes the %s pain%s" % (
        theme.get("customer", "the target customer"),
        name,
        theme["label"].lower(),
        (" that people describe as: " + ", ".join(gap_terms)) if gap_terms else "",
    )

    # Safeguards: human-reviewed, personal, capped outreach. Nothing is sent automatically.
    experiment = {
        "name": "Witness outreach + concierge",
        "hypothesis": "At least 3 of 20 people who publicly described this problem will reply, and 1 will describe a budget.",
        "steps": [
            "Read the witnesses listed in outreach.md and draft one short, personal message per person that references their own post.",
            "A human reviews and edits each draft before anything is sent; the tool never sends messages itself.",
            "Send at most 5 first-contact messages per day, one per person, never in bulk.",
            "Ask two questions: what does this cost you today, and what have you tried?",
            "Offer a manual done-for-you run for the first 2 who answer (concierge, no code).",
            "Ask for a paid pilot ($99 or equivalent) before building anything else.",
        ],
        "pass": "3 replies and 1 paid pilot (or a clear 'we have budget') within 7 days.",
        "kill": "Fewer than 2 replies in 7 days -> fix the wording, then park the theme for the next cycle.",
    }

    return {
        "theme_id": tid,
        "name": name,
        "label": theme["label"],
        "form": theme.get("form", "SaaS"),
        "customer": theme.get("customer", ""),
        "value_prop": value_prop,
        "wedge": wedge,
        "features": features,
        "pricing": tiers,
        "pricing_note": "Start with middle tier as default anchor; offer a paid pilot instead of free trials while < 5 paying customers.",
        "moat": theme.get("moat", ""),
        "risks": list(theme.get("risks") or []),
        "why_now": _why_now(validation),
        "evidence": {
            "score": validation.get("score"),
            "verdict": validation.get("verdict"),
            "pain": counts.get("pain", 0),
            "change": counts.get("change", 0),
            "sources": counts.get("sources", []),
            "quality": validation.get("quality") or {},
        },
        "founder_fit": fit,
        "competition": competition,
        "first_experiment": experiment,
    }
