"""Orchestrator: one full pass of the continuous discovery cycle.

Hunter -> Validator -> Inventor -> Builder, with state persisted after every
stage that can fail, so a crash does not lose fetched evidence.
"""
import os
from datetime import datetime, timezone

from . import builder, dashboard, hunter, inventor, store, validator
from .themes import THEMES


def run_id_now():
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def run_cycle(base_dir, themes=None, days=180, build=True, log=None, hunt_fn=None):
    """Run one cycle. Returns the run record (also stored in state['runs'])."""
    log = log or (lambda *a: None)
    themes = list(themes or THEMES)
    data_dir = os.path.join(base_dir, "data")
    out_dir = os.path.join(base_dir, "output")
    build_dir = os.path.join(base_dir, "build")
    state_path = os.path.join(data_dir, "state.json")
    os.makedirs(out_dir, exist_ok=True)

    state = store.load(state_path)
    run_id = run_id_now()
    started = store.now_iso()
    log("run %s: %d themes, window %d days" % (run_id, len(themes), days))

    # 1. Hunter
    signals_by_theme, stats = (hunt_fn or hunter.hunt)(themes, days=days, log=log)
    log("hunter: %d/%d fetches ok, %d signals, %d errors" % (stats["ok"], stats["tasks"], stats["signals"], len(stats["errors"])))
    for err in stats["errors"][:5]:
        log("  fetch error: %s %s (%s): %s" % (err["theme"], err["kind"], err["query"], err["error"]))

    # 2. Validator + 3. Inventor for promising/validated themes
    verdicts = {}
    new_signals = 0
    solutions = {}
    for t in themes:
        prev = (state["opportunities"].get(t["id"]) or {}).get("evidence", [])
        evidence, new_count = store.merged_evidence(prev, signals_by_theme.get(t["id"], []))
        val = validator.evaluate(evidence, t)
        val["form"] = t.get("form", "")
        new_signals += new_count
        store.merge_theme(state, t, evidence, val, run_id, started)
        verdicts[t["id"]] = val["verdict"]
        log("  %-24s %-9s %3d/100  pain=%d change=%d  (+%d new)" % (
            t["label"], val["verdict"], val["score"], val["counts"]["pain"], val["counts"]["change"], new_count))
        if val["verdict"] in ("validated", "promising"):
            solutions[t["id"]] = inventor.invent(t, val)

    # 4. Builder: package for the single best non-rejected candidate
    built_rel = None
    run_ids = {t["id"] for t in themes}
    cands = [o for o in dashboard.ranked_opportunities(state)
             if o["theme_id"] in run_ids and o["latest"]["verdict"] != "rejected"]
    pick = cands[0] if cands else None
    if build and pick is not None:
        t = next(t for t in themes if t["id"] == pick["theme_id"])
        sol = solutions[t["id"]]
        out_path, files = builder.build_package(t, pick, sol, build_dir)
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
        "built": built_rel,
    }
    store.record_run(state, run)
    store.save(state_path, state)

    # Human-facing outputs (rendered after state is safe on disk)
    with open(os.path.join(out_dir, "latest_report.md"), "w", encoding="utf-8") as f:
        f.write(dashboard.render_report_md(state))
    with open(os.path.join(out_dir, "dashboard.html"), "w", encoding="utf-8") as f:
        f.write(dashboard.render_dashboard(state))
    return run
