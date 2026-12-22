"""Renders the cycle's two human-facing outputs: dashboard.html and latest_report.md."""
import html
import json
import os

from . import builder, founder, inventor, prospects, validator

VERDICT_RANK = {"validated": 3, "promising": 2, "rejected": 1}
VERDICT_LABEL = {"validated": "VALIDATED", "promising": "PROMISING", "rejected": "REJECTED"}
COMP_ORDER = ["recurrence", "severity", "willingness_to_pay", "momentum", "solvability", "gap"]
COMP_MAX = {"recurrence": 25, "severity": 20, "willingness_to_pay": 20, "momentum": 15, "solvability": 10, "gap": 10}
COMP_LABEL = {"recurrence": "Recurrence", "severity": "Severity", "willingness_to_pay": "Will to pay",
              "momentum": "Momentum", "solvability": "Solvable", "gap": "Gap"}
# Fit falls back to a neutral 3/5 profile (60/100) when an older state has no fit record.
NEUTRAL_FIT = 60


def _esc(s):
    return html.escape(str(s or ""), quote=True)


def priority_of(op):
    """Combined priority 0-100: 50% validation, 30% founder fit, 20% competitive gap."""
    fit = op.get("fit") or {}
    comp = op.get("competition") or {}
    fit_score = fit.get("score", NEUTRAL_FIT) if fit else NEUTRAL_FIT
    gap = comp.get("gap_score", 50) if comp else 50
    return founder.priority(op["latest"]["score"], fit_score, gap)


def ranked_opportunities(state):
    """Best first: paying-customer proof, then verdict, then priority (demand + fit + gap)."""
    ops = list(state.get("opportunities", {}).values())
    proof_level = {o["theme_id"]: prospects.proof(state, o["theme_id"])["level"] for o in ops}
    return sorted(ops, key=lambda o: (
        proof_level.get(o["theme_id"], 0), VERDICT_RANK.get(o["latest"]["verdict"], 0),
        priority_of(o), o["latest"]["score"]), reverse=True)


def pick_top(state):
    """Best non-rejected opportunity, or None."""
    for op in ranked_opportunities(state):
        if op["latest"]["verdict"] in ("validated", "promising"):
            return op
    return None


def last_run(state):
    runs = state.get("runs") or []
    return runs[-1] if runs else None


def _evidence_html(ev, limit=5):
    rows = []
    for e in validator.top_evidence(ev, limit):
        rows.append(
            '<li><span class="ev-meta">%s · %s · %s</span>'
            '<a href="%s" rel="noopener noreferrer" target="_blank">%s</a>'
            '<p>%s</p></li>' % (
                _esc(e.get("source")), _esc((e.get("date") or "")[:10]), _esc(e.get("author") or "anon"),
                _esc(e.get("url")), _esc((e.get("title") or "link")[:110]), _esc((e.get("text") or "")[:220]),
            )
        )
    return '<ul class="ev">%s</ul>' % "".join(rows) if rows else '<p class="muted">No evidence yet.</p>'


def _comp_bars(comps):
    out = []
    for k in COMP_ORDER:
        v = comps.get(k, 0)
        pct = int(round(100 * v / COMP_MAX[k]))
        out.append('<div class="bar"><span class="bar-l">%s</span><span class="bar-t"><i style="width:%d%%"></i></span><b>%d/%d</b></div>'
                   % (COMP_LABEL[k], pct, v, COMP_MAX[k]))
    return '<div class="bars">%s</div>' % "".join(out)


def _quality_html(v):
    q = v.get("quality") or {}
    if not q:
        return ""
    return '<p class="quality"><span class="q">Evidence quality:</span> %s · %s · %s</p>' % (
        _esc(q.get("freshness")), _esc(q.get("repetition")), _esc(q.get("buying")))


def _fit_html(fit):
    if not fit:
        return '<p class="muted">Founder fit not scored yet (run the cycle again).</p>'
    parts = "".join("<li><b>%s</b>: %s (%s/5, %s pts)</li>" % (
        _esc(k), _esc(p.get("label")), _esc(p.get("level")), _esc(p.get("points"))) for k, p in (fit.get("parts") or {}).items())
    return '<p><strong>Founder fit %s/100</strong> — %s</p><ul class="fit">%s</ul>' % (
        _esc(fit.get("score")), _esc(fit.get("notes")), parts)


def _competition_html(comp):
    if not comp:
        return '<p class="muted">No competitor check yet.</p>'
    rows = "".join("<tr><td>%s</td><td>%s</td><td>%s</td><td class=\"num\">%d</td></tr>" % (
        _esc(p.get("name")), _esc(p.get("pricing")), _esc(p.get("complaint")), p.get("mentions", 0))
        for p in (comp.get("products") or []))
    reviews = "".join('<li><span class="ev-meta">%s · %s</span><a href="%s" rel="noopener noreferrer" target="_blank">%s</a></li>' % (
        _esc(r.get("product")), _esc(r.get("author") or "anon"), _esc(r.get("url")), _esc((r.get("text") or "")[:200]))
        for r in (comp.get("reviews") or [])[:4])
    return ('<p><strong>Competition:</strong> %s (%d known products) · gap score %s/100</p>'
            '<table><thead><tr><th>Product</th><th>Approx. pricing (checked %s)</th><th>What buyers complain about</th><th>Mentions</th></tr></thead>'
            '<tbody>%s</tbody></table><p class="muted">Remaining gap: %s</p>%s') % (
        _esc(comp.get("saturation")), comp.get("product_count", 0), _esc(comp.get("gap_score", "?")),
        _esc(comp.get("checked_on")), rows, _esc(comp.get("gap")),
        ('<p class="muted">Recent public reviews:</p><ul class="ev">%s</ul>' % reviews) if reviews else '<p class="muted">No live review snippets this run (network dependent).</p>')


def _pipeline_html(state, limit=25):
    """Customer pipeline: named prospects, intent, status and the drafted message."""
    recs = prospects.list_prospects(state)[:limit]
    if not recs:
        return '<p class="muted">No prospects yet. Prospects are named people from public posts on validated or promising themes.</p>'
    rows = []
    for i, p in enumerate(recs, 1):
        reviewed = '<span class="rev rev-yes">reviewed</span>' if prospects.is_reviewed(p) else '<span class="rev rev-no">not reviewed</span>'
        amount = (" · $%s" % _esc(p.get("amount"))) if p.get("amount") else ""
        rows.append(
            '<tr><td class="num">%d</td><td><strong>%s</strong><br><span class="crm-intent t-%s">%s %d/100</span>'
            '<br><span class="muted">%s</span> %s</td>'
            '<td><a href="%s" rel="noopener noreferrer" target="_blank">%s</a><p class="ev-quote">%s</p>'
            '<details><summary>draft</summary><pre>%s</pre></details></td>'
            '<td><span class="crm-status s-%s">%s</span><br><span class="muted">since %s%s</span></td></tr>' % (
                i, _esc(p.get("author")), _esc(p.get("tier")), _esc(p.get("tier")), p.get("intent", 0), _esc(p.get("label")), reviewed,
                _esc(p.get("url")), _esc((p.get("title") or "post")[:100]), _esc((p.get("quote") or "")[:220]),
                _esc(p.get("draft") or ""), _esc(p.get("status")), _esc(p.get("status")),
                _esc((p.get("updated_at") or "")[:10]), amount,
            )
        )
    return ('<table><thead><tr><th>#</th><th>Prospect</th><th>Post &amp; message</th><th>Status</th></tr></thead>'
            '<tbody>%s</tbody></table>' % "".join(rows))


CSS = """
:root { --bg:#f6f7f9; --card:#fff; --ink:#15202b; --muted:#5b6b7f; --line:#dfe5ec; --ok:#0e7a55; --warn:#8a5a00; --bad:#8f2424; --accent:#0f5cc0; }
* { box-sizing:border-box; }
body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--ink); line-height:1.45; }
header { background:#0f1c2e; color:#eef3fa; padding:22px 24px; }
header h1 { margin:0 0 4px; font-size:1.45rem; }
header p { margin:0; color:#a9bbd2; font-size:.9rem; }
main { max-width:980px; margin:0 auto; padding:18px 16px 48px; }
.tiles { display:grid; grid-template-columns:repeat(auto-fit,minmax(120px,1fr)); gap:10px; margin:16px 0; }
.tile { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }
.tile b { display:block; font-size:1.5rem; }
.tile span { color:var(--muted); font-size:.8rem; text-transform:uppercase; letter-spacing:.04em; }
section { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 18px; margin:14px 0; }
h2 { font-size:1.05rem; margin:0 0 10px; }
h3 { font-size:.98rem; margin:14px 0 6px; }
.muted { color:var(--muted); }
.top-grid { display:grid; grid-template-columns:1fr; gap:12px; }
@media (min-width:760px) { .top-grid { grid-template-columns:1fr 1fr; } }
.kv { margin:0; padding:0; list-style:none; }
.kv li { padding:3px 0; }
.verdict { display:inline-block; font-size:.72rem; font-weight:700; letter-spacing:.05em; padding:2px 8px; border-radius:999px; color:#fff; vertical-align:middle; }
.verdict.validated { background:var(--ok); } .verdict.promising { background:var(--warn); } .verdict.rejected { background:var(--bad); }
table { width:100%; border-collapse:collapse; font-size:.9rem; }
th, td { text-align:left; padding:8px 6px; border-bottom:1px solid var(--line); vertical-align:top; }
th { color:var(--muted); font-weight:600; font-size:.78rem; text-transform:uppercase; letter-spacing:.03em; }
td.num { font-variant-numeric:tabular-nums; white-space:nowrap; }
.op { border-top:1px solid var(--line); padding:14px 0; }
.op:first-of-type { border-top:0; }
.op-head { display:flex; flex-wrap:wrap; gap:8px; align-items:baseline; }
.op-head h3 { margin:0; font-size:1rem; }
.bars { display:grid; gap:3px; margin:8px 0; max-width:420px; }
.bar { display:grid; grid-template-columns:82px 1fr 44px; gap:6px; align-items:center; font-size:.76rem; color:var(--muted); }
.bar-t { height:7px; background:#e8edf3; border-radius:4px; overflow:hidden; }
.bar-t i { display:block; height:100%; background:var(--accent); }
.bar b { text-align:right; font-weight:500; font-variant-numeric:tabular-nums; }
.ev { list-style:none; padding:0; margin:6px 0 0; }
.ev li { border-left:3px solid var(--line); padding:2px 0 2px 10px; margin:7px 0; }
.ev-meta { display:block; color:var(--muted); font-size:.74rem; }
.ev p { margin:2px 0 0; font-size:.86rem; color:#33475b; overflow-wrap:anywhere; }
.ev a { font-size:.88rem; color:var(--accent); overflow-wrap:anywhere; }
.missing { margin:6px 0 0; padding-left:18px; color:var(--warn); font-size:.84rem; }
.crm-intent { display:inline-block; font-size:.72rem; font-weight:700; padding:1px 7px; border-radius:999px; border:1px solid var(--line); }
.crm-intent.t-hot { color:var(--ok); border-color:var(--ok); } .crm-intent.t-warm { color:var(--warn); border-color:var(--warn); } .crm-intent.t-cold { color:var(--muted); }
.crm-status { display:inline-block; font-size:.74rem; font-weight:700; padding:2px 8px; border-radius:999px; background:#eef2f6; color:#33475b; }
.crm-status.s-contacted, .crm-status.s-queued { background:#e3ecf9; color:#134a9b; } .crm-status.s-replied, .crm-status.s-call { background:#fff1d6; color:var(--warn); }
.crm-status.s-pilot, .crm-status.s-paid { background:#dff3ea; color:var(--ok); } .crm-status.s-lost, .crm-status.s-no_reply { background:#f8e3e3; color:var(--bad); }
.rev { display:inline-block; font-size:.7rem; font-weight:700; padding:1px 7px; border-radius:999px; }
.rev-yes { background:#dff3ea; color:var(--ok); } .rev-no { background:#fff1d6; color:var(--warn); }
.proof { display:inline-block; font-size:.76rem; font-weight:700; padding:2px 8px; border-radius:999px; border:1px solid var(--line); }
.quality { font-size:.86rem; } .quality .q { font-weight:700; }
.fit { margin:6px 0 0; padding-left:18px; font-size:.86rem; }
.ev-quote { margin:2px 0; font-size:.84rem; color:#33475b; overflow-wrap:anywhere; }
details summary { cursor:pointer; color:var(--accent); font-size:.82rem; }
pre { white-space:pre-wrap; background:#f3f6fa; border:1px solid var(--line); border-radius:8px; padding:8px 10px; font-size:.8rem; margin:6px 0 0; }
code { background:#eef2f6; padding:1px 5px; border-radius:4px; font-size:.85em; }
a { color:var(--accent); }
footer { color:var(--muted); font-size:.8rem; margin-top:18px; }
.tabset { margin-top:16px; }
.tabset > input { position:absolute; opacity:0; pointer-events:none; }
.tabbar { display:flex; flex-wrap:wrap; gap:2px; border-bottom:2px solid var(--line); margin:16px 0 0; }
.tabbar label { cursor:pointer; padding:8px 14px; border:1px solid transparent; border-bottom:none; border-radius:8px 8px 0 0; color:var(--muted); font-weight:600; font-size:.9rem; margin-bottom:-2px; }
.tabbar label:hover { color:var(--ink); }
.tabset > section { display:none; margin-top:10px; }
#tab-top:checked ~ .tabbar label[for="tab-top"], #tab-crm:checked ~ .tabbar label[for="tab-crm"],
#tab-rank:checked ~ .tabbar label[for="tab-rank"], #tab-detail:checked ~ .tabbar label[for="tab-detail"],
#tab-runs:checked ~ .tabbar label[for="tab-runs"] { color:var(--accent); background:var(--card); border-color:var(--line); border-bottom:2px solid var(--card); }
#tab-top:checked ~ #p-top, #tab-crm:checked ~ #p-crm, #tab-rank:checked ~ #p-rank,
#tab-detail:checked ~ #p-detail, #tab-runs:checked ~ #p-runs { display:block; }
"""


def render_dashboard(state):
    run = last_run(state)
    ops = ranked_opportunities(state)
    tops = [o for o in ops if o["latest"]["verdict"] != "rejected"]
    picks = pick_top(state)
    counts = {k: sum(1 for o in ops if o["latest"]["verdict"] == k) for k in VERDICT_RANK}
    crm = prospects.counts(state)
    budget = prospects.outreach_budget(state)

    tiles = "".join('<div class="tile"><b>%s</b><span>%s</span></div>' % (_esc(v), _esc(k)) for k, v in [
        ("themes", len(ops)), ("validated", counts["validated"]), ("promising", counts["promising"]),
        ("rejected", counts["rejected"]), ("signals", run["stats"]["signals"] if run else 0),
        ("new this run", run["new_signals"] if run else 0),
        ("prospects", crm["total"]), ("hot leads", crm["hot"]), ("contacted", crm["contacted"]),
        ("replied+", crm["replied"]), ("paid pilot", crm["pilot"]), ("paid", crm["paid"]),
        ("pilot cash $", "%.2f" % crm["pilot_cash"]), ("MRR $", "%.2f" % crm["mrr"]),
    ])

    top_html = ""
    if picks:
        sol = {"name": inventor.NAME_SEEDS.get(picks["theme_id"], picks["label"])}
        try:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            built = (state.get("built") or {}).get(picks["theme_id"]) or {}
            rel = built.get("dir") or os.path.join("build", builder.slug(picks["theme_id"]))
            spec_path = os.path.join(base, rel, "solution.json")
            if os.path.exists(spec_path):
                with open(spec_path, "r", encoding="utf-8") as f:
                    sol = json.load(f)
        except Exception:  # noqa: BLE001 - dashboard must render even if a build file is unreadable
            pass
        tiers = "".join("<li><b>%s</b> — %s: %s</li>" % (_esc(t["name"]), _esc(t["price"]), _esc(t["includes"])) for t in sol.get("pricing", []))
        feats = "".join("<li>%s</li>" % _esc(f) for f in sol.get("features", []))
        pick_proof = prospects.proof(state, picks["theme_id"])
        top_html = ('<div class="top-grid"><div>'
                    '<p><strong>%s</strong> <span class="verdict %s">%s %s/100</span> <span class="proof">Priority %d/100 · customer proof: %s</span></p>'
                    '<p class="muted">%s</p>'
                    '<p>%s</p>'
                    '<p><strong>Target:</strong> %s</p>'
                    '<p><strong>Form:</strong> %s</p>'
                    '<p><strong>Why now:</strong> %s</p>%s'
                    '<h3>Founder fit</h3>%s'
                    '<h3>Competition</h3>%s</div><div>'
                    '<h3>MVP wedge &amp; features</h3><ul>%s</ul>'
                    '<h3>Pricing</h3><ul>%s</ul>'
                    '<h3>7-day experiment</h3><p>%s</p><p class="muted">%s</p>'
                    '</div></div>') % (
            _esc(sol.get("name")), picks["latest"]["verdict"], VERDICT_LABEL[picks["latest"]["verdict"]], picks["latest"]["score"],
            priority_of(picks), _esc(pick_proof["level_label"]),
            _esc(picks["label"]), _esc(sol.get("value_prop")), _esc(sol.get("customer")), _esc(sol.get("form")), _esc(sol.get("why_now")),
            _quality_html(picks["latest"]), _fit_html(picks.get("fit")), _competition_html(picks.get("competition")),
            feats, tiers, _esc(sol.get("first_experiment", {}).get("name", "")), _esc(sol.get("first_experiment", {}).get("pass", "")),
        )
    else:
        top_html = '<p class="muted">No validated or promising opportunity yet — let the hunter run again or broaden the themes.</p>'

    row_html = ""
    for o in ops:
        v = o["latest"]
        name = inventor.NAME_SEEDS.get(o["theme_id"], o["label"])
        fit_pct = (o.get("fit") or {}).get("score")
        gap_pct = (o.get("competition") or {}).get("gap_score")
        proof_label = prospects.proof(state, o["theme_id"])["level_label"]
        row_html += '<tr><td><strong>%s</strong><br><span class="muted">%s</span></td><td><span class="verdict %s">%s</span></td><td class="num">%d</td><td class="num">%d</td><td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td>%s</td></tr>' % (
            _esc(name), _esc(o["label"]), v["verdict"], VERDICT_LABEL[v["verdict"]], v["score"], v["counts"]["pain"], v["counts"]["change"],
            priority_of(o), fit_pct if fit_pct is not None else "—", gap_pct if gap_pct is not None else "—", _esc(proof_label))

    ops_html = ""
    for o in ops:
        v = o["latest"]
        name = inventor.NAME_SEEDS.get(o["theme_id"], o["label"])
        missing = "".join("<li>%s</li>" % _esc(m) for m in v.get("missing", []))
        hist = " → ".join("%d(%s)" % (h["score"], h["verdict"][0]) for h in o.get("history", [])[-6:])
        ops_html += (
            '<div class="op"><div class="op-head"><h3>%s</h3>'
            '<span class="verdict %s">%s %d/100</span>'
            '<span class="muted">%s</span></div>'
            '<p class="muted">%s · first seen %s · history: %s</p>%s%s%s%s%s%s'
            '<p class="muted">Witnesses: %s · evidence: %s</p></div>'
        ) % (
            _esc(name), v["verdict"], VERDICT_LABEL[v["verdict"]], v["score"], _esc(o["label"]),
            _esc(v["counts"]["sources"] and ", ".join(v["counts"]["sources"]) or "none"),
            _esc((o.get("first_seen") or "")[:10]), _esc(hist),
            _quality_html(v), _comp_bars(v["components"]),
            ('<ul class="missing">%s</ul>' % missing) if missing else "",
            _fit_html(o.get("fit")),
            _competition_html(o.get("competition")),
            _evidence_html(o.get("evidence")),
            _esc(", ".join(sorted({(e.get("author") or "") for e in o["evidence"] if e.get("type") == "pain" and e.get("author")}))),
            _esc(v["counts"]["evidence"]),
        )

    runs_html = ""
    for r in (state.get("runs") or [])[-8:]:
        runs_html += "<tr><td>%s</td><td class='num'>%d</td><td class='num'>%d</td><td class='num'>%d ok / %d err</td><td>%s</td></tr>" % (
            _esc(r["id"]), r["stats"]["tasks"], r["stats"]["signals"], r["stats"]["ok"], len(r["stats"]["errors"]),
            _esc(", ".join("%s:%d" % (k, v) for k, v in sorted(r.get("verdicts", {}).items()))))

    run_meta = ("run <code>%s</code> · finished %s · %d fetches, %d errors%s" % (
        _esc(run["id"]), _esc(run["finished_at"]), run["stats"]["tasks"], len(run["stats"]["errors"]),
        (" — " + "; ".join(sorted({e["error"] for e in run["stats"]["errors"]})[:3])) if run["stats"]["errors"] else ""
    )) if run else "no runs recorded yet"

    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>discovery-cycle dashboard</title><style>%s</style></head>
<body><header><h1>discovery-cycle</h1><p>Hunter → Validator → Customer Finder → Inventor → Builder. Evidence scores count phrases in cited public posts and are split by freshness and buying intent; each idea is also scored for founder fit and checked against known competitors. Ranking puts proven customers first, then verdict, then priority (demand + fit + gap).</p></header>
<main>
<div class="tiles">%s</div>
<p class="muted">%s</p>
<div class="tabset">
<input type="radio" name="tab" id="tab-top" checked>
<input type="radio" name="tab" id="tab-crm">
<input type="radio" name="tab" id="tab-rank">
<input type="radio" name="tab" id="tab-detail">
<input type="radio" name="tab" id="tab-runs">
<nav class="tabbar" role="tablist" aria-label="Sections">
<label for="tab-top">Top candidate</label>
<label for="tab-crm">Customer pipeline</label>
<label for="tab-rank">Ranking</label>
<label for="tab-detail">Detail</label>
<label for="tab-runs">Runs</label>
</nav>
<section id="p-top" role="tabpanel" aria-label="Top candidate"><h2>Top candidate this cycle</h2>%s</section>
<section id="p-crm" role="tabpanel" aria-label="Customer pipeline"><h2>Customer pipeline <span class="muted">(newest leads first; update statuses with <code>python3 -m discovery interactive</code> or <code>serve</code>)</span></h2>%s
<p class="muted">Intent is a phrase count, not a promise. Only a logged reply or payment counts as a customer.</p>
<p class="muted"><strong>Outreach safeguards:</strong> %s Today: %d of %d first contacts logged.</p></section>
<section id="p-rank" role="tabpanel" aria-label="Ranking"><h2>Ranking</h2><table><thead><tr><th>Opportunity</th><th>Verdict</th><th>Score</th><th>Pain</th><th>Change</th><th>Priority</th><th>Fit</th><th>Gap</th><th>Customer proof</th></tr></thead><tbody>%s</tbody></table>
<p class="muted">Scores are evidence counts, not market truth. A validated score still needs paying customers before it means revenue. Priority = 50%% demand score + 30%% founder fit + 20%% competitive gap.</p></section>
<section id="p-detail" role="tabpanel" aria-label="Detail"><h2>Detail</h2>%s</section>
<section id="p-runs" role="tabpanel" aria-label="Runs"><h2>Runs</h2><table><thead><tr><th>Run</th><th>Fetches</th><th>Signals</th><th>Fetches ok</th><th>Verdicts</th></tr></thead><tbody>%s</tbody></table></section>
</div>
<footer>Generated by discovery-cycle. Files: <code>output/latest_report.md</code>, <code>build/&lt;theme&gt;/</code>. Nothing was sent to anyone.</footer>
</main></body></html>""" % (CSS, tiles, run_meta, top_html, _pipeline_html(state), _esc(budget["note"]), budget["used_today"], budget["daily_limit"], row_html, ops_html, runs_html)


def render_report_md(state):
    run = last_run(state)
    ops = ranked_opportunities(state)
    picks = pick_top(state)
    lines = ["# discovery-cycle report", ""]
    if run:
        lines += [
            "Run `%s` — finished %s. %d fetches (%d ok), %d signals (%d new), %d errors." % (
                run["id"], run["finished_at"], run["stats"]["tasks"], run["stats"]["ok"],
                run["stats"]["signals"], run["new_signals"], len(run["stats"]["errors"])),
            "",
            "Verdicts: " + ", ".join("%s=%d" % kv for kv in run.get("verdicts", {}).items()),
            "Prospects: %d new this run, %d in the pipeline." % (run.get("prospects_new", 0), run.get("prospects_total", 0)),
            "",
        ]
    lines += ["## Ranking", "", "Order: customer proof first, then verdict, then priority (50% demand score + 30% founder fit + 20% competitive gap).", "",
              "| # | Opportunity | Verdict | Score | Priority | Fit | Gap | Proof | Pain | Change | Evidence |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for i, o in enumerate(ops, 1):
        v = o["latest"]
        fit = o.get("fit") or {}
        comp = o.get("competition") or {}
        lines.append("| %d | %s (%s) | %s | %d/100 | %d | %s | %s | %s | %d | %d | %d |" % (
            i, inventor.NAME_SEEDS.get(o["theme_id"], o["label"]), o["label"], v["verdict"], v["score"], priority_of(o),
            fit.get("score", "—"), comp.get("gap_score", "—"), prospects.proof(state, o["theme_id"])["level_label"],
            v["counts"]["pain"], v["counts"]["change"], v["counts"]["evidence"]))
    lines += ["", "Score components are counts of phrases in cited evidence: recurrence 25, severity 20, willingness to pay 20, momentum 15, solvability 10, competition gap 10. Allowed phrases are listed in discovery/vocab.py.", ""]
    for o in ops:
        v = o["latest"]
        lines += ["### %s — %s %d/100" % (inventor.NAME_SEEDS.get(o["theme_id"], o["label"]), v["verdict"], v["score"]), ""]
        lines += ["- Components: " + ", ".join("%s %d/%d" % (k, v["components"][k], COMP_MAX[k]) for k in COMP_ORDER)]
        lines += ["- Sources: " + (", ".join(v["counts"]["sources"]) or "none") + "; recent share: %s" % v["counts"]["recent_share"]]
        q = v.get("quality") or {}
        if q:
            lines += ["- Evidence quality: %s; %s; %s" % (q.get("freshness"), q.get("repetition"), q.get("buying"))]
        fit = o.get("fit") or {}
        if fit:
            lines += ["- Founder fit: %d/100 — %s" % (fit.get("score", 0), fit.get("notes", ""))]
        comp = o.get("competition") or {}
        if comp:
            lines += ["- Competition: %s (%d known products, pricing checked %s); gap score %s/100. Gap: %s" % (
                comp.get("saturation"), comp.get("product_count", 0), comp.get("checked_on"), comp.get("gap_score"), comp.get("gap", ""))]
            for p in comp.get("products") or []:
                lines += ["  - %s — approx. %s; complaint: %s (%d mentions in evidence)" % (p.get("name"), p.get("pricing"), p.get("complaint"), p.get("mentions", 0))]
        if v.get("missing"):
            lines += ["- Missing: " + "; ".join(v["missing"])]
        lines += ["- Evidence:", ""]
        for e in validator.top_evidence(o.get("evidence"), 5):
            lines += ["  - [%s](%s) — %s" % (e.get("title") or "link", e.get("url") or "#", (e.get("text") or "")[:160].replace("\n", " "))]
        lines += [""]
    if picks:
        sol_path = "build/%s/solution.json" % picks["theme_id"]
        lines += ["## Top candidate", "", "**%s** — %s. Package: `build/%s/`. Spec: `%s`." % (inventor.NAME_SEEDS.get(picks["theme_id"], picks["label"]), picks["label"], picks["theme_id"], sol_path), ""]
    else:
        lines += ["## Top candidate", "", "None. No theme reached 'promising' or 'validated' yet.", ""]
    crm = prospects.counts(state)
    budget = prospects.outreach_budget(state)
    lines += ["## Customer pipeline", "",
              "Proof: %s. Prospects %d · hot (untouched) %d · contacted %d · replied or further %d · calls %d · paid pilot %d ($%.2f) · paid recurring %d ($%.2f MRR) · collected $%.2f." % (
                  prospects.proof(state)["level_label"], crm["total"], crm["hot"], crm["contacted"], crm["replied"], crm["call"],
                  crm["pilot"], crm["pilot_cash"], crm["paid"], crm["mrr"], crm["collected"]), "",
              "| # | Prospect | Theme | Intent | Status | Reviewed | Amount | Post | Id |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for i, p in enumerate(prospects.list_prospects(state)[:15], 1):
        lines.append("| %d | %s | %s | %d/100 (%s) | %s | %s | %s | [post](%s) | `%s` |" % (
            i, (p.get("author") or "anon").replace("|", "/"), p.get("label"), p.get("intent", 0), p.get("tier"),
            p.get("status"), "yes" if prospects.is_reviewed(p) else "no",
            ("$%s" % p.get("amount")) if p.get("amount") else "—", p.get("url") or "#", p.get("id")))
    lines += ["", "Drafted first messages for each prospect are in the built package's `outreach.md` and in the interactive console.",
              "", "**Outreach safeguards:** %s Today: %d of %d first contacts logged." % (budget["note"], budget["used_today"], budget["daily_limit"]), ""]
    if run and run["stats"]["errors"]:
        lines += ["## Fetch errors", ""] + ["- %s / %s (%s): %s" % (e["theme"], e["kind"], e["query"], e["error"]) for e in run["stats"]["errors"]] + [""]
    lines += ["## Limits", "", "- Evidence is public posts and headlines; no customer interviews or product test.",
              "- Evidence quality separates recent from old posts (a post counts as recent within 180 days), distinct people from one person posting repeatedly, and explicit buying intent from general tool/service talk.",
              "- Competitor pricing in discovery/competitors.py is approximate and stamped with its check date; verify on vendor sites before quoting it. Live review snippets come from public Hacker News comments only when the network allows.",
              "- Founder fit is scored against the editable PROFILE in discovery/founder.py (skills, budget, time, reach, path); edit it for your own situation.",
              "- Reddit is blocked from this workspace (403) and is not scanned; paid industry reports are not scanned.",
              "- A 'validated' verdict means the evidence phrases are present, not that anyone has paid. Revenue proof = logged replies, calls, paid pilots and recurring payments, not phrase counts.",
              "- Prospect intent is a phrase count on one public post. Messages are drafted, never sent; a draft must be human-reviewed before it can be marked queued/contacted (editing it invalidates the review), and at most %d first contacts can be logged per day." % prospects.DAILY_CONTACT_LIMIT, ""]
    return "\n".join(lines)
