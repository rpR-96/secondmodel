"""CLI: python3 -m discovery [run] [--days 180] [--themes id1,id2] [--no-build] [--quiet] [--base DIR]"""
import argparse
import os
import sys

from . import pipeline
from .themes import THEMES


def main(argv=None):
    p = argparse.ArgumentParser(prog="discovery", description="Run one pass of the discovery cycle (Hunter -> Validator -> Inventor -> Builder).")
    p.add_argument("--days", type=int, default=180, help="recency window for HN recent search (default 180)")
    p.add_argument("--themes", default="", help="comma-separated theme ids to scan (default: all in themes.py)")
    p.add_argument("--no-build", action="store_true", help="skip the Builder package for this run")
    p.add_argument("--quiet", action="store_true", help="only print the final summary lines")
    p.add_argument("--base", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   help="directory holding data/, output/, build/ (default: the discovery-cycle folder)")
    a = p.parse_args(argv)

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
    print("outputs: %s" % os.path.join(a.base, "output", "dashboard.html"))
    return 0 if run["stats"]["ok"] > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
