"""CLI for the customer-first discovery cycle.

  python3 -m discovery [run] [--days 180] [--themes id1,id2] [--no-build] [--quiet]
  python3 -m discovery interactive
  python3 -m discovery serve [--port 8020]

A bare flag list (no subcommand) is treated as `run`, as before.
"""
import argparse
import os
import sys

from . import pipeline
from .themes import THEMES

DEFAULT_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _parser():
    p = argparse.ArgumentParser(
        prog="discovery",
        description="Customer-first discovery cycle: Hunter -> Validator -> Customer Finder -> Inventor -> Builder.",
        epilog="Commands: run (default), interactive (terminal console), serve (local web console).")
    sub = p.add_subparsers(dest="cmd", metavar="{run,interactive,serve}")

    r = sub.add_parser("run", help="run one full cycle and print the summary")
    r.add_argument("--days", type=int, default=180, help="recency window for HN recent search (default 180)")
    r.add_argument("--themes", default="", help="comma-separated theme ids to scan (default: all in themes.py)")
    r.add_argument("--no-build", action="store_true", help="skip the Builder package for this run")
    r.add_argument("--quiet", action="store_true", help="only print the final summary lines")
    r.add_argument("--base", default=DEFAULT_BASE, help="directory holding data/, output/, build/ (default: the discovery-cycle folder)")

    i = sub.add_parser("interactive", help="open the terminal console (prospects, drafts, mark, next)")
    i.add_argument("--days", type=int, default=180, help="recency window used by the console's run command")
    i.add_argument("--base", default=DEFAULT_BASE)

    s = sub.add_parser("serve", help="open the local web console on http://127.0.0.1:8020/")
    s.add_argument("--port", type=int, default=8020, help="port on 127.0.0.1 (default 8020)")
    s.add_argument("--host", default="127.0.0.1", help="loopback host only (default 127.0.0.1)")
    s.add_argument("--base", default=DEFAULT_BASE)
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in ("run", "interactive", "serve", "-h", "--help"):
        argv = ["run"] + argv
    p = _parser()
    a = p.parse_args(argv)
    if a.cmd is None:
        p.print_help()
        return 0

    if a.cmd == "run":
        themes = THEMES
        if a.themes:
            wanted = {s.strip() for s in a.themes.split(",") if s.strip()}
            unknown = wanted - {t["id"] for t in THEMES}
            if unknown:
                p.error("unknown theme id(s): %s" % ", ".join(sorted(unknown)))
            themes = [t for t in THEMES if t["id"] in wanted]
        log = None if a.quiet else print
        run = pipeline.run_cycle(a.base, themes=themes, days=a.days, build=not a.no_build, log=log)
        print("run %s: %d/%d fetches ok, %d signals (%d new), verdicts %s, built %s" % (
            run["id"], run["stats"]["ok"], run["stats"]["tasks"], run["stats"]["signals"], run["new_signals"],
            ", ".join("%s=%d" % kv for kv in run["verdicts"].items()),
            run["built"] or "nothing"))
        print("prospects: +%d new, %d in the pipeline" % (run["prospects_new"], run["prospects_total"]))
        print("outputs: %s" % os.path.join(a.base, "output", "dashboard.html"))
        return 0 if run["stats"]["ok"] > 0 else 1

    if a.cmd == "interactive":
        from .repl import run_repl
        return run_repl(a.base, days=a.days)

    if a.cmd == "serve":
        from . import server
        try:
            return server.serve(a.base, host=a.host, port=a.port)
        except ValueError as e:
            print("serve: %s" % e, file=sys.stderr)
            return 2
        except OSError as e:
            print("serve: cannot listen on %s:%d (%s)" % (a.host, a.port, e), file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
