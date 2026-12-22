"""Founder fit: can one person with this profile realistically win this opportunity?

The profile below is the working assumption for *this* entrepreneur. Edit PROFILE
and FIT if your situation is different; every score is a transparent sum.
"""
import math

PROFILE = {
    "skills": "Python/automation, small web apps, LLM integration, data extraction",
    "budget": "under $100/month, no paid ads at the start",
    "time": "part-time; first paying customer wanted within 30 days",
    "reach": "build in public on HN/Reddit/X, direct replies to people already posting the problem",
    "path": "ship a narrow manual-first service or single-purpose tool before automating",
}

DEFAULT = {"skills": 3, "budget": 3, "time": 3, "reach": 3, "path": 3}

# Levels 1-5: 1 = realistically out of reach, 5 = clearly doable solo and fast.
# skills = can I build it; budget = affordability; time = how fast to first revenue;
# reach = can I find buyers who already post the problem; path = how clear the first narrow move is.
FIT = {
    "ai_overrefusal": {
        "skills": 4, "budget": 4, "time": 3, "reach": 4, "path": 3,
        "notes": "Gateway/router work is familiar ground, but the space is crowded and switching risk is high.",
    },
    "e_invoicing": {
        "skills": 3, "budget": 2, "time": 2, "reach": 2, "path": 2,
        "notes": "Mandate deadlines are real, but buyers are accountants and finance teams; certification and trust take months.",
    },
    "late_payment": {
        "skills": 3, "budget": 4, "time": 3, "reach": 3, "path": 3,
        "notes": "Simple reminders are easy; the hard part is accounting-system integrations and a crowded field.",
    },
    "processor_closures": {
        "skills": 5, "budget": 5, "time": 4, "reach": 4, "path": 4,
        "notes": "Manual-first appeal service fits this profile; sensitive area, so keep claims truthful and add a disclaimer.",
    },
    "ai_spend": {
        "skills": 3, "budget": 4, "time": 2, "reach": 3, "path": 2,
        "notes": "Cost dashboards are already sold by API gateways and FinOps vendors; differentiation is hard.",
    },
    "ai_code_review": {
        "skills": 3, "budget": 3, "time": 2, "reach": 3, "path": 2,
        "notes": "Code review is dominated by IDE and repository vendors with distribution.",
    },
    "agent_evals": {
        "skills": 3, "budget": 4, "time": 2, "reach": 3, "path": 2,
        "notes": "Well funded competitors and a popular open-source runner; needs a sharp niche to stand out.",
    },
    "ai_slop": {
        "skills": 4, "budget": 4, "time": 3, "reach": 3, "path": 2,
        "notes": "Detection is unreliable and accusations are risky; sell noise reduction, not 'AI detection' claims.",
    },
    "smb_phone": {
        "skills": 2, "budget": 2, "time": 2, "reach": 3, "path": 2,
        "notes": "Telephony, compliance and voice quality need carrier partnerships and a much larger budget.",
    },
    "expat_tax": {
        "skills": 2, "budget": 3, "time": 3, "reach": 3, "path": 2,
        "notes": "Regulated advice; needs a licensed accountant or EA partner, so go slow or avoid.",
    },
    "manual_data": {
        "skills": 4, "budget": 5, "time": 4, "reach": 4, "path": 4,
        "notes": "Narrow extraction work can be delivered by hand first, then scripted; buyers are small firms that reply to direct help.",
    },
    "compliance_questionnaires": {
        "skills": 3, "budget": 4, "time": 3, "reach": 3, "path": 3,
        "notes": "Buyers care about trust and security review; a solo founder can sell a narrow answer-drafting service first.",
    },
    "grant_writing": {
        "skills": 4, "budget": 5, "time": 3, "reach": 3, "path": 3,
        "notes": "Nonprofits are reachable and writing help is easy to prototype, but the established tools are already decent.",
    },
}

LEVEL_LABELS = {1: "weak", 2: "limited", 3: "fair", 4: "good", 5: "strong"}
WEIGHTS = {"skills": 20, "budget": 20, "time": 20, "reach": 20, "path": 20}


def fit_for(theme_id):
    """Return the fit record for a theme, falling back to a neutral profile."""
    rec = dict(DEFAULT)
    rec.update(FIT.get(theme_id, {}))
    rec["theme_id"] = theme_id
    rec["profile"] = PROFILE
    return rec


def score(theme_id):
    """Return founder-fit score 0-100 with per-part breakdown and notes."""
    rec = fit_for(theme_id)
    parts = {}
    total = 0.0
    for key, weight in WEIGHTS.items():
        level = max(1, min(5, int(rec[key])))
        points = weight * level / 5.0
        total += points
        parts[key] = {
            "level": level,
            "label": LEVEL_LABELS[level],
            "points": round(points, 1),
            "max": weight,
        }
    return {
        "score": int(math.floor(total)),
        "max": 100,
        "parts": parts,
        "notes": rec.get("notes", ""),
        "profile": PROFILE,
    }


def priority(validation_score, fit_score, gap_score):
    """One number combining demand (50%), founder fit (30%) and competitive room (20%)."""
    validation_score = validation_score or 0
    fit_score = fit_score or 0
    gap_score = gap_score or 0
    return int(round(0.5 * validation_score + 0.3 * fit_score + 0.2 * gap_score))
