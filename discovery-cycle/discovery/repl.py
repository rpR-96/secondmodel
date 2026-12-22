"""Interactive terminal console for the customer-first cycle.

Commands are checked against real state; every 'mark' is the operator
reporting what they actually did or heard, saved with a timestamp and note.
"""
from . import pipeline, prospects, store
from .themes import THEMES

HELP = """commands:
  run [theme ...]                 fetch, score, find prospects, build package for the top pick (default: all themes)
  status                          last run, pipeline counts, top opportunities
  prospects [theme]               list prospects (untouched first, then by intent)
  show <id|#>                     one prospect: quote, intent reasons, status history, draft
  draft <id|#>                    print the first message (and the offer for after a reply)
  review <id|#>                  record that you read and edited the draft (needed before queued/contacted; editing the draft again invalidates it)
  mark <id|#> <status> [note]     record what you did: """ + " | ".join(prospects.STATUS_IDS) + """
                                  add amount=99 for pilot/paid (money actually received); max """ + str(prospects.DAILY_CONTACT_LIMIT) + """ first contacts per day
  next                            prioritized next actions
  build <theme>                   build the package for a validated/promising theme
  themes                          list theme ids
  help | quit"""


def _theme(tid):
    return next((t for t in THEMES if t["id"] == tid), None)


def _print_prospect(p, out):
    posted = "  posted %s" % str(p["date"])[:10] if p.get("date") else ""
    out("#%s  %s  intent %d/100 (%s)  [%s]  %s%s" % (p["id"].split(":")[-1], p.get("author"), p.get("intent", 0), p.get("tier"), p.get("status"), p.get("label"), posted))
    out("   %s  %s" % (p.get("title") or "", p.get("url") or ""))
    out("   \"%s\"" % (p.get("quote") or "")[:200].replace("\n", " "))
    out("   why: " + ("; ".join(p.get("reasons") or []) or "weak signal"))


def run_repl(base_dir, days=180, input_fn=input, print_fn=print):
    path = pipeline.state_path(base_dir)

    def out(*a, **kw):
        print_fn(*a, **kw)

    out("discovery-cycle interactive console. Type 'help' for commands.")
    while True:
        try:
            line = input_fn("dc> ")
        except (EOFError, KeyboardInterrupt):
            out("")
            return 0
        line = (line or "").strip()
        if not line:
            continue
        cmd, _, rest = line.partition(" ")
        rest = rest.strip()
        state = store.load(path)
        try:
            if cmd in ("quit", "exit"):
                return 0
            elif cmd == "help":
                out(HELP)
            elif cmd == "themes":
                for t in THEMES:
                    out("%-24s %s" % (t["id"], t["label"]))
            elif cmd == "run":
                wanted = rest.split()
                unknown = [w for w in wanted if not _theme(w)]
                if unknown:
                    out("unknown theme id(s): %s" % ", ".join(unknown))
                    continue
                themes = [t for t in THEMES if t["id"] in wanted] if wanted else THEMES
                out("running %d theme(s)..." % len(themes))
                run = pipeline.run_cycle(base_dir, themes=themes, days=days, build=True)
                out("run %s: verdicts %s, %d signals (+%d new), %d new prospects, built %s" % (
                    run["id"], ", ".join("%s=%d" % kv for kv in run["verdicts"].items()),
                    run["stats"]["signals"], run["new_signals"], run["prospects_new"], run["built"] or "nothing"))
                for a in prospects.next_actions(store.load(path), 5):
                    out("  next: %s [%s] %s" % (a["author"], a["id"].split(":")[-1], a["action"]))
            elif cmd == "status":
                run = (state.get("runs") or [None])[-1]
                if run:
                    out("last run %s (%s): %d/%d fetches ok, %d signals, verdicts %s" % (
                        run["id"], run.get("finished_at", ""), run["stats"]["ok"], run["stats"]["tasks"], run["stats"]["signals"],
                        ", ".join("%s=%d" % kv for kv in run.get("verdicts", {}).items())))
                c = prospects.counts(state)
                out("prospects %d | hot untouched %d | contacted %d | replied+ %d | pilot %d ($%.2f) | paid %d ($%.2f MRR)" % (
                    c["total"], c["hot"], c["contacted"], c["replied"], c["pilot"], c["pilot_cash"], c["paid"], c["mrr"]))
                out("customer proof: %s | today's first contacts: %d/%d" % (
                    prospects.proof(state)["level_label"], prospects.outreach_budget(state)["used_today"], prospects.DAILY_CONTACT_LIMIT))
                recs = [o for o in state.get("opportunities", {}).values() if o.get("latest")]
                recs.sort(key=lambda o: (o["latest"]["verdict"] != "rejected", o["latest"]["score"]), reverse=True)
                for o in recs[:5]:
                    out("  %-28s %-9s %d/100  prospects=%d" % (
                        o.get("label"), o["latest"]["verdict"], o["latest"]["score"],
                        sum(1 for p in state.get("prospects", {}).values() if p.get("theme_id") == o["theme_id"])))
            elif cmd == "prospects":
                listed = prospects.list_prospects(state, theme_id=rest or None)
                if not listed:
                    out("no prospects yet" + (" for " + rest if rest else "") + "; run the cycle first")
                for i, p in enumerate(listed[:20], 1):
                    out("[%d] %-3s %3d  %-10s %-16s %-22s %s" % (
                        i, p.get("tier"), p.get("intent", 0), p.get("status"), p.get("author"), p.get("theme_id"), p["id"].split(":")[-1]))
            elif cmd in ("show", "draft", "mark", "review"):
                parts = rest.split(None, 2)
                if not parts:
                    out("usage: %s <id|#>" % cmd)
                    continue
                p = prospects.resolve(state, parts[0])
                if p is None:
                    out("no prospect matches %r (try 'prospects')" % parts[0])
                    continue
                if cmd == "show":
                    _print_prospect(p, out)
                    out("   review: %s" % ("reviewed" if prospects.is_reviewed(p) else "not reviewed"))
                    for h in (p.get("history") or [])[-5:]:
                        out("   %s  %-9s %s%s" % (h.get("ts", ""), h.get("status"), h.get("note", ""),
                                                  ("  $%s" % h["amount"]) if h.get("amount") is not None else ""))
                    out("--- first message ---")
                    out(p.get("draft") or "")
                    if p.get("offer_message"):
                        out("--- after a reply ---")
                        out(p["offer_message"])
                elif cmd == "draft":
                    out(p.get("draft") or "")
                    if p.get("offer_message"):
                        out("--- after a reply ---")
                        out(p["offer_message"])
                elif cmd == "review":
                    rec = prospects.mark_reviewed(state, p["id"])
                    store.save(path, state)
                    pipeline.write_outputs(base_dir, state)
                    out("%s: draft marked reviewed. Nothing was sent." % rec.get("author"))
                else:
                    if len(parts) < 2:
                        out("usage: mark <id|#> <status> [amount=99] [note]")
                        continue
                    note = parts[2] if len(parts) > 2 else ""
                    amount = None
                    tokens = []
                    for tok in note.split():
                        if tok.lower().startswith("amount=") and amount is None:
                            amount = tok.split("=", 1)[1]
                        else:
                            tokens.append(tok)
                    try:
                        rec = prospects.set_status(state, p["id"], parts[1], " ".join(tokens), amount=amount)
                    except ValueError as e:
                        out(str(e))
                        continue
                    store.save(path, state)
                    pipeline.write_outputs(base_dir, state)
                    out("%s -> %s (%s)%s" % (rec.get("author"), rec["status"], rec.get("updated_at"),
                                             ("  $%s" % rec["amount"]) if rec.get("amount") is not None else ""))
            elif cmd == "next":
                acts = prospects.next_actions(state, 15)
                if not acts:
                    out("no next actions; run the cycle to find prospects")
                for a in acts:
                    out("%-3s %s [%s] %s" % (a["status"], a["author"], a["id"].split(":")[-1], a["action"]))
            elif cmd == "build":
                t = _theme(rest.split()[0]) if rest else None
                if t is None:
                    out("usage: build <theme-id> (see 'themes')")
                    continue
                try:
                    info = pipeline.build_theme(base_dir, state, t)
                except ValueError as e:
                    out(str(e))
                    continue
                out("built %s -> %s/ (%d files)" % (info.get("name"), info.get("dir"), len(info.get("files", []))))
            else:
                out("unknown command %r; type 'help'" % cmd)
        except Exception as e:  # noqa: BLE001 - keep the console alive and show the error
            out("error: %s: %s" % (type(e).__name__, e))
