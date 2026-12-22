"""Stage 2b — Customer Finder and lightweight CRM.

A validated problem is not a business until a named person with a public post
agrees to talk or pays. This module turns evidence from Hacker News into
prospect records (who said it, where, how strong the buying intent looks),
drafts a personal first message for each one, and keeps a pipeline of what the
operator actually did (sent, replied, call, pilot, paid).

Nothing here sends anything. Status changes are reported by the operator and
recorded with a timestamp and note.
"""
import hashlib

from . import vocab

# Ordered pipeline. "new" is assigned by the finder; everything else is set by
# the operator when they actually did or heard something.
STATUSES = [
    ("new", "New - drafted, not sent"),
    ("queued", "Queued to send"),
    ("contacted", "Contacted"),
    ("replied", "Replied"),
    ("call", "Call booked"),
    ("pilot", "Paid pilot"),
    ("paid", "Paid - recurring"),
    ("no_reply", "No reply"),
    ("lost", "Not a fit"),
]
STATUS_IDS = [s for s, _ in STATUSES]
CONTACTED_STATUSES = ("contacted", "replied", "call", "pilot", "paid", "no_reply", "lost")
PAYING_STATUSES = ("pilot", "paid")
MAX_PROSPECTS = 400
MAX_HISTORY = 50


def tier_for(intent):
    if intent >= 70:
        return "hot"
    if intent >= 45:
        return "warm"
    return "cold"


def _matches(pattern, text):
    return sorted({m.group(0).lower().strip() for m in pattern.finditer(text or "")})


def score_intent(item):
    """Buying-intent score 0-100 for one evidence item. Returns (score, tier, reasons)."""
    blob = (item.get("title") or "") + " " + (item.get("text") or "")
    blob = blob.lower()
    pts = 0
    reasons = []
    money = _matches(vocab.WTP_TERMS, blob)
    if money:
        pts += 25
        reasons.append("money language: " + ", ".join(money[:3]))
    ask = _matches(vocab.GAP_TERMS, blob)
    if ask:
        pts += 25
        reasons.append("asking how others solve it: " + ", ".join(ask[:3]))
    cost = [g for g, pat in vocab.COST_GROUPS.items() if pat.search(blob)]
    if cost:
        pts += 5 * len(cost)
        reasons.append("cost language: " + ", ".join(cost))
    if item.get("type") == "pain":
        pts += 15
        reasons.append("describes the problem themselves")
    if item.get("recent"):
        pts += 10
        reasons.append("posted recently")
    score = min(100, pts)
    return score, tier_for(score), reasons


def _is_person(item):
    """Only named people on HN can be prospects; outlets and anonymous items cannot."""
    return item.get("source") in ("hn_story", "hn_comment") and bool((item.get("author") or "").strip())


def prospect_id(theme_id, item):
    return "p:" + theme_id + ":" + hashlib.sha1(str(item.get("id")).encode("utf-8")).hexdigest()[:8]


def _first_message(rec, you):
    quote = (rec.get("quote") or "").strip()
    if len(quote) > 220:
        quote = quote[:217].rstrip() + "..."
    return "\n".join([
        "Hi %s - I read your post \"%s\" (%s)." % (rec["author"], rec["title"], rec["url"]),
        "You wrote: \"%s\"" % quote,
        "",
        "I'm researching how people handle %s today - not selling anything in this note." % rec["label"].lower(),
        "Two quick questions if you have a minute:",
        "1. What does this cost you per month in time or money?",
        "2. What have you tried so far?",
        "",
        "Thanks,",
        you,
    ])


def _offer(rec):
    """Second message, only after they reply. None when no solution exists yet."""
    offer = rec.get("offer") or {}
    if not offer.get("product"):
        return None
    return "\n".join([
        "Thanks for replying. If it helps, I can run this by hand for you as a paid pilot: %s at %s." % (offer["product"], offer["price"]),
        "You send me your real data, I send back the finished output, and you only continue if it saves you more than it costs.",
        "Want me to send the one-page scope?",
    ])


def _refresh_text(rec, you):
    rec["draft"] = _first_message(rec, you)
    rec["offer_message"] = _offer(rec)


def sync(state, theme, evidence, solution=None, ts=None, you="me"):
    """Add or refresh prospects for one theme from its evidence. Returns (added, updated)."""
    from .store import now_iso  # local import avoids a cycle at module load

    ts = ts or now_iso()
    table = state.setdefault("prospects", {})
    added = updated = 0
    offer = None
    if solution:
        mid = solution["pricing"][1] if len(solution.get("pricing", [])) > 1 else (solution.get("pricing") or [{}])[0]
        offer = {"product": solution.get("name"), "price": mid.get("price")}
    for item in evidence or []:
        if not _is_person(item):
            continue
        intent, tier, reasons = score_intent(item)
        if tier == "cold" and item.get("type") != "pain":
            continue  # a change headline from a bystander is not a lead
        pid = prospect_id(theme["id"], item)
        rec = table.get(pid)
        if rec is None:
            rec = {
                "id": pid, "theme_id": theme["id"], "label": theme["label"],
                "author": item.get("author"), "source": item.get("source"),
                "title": item.get("title") or "", "quote": item.get("text") or "",
                "url": item.get("url") or "", "date": item.get("date") or "",
                "status": "new", "created_at": ts, "updated_at": ts,
                "history": [{"ts": ts, "status": "new", "note": "found in public post"}],
            }
            table[pid] = rec
            added += 1
        else:
            updated += 1
        rec["intent"], rec["tier"], rec["reasons"] = intent, tier, reasons
        rec["label"] = theme["label"]
        if offer:
            rec["offer"] = offer
        _refresh_text(rec, you)
    _cap(table)
    return added, updated


def _cap(table):
    if len(table) <= MAX_PROSPECTS:
        return
    # Never drop someone the operator already touched; drop the coldest untouched leads.
    def keep_key(rec):
        return (1 if rec.get("status") in CONTACTED_STATUSES else 0, rec.get("intent", 0), rec.get("updated_at", ""))
    ordered = sorted(table.values(), key=keep_key, reverse=True)[:MAX_PROSPECTS]
    table.clear()
    for rec in ordered:
        table[rec["id"]] = rec


def set_status(state, pid, status, note="", ts=None):
    """Record what the operator did or heard. Validates status; appends history."""
    from .store import now_iso

    if status not in STATUS_IDS:
        raise ValueError("unknown status %r; use one of: %s" % (status, ", ".join(STATUS_IDS)))
    rec = state.get("prospects", {}).get(pid)
    if rec is None:
        raise KeyError("no prospect %s" % pid)
    ts = ts or now_iso()
    rec["status"] = status
    rec["updated_at"] = ts
    rec.setdefault("history", []).append({"ts": ts, "status": status, "note": (note or "").strip()})
    rec["history"] = rec["history"][-MAX_HISTORY:]
    return rec


def list_prospects(state, theme_id=None, status=None):
    recs = list(state.get("prospects", {}).values())
    if theme_id:
        recs = [r for r in recs if r.get("theme_id") == theme_id]
    if status:
        recs = [r for r in recs if r.get("status") == status]
    return sorted(recs, key=lambda r: (0 if r.get("status") in ("new", "queued") else 1, -r.get("intent", 0)))


def by_theme(state, theme_id, limit=12):
    return list_prospects(state, theme_id=theme_id)[:limit]


def counts(state):
    recs = list(state.get("prospects", {}).values())
    by_status = {s: 0 for s in STATUS_IDS}
    for r in recs:
        by_status[r.get("status", "new")] = by_status.get(r.get("status", "new"), 0) + 1
    return {
        "total": len(recs),
        "hot": sum(1 for r in recs if r.get("tier") == "hot" and r.get("status") in ("new", "queued")),
        "contacted": sum(by_status.get(s, 0) for s in CONTACTED_STATUSES),
        "replied": sum(by_status.get(s, 0) for s in ("replied", "call", "pilot", "paid")),
        "call": sum(by_status.get(s, 0) for s in ("call", "pilot", "paid")),
        "pilot": by_status.get("pilot", 0),
        "paid": by_status.get("paid", 0),
        "by_status": by_status,
    }


def resolve(state, key):
    """Resolve '#3', '3', a hex suffix or a full id to one prospect record (or None)."""
    key = (key or "").strip().lstrip("#")
    table = state.get("prospects", {})
    if key in table:
        return table[key]
    if key.isdigit():
        idx = int(key)
        ordered = list_prospects(state)
        if 1 <= idx <= len(ordered):
            return ordered[idx - 1]
        return None
    hits = [r for pid, r in table.items() if pid.endswith(key)]
    return hits[0] if len(hits) == 1 else None


def next_actions(state, limit=12):
    """What to do next, most valuable first. Pure function of state and timestamps."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)

    def days_since(ts):
        try:
            then = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
            return max(0.0, (now - then).total_seconds() / 86400.0)
        except Exception:  # noqa: BLE001
            return 0.0

    actions = []
    for r in state.get("prospects", {}).values():
        st = r.get("status", "new")
        age = days_since(r.get("updated_at"))
        offer = (r.get("offer") or {}).get("price") or "your pilot price"
        product = (r.get("offer") or {}).get("product") or "the solution"
        if st == "call":
            actions.append((90, r, "Send the pilot proposal (%s at %s)." % (product, offer)))
        elif st == "replied":
            actions.append((80, r, "Answer, then offer the paid pilot (%s at %s)." % (product, offer)))
        elif st == "pilot":
            actions.append((70, r, "Deliver the pilot, then ask for recurring payment (%s)." % offer))
        elif st == "paid":
            actions.append((60, r, "Ask for a one-line testimonial and one referral."))
        elif st == "contacted" and age >= 3:
            actions.append((55, r, "Follow up once - contacted %.0f days ago, no reply logged." % age))
        elif st == "queued":
            actions.append((50, r, "Send the drafted message now."))
        elif st == "no_reply" and age >= 7:
            actions.append((30, r, "Try one different angle or close the lead."))
        elif st == "new" and r.get("tier") == "hot":
            actions.append((45, r, "Send the drafted first message (intent %d/100)." % r.get("intent", 0)))
        elif st == "new" and r.get("tier") == "warm":
            actions.append((25, r, "Send the drafted first message (intent %d/100)." % r.get("intent", 0)))
    actions.sort(key=lambda a: (a[0], a[1].get("intent", 0)), reverse=True)
    out = []
    for prio, r, text in actions[:limit]:
        out.append({"id": r["id"], "author": r.get("author"), "theme_id": r.get("theme_id"),
                    "label": r.get("label"), "intent": r.get("intent"), "status": r.get("status"),
                    "priority": prio, "action": text, "url": r.get("url")})
    return out
