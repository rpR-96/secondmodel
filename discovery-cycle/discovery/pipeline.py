"""Orchestrator: one full pass of the customer-first discovery cycle.

Hunter -> Validator -> Customer Finder -> Inventor -> Builder, with state
persisted after every stage that can fail, so a crash does not lose fetched
evidence or the customer pipeline.
"""
import os
from datetime import datetime, timezone

from . import builder, competitors, dashboard, founder, hunter, inventor, prospects, store, validator
from .themes import THEMES


def run_id_now():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def state_path(base_dir):
    return os.path.join(base_dir, "data", "state.json")


def write_outputs(base_dir, state):
    """Render dashboard.html and latest_report.md from the current state."""
    out_dir = os.path.join(base_dir, "output")
    os.makedirs(out_dir, exist_ok=True)
    for name, text in (("latest_report.md", dashboard.render_report_md(state)),
                       ("dashboard.html", dashboard.render_dashboard(state))):
        tmp = os.path.join(out_dir, "." + name)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, os.path.join(out_dir, name))


def build_theme(base_dir, state, theme, sol=None, save=True, run_id=None):
    """Build the package for one non-rejected theme with its prospects. Returns built info."""
    op = state.get("opportunities", {}).get(theme["id"])
    if op is None or not op.get("latest"):
        raise ValueError("theme %s has not been scanned yet; run the cycle first" % theme["id"])
    if op["latest"]["verdict"] == "rejected":
        raise ValueError("theme %s is rejected (%d/100); pick a validated or promising theme" % (theme["id"], op["latest"]["score"]))
    sol = sol or inventor.invent(theme, op["latest"], fit=op.get("fit"), competition=op.get("competition"))
    recs = prospects.by_theme(state, theme["id"])
    out_path, files = builder.build_package(theme, op, sol, os.path.join(base_dir, "build"), prospects=recs)
    rel = os.path.relpath(out_path, base_dir)
    info = {"built_at": store.now_iso(), "run": run_id, "dir": rel, "files": files}
    state.setdefault("built", {})[theme["id"]] = info
    if save:
        store.save(state_path(base_dir), state)
        write_outputs(base_dir, state)
    return dict(info, name=sol["name"])


def run_cycle(base_dir, themes=None, days=180, build=True, log=None, hunt_fn=None):
    """Run one cycle. Returns the run record (also stored in state['runs'])."""
    log = log or (lambda *a: None)
    themes = list(themes or THEMES)
    build_dir = os.path.join(base_dir, "build")
    path = state_path(base_dir)
    os.makedirs(os.path.join(base_dir, "output"), exist_ok=True)

    state = store.load(path)
    run_id = run_id_now()
    started = store.now_iso()
    log("run %s: %d themes, window %d days" % (run_id, len(themes), days))

    # 1. Hunter
    signals_by_theme, stats = (hunt_fn or hunter.hunt)(themes, days=days, log=log)
    log("hunter: %d/%d fetches ok, %d signals, %d errors" % (stats["ok"], stats["tasks"], stats["signals"], len(stats["errors"])))
    for err in stats["errors"][:5]:
        log("  fetch error: %s %s (%s): %s" % (err["theme"], err["kind"], err["query"], err["error"]))

    # 2. Validator, 2b. Competitor check + founder fit, 2c. Customer Finder, 3. Inventor
    verdicts = {}
    new_signals = 0
    prospects_new = 0
    solutions = {}
    # Live competitor reviews only on real runs; a custom hunt_fn means an offline/test run.
    live_competitors = hunt_fn is None
    for t in themes:
        prev = (state["opportunities"].get(t["id"]) or {}).get("evidence", [])
        evidence, new_count = store.merged_evidence(prev, signals_by_theme.get(t["id"], []))
        val = validator.evaluate(evidence, t)
        val["form"] = t.get("form", "")
        new_signals += new_count
        fit = founder.score(t["id"])
        comp = None
        if val["verdict"] != "rejected":
            reviews = []
            if live_competitors:
                try:
                    reviews = competitors.live_reviews(t)
                except Exception as e:  # noqa: BLE001 - competitor reviews are best-effort
                    log("      competitor reviews unavailable: %s" % e)
            comp = competitors.check(t, evidence, reviews)
        store.merge_theme(state, t, evidence, val, run_id, started, competition=comp, fit=fit)
        verdicts[t["id"]] = val["verdict"]
        log("  %-24s %-9s %3d/100  pain=%d change=%d  (+%d new)" % (
            t["label"], val["verdict"], val["score"], val["counts"]["pain"], val["counts"]["change"], new_count))
        q = val.get("quality") or {}
        log("      quality: %s; %s; %s  | founder fit %d/100%s" % (
            q.get("freshness", "?"), q.get("repetition", "?"), q.get("buying", "?"), fit["score"],
            ("  | competitors: %d (%s), gap %d/100" % (comp["product_count"], comp["saturation"], comp["gap_score"])) if comp else ""))
        if val["verdict"] in ("validated", "promising"):
            solutions[t["id"]] = inventor.invent(t, val, fit=fit, competition=comp)
            added, _ = prospects.sync(state, t, evidence, solutions[t["id"]], started)
            prospects_new += added
            log("      prospects: +%d new, %d total for this theme" % (added, sum(1 for p in state["prospects"].values() if p.get("theme_id") == t["id"])))

    # 4. Builder: package for the single best non-rejected candidate, with its prospects' outreach
    built_rel = None
    run_ids = {t["id"] for t in themes}
    cands = [o for o in dashboard.ranked_opportunities(state)
             if o["theme_id"] in run_ids and o["latest"]["verdict"] != "rejected"]
    pick = cands[0] if cands else None
    if build and pick is not None:
        t = next(t for t in themes if t["id"] == pick["theme_id"])
        sol = solutions[t["id"]]
        out_path, files = builder.build_package(t, pick, sol, build_dir, prospects=prospects.by_theme(state, t["id"]))
        rel = os.path.relpath(out_path, base_dir)
        state["built"][t["id"]] = {"built_at": started, "run": run_id, "dir": rel, "files": files}
        built_rel = rel
        log("builder: %s (%s) -> %s/" % (sol["name"], files[0], rel))

    run = {
        "id": run_id,
        "started_at": started,
        "finished_at": store.now_iso(),
        "stats": stats,
        "verdicts": {k: sum(1 for v in verdicts.values() if v == k) for k in sorted(set(verdicts.values()))},
        "theme_verdicts": verdicts,
        "new_signals": new_signals,
        "prospects_new": prospects_new,
        "prospects_total": len(state.get("prospects", {})),
        "built": built_rel,
    }
    store.record_run(state, run)
    store.save(path, state)
    write_outputs(base_dir, state)
    return run
