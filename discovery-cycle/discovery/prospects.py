"""Stage 2b — Customer Finder and lightweight CRM.

A validated problem is not a business until a named person with a public post
agrees to talk or pays. This module turns evidence from Hacker News into
prospect records (who said it, where, how strong the buying intent looks),
drafts a personal first message for each one, and keeps a pipeline of what the
operator actually did (sent, replied, call, pilot, paid).

Nothing here sends anything. Status changes are reported by the operator and
recorded with a timestamp and note.

Outreach safeguards (human-in-the-loop):
- A draft must be marked reviewed (mark_reviewed) before it can be moved to
  "queued" or "contacted". Editing the draft invalidates the review.
- At most DAILY_CONTACT_LIMIT first contacts can be logged per UTC day.
- Nothing is ever sent, queued or posted by this module.
"""
import hashlib
from datetime import datetime, timezone

from . import validator, vocab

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
GATED_STATUSES = ("queued", "contacted")   # a human must review the draft first
DAILY_CONTACT_LIMIT = 5                    # first contacts logged per UTC day
STALE_PENALTY = 30                         # intent points removed for a post older than validator.RECENT_DAYS
STALE_LEAD_DAYS = 365                      # posts older than this are evidence, never a new outreach lead
PROOF_LEVELS = {"paid": 4, "pilot": 3, "call": 2, "replied": 1}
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
    """Buying-intent score 0-100 for one evidence item. Returns (score, tier, reasons).

    Explicit buying intent (would pay, hire, quote, budget) outweighs general
    discussion that merely mentions tools, software or prices.
    """
    blob = (item.get("title") or "") + " " + (item.get("text") or "")
    blob = blob.lower()
    pts = 0
    reasons = []
    strong = _matches(vocab.STRONG_WTP_TERMS, blob)
    if strong:
        pts += 30
        reasons.append("buying-intent language: " + ", ".join(strong[:3]))
    weak = _matches(vocab.WEAK_WTP_TERMS, blob)
    if weak:
        pts += 10
        reasons.append("mentions software/services (general discussion): " + ", ".join(weak[:3]))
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
    # An old thread can still name a real need, but the person is a much colder lead.
    age = validator.age_days(item)
    if age is not None and age > validator.RECENT_DAYS:
        score = max(0, score - STALE_PENALTY)
        reasons.append("posted in %s - old thread, check the person is still active" % str(item.get("date") or "")[:4])
    return score, tier_for(score), reasons


def _is_person(item):
    """Only named people on HN can be prospects; outlets and anonymous items cannot."""
    return item.get("source") in ("hn_story", "hn_comment") and bool((item.get("author") or "").strip())


def _lead_too_old(rec):
    """True when the post is dated more than STALE_LEAD_DAYS ago (undated posts are kept)."""
    age = validator.age_days(rec)
    return age is not None and age > STALE_LEAD_DAYS


def _prune_stale(table):
    """Drop auto-created leads whose thread is too old to reply to. Touched records are kept."""
    for pid in [pid for pid, rec in table.items()
                if rec.get("status") == "new" and not rec.get("reviewed_at") and _lead_too_old(rec)]:
        del table[pid]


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
        if not _is_person(item) or _lead_too_old(item):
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
    _prune_stale(table)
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


def draft_hash(rec):
    """Hash of the draft text the human is asked to review."""
    return hashlib.sha1(str(rec.get("draft") or "").encode("utf-8")).hexdigest()


def is_reviewed(rec):
    """True only if a human reviewed the current draft text (an edit invalidates it)."""
    return bool(rec.get("reviewed_at")) and rec.get("reviewed_hash") == draft_hash(rec)


def mark_reviewed(state, pid, ts=None):
    """Record that a human read and approved the current draft. Does not send anything."""
    from .store import now_iso

    rec = state.get("prospects", {}).get(pid)
    if rec is None:
        raise KeyError("no prospect %s" % pid)
    rec["reviewed_at"] = ts or now_iso()
    rec["reviewed_hash"] = draft_hash(rec)
    rec["updated_at"] = rec["reviewed_at"]
    return rec


def _day(ts):
    """UTC date (YYYY-MM-DD) of an ISO timestamp, or None."""
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return None


def _contacts_on(state, day):
    """Number of first contacts recorded on a UTC day (from prospect history)."""
    n = 0
    for r in state.get("prospects", {}).values():
        for h in r.get("history") or []:
            if h.get("status") == "contacted" and _day(h.get("ts")) == day:
                n += 1
    return n


def _clean_amount(amount):
    if amount is None or amount == "":
        return None
    if isinstance(amount, bool):
        raise ValueError("amount must be a number (e.g. 99 or 250.50)")
    try:
        val = float(amount)
    except (TypeError, ValueError):
        raise ValueError("amount must be a number (e.g. 99 or 250.50)")
    if val != val or val < 0 or val > 1_000_000:  # NaN or out of range
        raise ValueError("amount must be between 0 and 1,000,000")
    return round(val, 2)


def set_status(state, pid, status, note="", ts=None, amount=None):
    """Record what the operator did or heard. Validates status; appends history.

    Safeguards: moving a prospect to "queued" or "contacted" requires a reviewed
    draft (is_reviewed); more than DAILY_CONTACT_LIMIT first contacts on one UTC
    day is refused. An optional amount (pilot or paid only) records the money.
    """
    from .store import now_iso

    if status not in STATUS_IDS:
        raise ValueError("unknown status %r; use one of: %s" % (status, ", ".join(STATUS_IDS)))
    rec = state.get("prospects", {}).get(pid)
    if rec is None:
        raise KeyError("no prospect %s" % pid)
    ts = ts or now_iso()
    val = _clean_amount(amount)
    if val is not None and status not in PAYING_STATUSES:
        raise ValueError("an amount can only be recorded with status 'pilot' or 'paid'")
    if status in GATED_STATUSES and not is_reviewed(rec):
        raise ValueError("draft for %s has not been reviewed (or changed since review); review it before marking it %s" % (rec.get("author"), status))
    if status == "contacted" and rec.get("status") != "contacted":
        used = _contacts_on(state, _day(ts))
        if used >= DAILY_CONTACT_LIMIT:
            raise ValueError("daily outreach limit reached: %d first contacts already logged for %s; wait until tomorrow" % (used, _day(ts)))
    rec["status"] = status
    rec["updated_at"] = ts
    entry = {"ts": ts, "status": status, "note": (note or "").strip()}
    if val is not None:
        entry["amount"] = val
        rec["amount"] = val
    rec.setdefault("history", []).append(entry)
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
    rev = proof(state)
    return {
        "total": len(recs),
        "hot": sum(1 for r in recs if r.get("tier") == "hot" and r.get("status") in ("new", "queued")),
        "contacted": sum(by_status.get(s, 0) for s in CONTACTED_STATUSES),
        "replied": rev["replies"],
        "call": rev["calls"],
        "pilot": rev["pilots"],
        "paid": rev["paid"],
        "pilot_cash": rev["pilot_cash"],
        "mrr": rev["mrr"],
        "collected": rev["collected"],
        "proof_level": rev["level"],
        "by_status": by_status,
    }


def proof(state, theme_id=None):
    """Revenue proof: real customer signals (replies, calls, pilots, money), not phrase counts.

    Counts only current statuses. Pilot cash = amount recorded on 'pilot' prospects;
    MRR = amount recorded on 'paid' (recurring) prospects; collected = both.
    """
    recs = [r for r in state.get("prospects", {}).values() if not theme_id or r.get("theme_id") == theme_id]
    st = [r.get("status") for r in recs]
    pilot_cash = round(sum(float(r.get("amount") or 0) for r in recs if r.get("status") == "pilot"), 2)
    mrr = round(sum(float(r.get("amount") or 0) for r in recs if r.get("status") == "paid"), 2)
    levels = [PROOF_LEVELS.get(s, 0) for s in st]
    return {
        "replies": sum(1 for s in st if s in ("replied", "call", "pilot", "paid")),
        "calls": sum(1 for s in st if s in ("call", "pilot", "paid")),
        "pilots": sum(1 for s in st if s == "pilot"),
        "paid": sum(1 for s in st if s == "paid"),
        "pilot_cash": pilot_cash,
        "mrr": mrr,
        "collected": round(pilot_cash + mrr, 2),
        "level": max(levels) if levels else 0,
        "level_label": {0: "no customer proof", 1: "replied", 2: "call booked", 3: "paid pilot", 4: "paying customer"}[max(levels) if levels else 0],
    }


def revenue(state):
    return proof(state)


def outreach_budget(state, now=None):
    """Human-in-the-loop outreach budget for today (UTC)."""
    now = now or datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    used = _contacts_on(state, day)
    return {
        "daily_limit": DAILY_CONTACT_LIMIT,
        "used_today": used,
        "remaining": max(0, DAILY_CONTACT_LIMIT - used),
        "day": day,
        "review_required": True,
        "note": "Drafts are never sent automatically. A human reviews each draft, sends it personally, "
                "and logs at most %d first contacts per day." % DAILY_CONTACT_LIMIT,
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
    remaining = outreach_budget(state, now)["remaining"]
    for r in state.get("prospects", {}).values():
        st = r.get("status", "new")
        age = days_since(r.get("updated_at"))
        offer = (r.get("offer") or {}).get("price") or "your pilot price"
        product = (r.get("offer") or {}).get("product") or "the solution"
        reviewed = is_reviewed(r)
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
            if not reviewed:
                actions.append((40, r, "Review and edit the draft, then send it yourself."))
            elif remaining <= 0:
                actions.append((20, r, "Daily contact limit reached - send this reviewed draft tomorrow."))
            else:
                actions.append((50, r, "Send the reviewed draft now (%d left today)." % remaining))
        elif st == "no_reply" and age >= 7:
            actions.append((30, r, "Try one different angle or close the lead."))
        elif st == "new" and r.get("tier") in ("hot", "warm"):
            hot = r.get("tier") == "hot"
            intent = r.get("intent", 0)
            if remaining <= 0 and reviewed:
                actions.append((10, r, "Daily contact limit reached - send tomorrow (intent %d/100)." % intent))
            elif reviewed:
                actions.append(((45 if hot else 25), r, "Send today, then mark contacted (intent %d/100)." % intent))
            else:
                actions.append(((45 if hot else 25), r, "Review the draft, then send it yourself (intent %d/100)." % intent))
    actions.sort(key=lambda a: (a[0], a[1].get("intent", 0)), reverse=True)
    out = []
    for prio, r, text in actions[:limit]:
        out.append({"id": r["id"], "author": r.get("author"), "theme_id": r.get("theme_id"),
                    "label": r.get("label"), "intent": r.get("intent"), "status": r.get("status"),
                    "priority": prio, "action": text, "url": r.get("url")})
    return out
