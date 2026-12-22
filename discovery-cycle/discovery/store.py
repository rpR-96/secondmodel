"""Persistent state for the continuous cycle.

State lives in one JSON file so consecutive runs build on each other: evidence
is deduplicated by id, score history is appended, and the last build is tracked.
"""
import json
import os
import tempfile
from datetime import datetime, timezone

VERSION = 1
MAX_EVIDENCE_PER_THEME = 80
MAX_RUN_HISTORY = 40
MAX_OPPORTUNITY_HISTORY = 60


def now_iso():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_state():
    # "prospects" is the customer pipeline (see prospects.py); additive since v1.
    return {"version": VERSION, "created_at": now_iso(), "runs": [], "opportunities": {}, "built": {}, "prospects": {}}


def load(path):
    if not os.path.exists(path):
        return new_state()
    try:
        with open(path, "r", encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError("state file %s is corrupt: %s (move it aside to start fresh)" % (path, e))
    if not isinstance(state, dict) or state.get("version") != VERSION:
        raise RuntimeError("state file %s has an unknown version" % path)
    state.setdefault("runs", [])
    state.setdefault("opportunities", {})
    state.setdefault("built", {})
    state.setdefault("prospects", {})
    return state


def save(path, state):
    """Atomic write: temp file in the same directory, then replace."""
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".state-", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def merged_evidence(existing, signals):
    """Union old + new evidence by id, capped. Returns (ordered_list, new_count)."""
    by_id = {e["id"]: e for e in existing or []}
    new_count = 0
    for s in signals:
        if s["id"] not in by_id:
            new_count += 1
        by_id[s["id"]] = s
    # Newest first, then pain before change (stable sort keeps date order inside each group).
    ordered = sorted(by_id.values(), key=lambda e: str(e.get("date") or ""), reverse=True)
    ordered = sorted(ordered, key=lambda e: (0 if e.get("recent") else 1, 0 if e.get("type") == "pain" else 1))
    return ordered[:MAX_EVIDENCE_PER_THEME], new_count


def merge_theme(state, theme, evidence, validation, run_id, ts, competition=None, fit=None):
    """Store this run's evidence snapshot + verdict (and optional competitor check / founder fit)."""
    tid = theme["id"]
    op = state["opportunities"].get(tid)
    if op is None:
        op = {"theme_id": tid, "first_seen": ts, "last_seen": ts, "evidence": [], "history": []}
        state["opportunities"][tid] = op
    op["evidence"] = evidence
    op["label"] = theme["label"]
    op["latest"] = validation
    op["last_seen"] = ts
    if competition is not None:
        op["competition"] = competition
    if fit is not None:
        op["fit"] = fit
    op["history"].append({"run": run_id, "ts": ts, "score": validation["score"], "verdict": validation["verdict"]})
    op["history"] = op["history"][-MAX_OPPORTUNITY_HISTORY:]


def record_run(state, run):
    state["runs"].append(run)
    state["runs"] = state["runs"][-MAX_RUN_HISTORY:]
