"""Local web console for the customer-first cycle (stdlib only).

Binds to loopback, serves three static files and a small JSON API.
It writes only data/state.json and the files under output/ and build/.
No login, so it refuses any Host or Origin that is not loopback.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import dashboard, inventor, pipeline, prospects, store, validator
from .themes import THEMES

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
MAX_BODY = 64 * 1024
MAX_NOTE = 500
MAX_DAYS = 3650
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/console.css": ("console.css", "text/css; charset=utf-8"),
    "/console.js": ("console.js", "text/javascript; charset=utf-8"),
}
SEC_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Content-Security-Policy",
     "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
     "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"),
)


def _run_text(run):
    if not run:
        return "No run recorded yet."
    st = run.get("stats") or {}
    verdicts = ", ".join("%s=%d" % kv for kv in sorted((run.get("verdicts") or {}).items()))
    return ("Last run %s (%s): %s/%s fetches ok, %s signals (+%s new), %s new prospects, %s in the pipeline. "
            "Verdicts: %s. Built: %s." % (
                run.get("id"), (run.get("finished_at") or "")[:19], st.get("ok", 0), st.get("tasks", 0),
                st.get("signals", 0), run.get("new_signals", 0), run.get("prospects_new", 0),
                run.get("prospects_total", 0), verdicts or "none", run.get("built") or "nothing"))


def public_prospect(p):
    keys = ("id", "author", "theme_id", "label", "title", "url", "quote", "intent", "tier",
            "reasons", "status", "updated_at", "draft", "offer_message", "amount", "reviewed_at",
            "date")
    out = {k: p.get(k) for k in keys}
    out["reasons"] = list(p.get("reasons") or [])
    out["reviewed"] = prospects.is_reviewed(p)
    out["history"] = [{"ts": h.get("ts"), "status": h.get("status"), "note": h.get("note", ""),
                       "amount": h.get("amount")}
                      for h in (p.get("history") or [])[-3:]]
    return out


COMPONENT_LABELS = {
    "recurrence": "Recurrence", "severity": "Severity", "willingness_to_pay": "Willingness to pay",
    "momentum": "Momentum", "solvability": "Solvability", "gap": "Gap",
}
CHECK_LABELS = {
    "real": "People describe a real problem", "recurring": "It recurs over time",
    "repeated": "Repeated by distinct voices", "costly": "It costs money or time",
    "worth_paying": "Someone says they would pay", "solvable": "Solvable with software or a service",
    "timely": "Recent / rising",
}


def opportunity_payload(state, theme_id):
    """Everything known about one opportunity: scores with their parts, evidence, fit, competitors, solution."""
    theme = next((t for t in THEMES if t["id"] == theme_id), None)
    op = (state.get("opportunities") or {}).get(theme_id) if theme else None
    if not op or not op.get("latest"):
        return None
    v = op["latest"]
    fit = op.get("fit") or {}
    comp = op.get("competition") or {}
    component_values = v.get("components") or {}
    components = [{"key": k, "label": COMPONENT_LABELS.get(k, k), "points": component_values.get(k), "max": w}
                  for k, w in validator.WEIGHTS.items()]
    checks = v.get("checks") or {}
    solution = None
    if v.get("verdict") != "rejected":
        solution = inventor.invent(theme, v, fit=fit, competition=comp)
    evidence = [{"title": e.get("title"), "url": e.get("url"), "author": e.get("author"), "date": e.get("date"),
                 "type": e.get("type"), "source": e.get("source"), "quote": (e.get("text") or "")[:320]}
                for e in validator.top_evidence(op.get("evidence") or [], limit=6)]
    return {
        "theme_id": theme_id, "label": theme["label"], "name": inventor.NAME_SEEDS.get(theme_id, theme["label"]),
        "verdict": v.get("verdict"), "score": v.get("score"), "form": v.get("form"),
        "components": components,
        "checks": [{"key": k, "label": CHECK_LABELS.get(k, k), "passed": bool(checks.get(k))} for k in CHECK_LABELS],
        "missing": list(v.get("missing") or []),
        "counts": v.get("counts") or {}, "quality": v.get("quality") or {}, "matched": v.get("matched") or {},
        "priority": dashboard.priority_of(op),
        "priority_parts": {
            "validation": v.get("score"),
            "fit": fit.get("score", dashboard.NEUTRAL_FIT) if fit else dashboard.NEUTRAL_FIT,
            "gap": comp.get("gap_score", 50) if comp else 50,
        },
        "fit": fit or None, "competition": comp or None, "solution": solution,
        "proof": prospects.proof(state, theme_id),
        "evidence": evidence,
    }


def state_payload(state):
    table = state.get("prospects", {})
    c = prospects.counts(state)
    ops = []
    for o in dashboard.ranked_opportunities(state):
        v = o["latest"]
        tid = o["theme_id"]
        recs = [p for p in table.values() if p.get("theme_id") == tid]
        built = (state.get("built") or {}).get(tid) or {}
        counts = v.get("counts") or {}
        q = v.get("quality") or {}
        fit = o.get("fit") or {}
        comp = o.get("competition") or {}
        ops.append({
            "theme_id": tid, "label": o["label"], "name": inventor.NAME_SEEDS.get(tid, o["label"]),
            "verdict": v["verdict"], "score": v["score"], "pain": counts.get("pain", 0), "change": counts.get("change", 0),
            "priority": dashboard.priority_of(o),
            "fit": fit.get("score"),
            "gap": comp.get("gap_score"),
            "saturation": comp.get("saturation"),
            "proof": prospects.proof(state, tid)["level_label"],
            "quality": {"freshness": q.get("freshness"), "repetition": q.get("repetition"), "buying": q.get("buying")} if q else None,
            "prospects": len(recs),
            "hot": sum(1 for p in recs if p.get("tier") == "hot" and p.get("status") in ("new", "queued")),
            "built": (built["dir"] + "/") if built.get("dir") else None,
        })
    listed = prospects.list_prospects(state)
    return {
        "generated_at": store.now_iso(),
        "tiles": [
            {"label": "themes", "value": len(ops)},
            {"label": "validated", "value": sum(1 for o in ops if o["verdict"] == "validated")},
            {"label": "promising", "value": sum(1 for o in ops if o["verdict"] == "promising")},
            {"label": "rejected", "value": sum(1 for o in ops if o["verdict"] == "rejected")},
            {"label": "signals", "value": (dashboard.last_run(state) or {}).get("stats", {}).get("signals", 0)},
            {"label": "new this run", "value": (dashboard.last_run(state) or {}).get("new_signals", 0)},
        ],
        "crm_tiles": [
            {"label": "prospects", "value": c["total"]}, {"label": "hot untouched", "value": c["hot"]},
            {"label": "contacted", "value": c["contacted"]}, {"label": "replied+", "value": c["replied"]},
            {"label": "pilot", "value": c["pilot"]}, {"label": "paid", "value": c["paid"]},
            {"label": "pilot cash $", "value": "%.2f" % c["pilot_cash"]},
            {"label": "MRR $", "value": "%.2f" % c["mrr"]},
        ],
        "proof": prospects.proof(state),
        "outreach_budget": prospects.outreach_budget(state),
        "status_counts": [{"id": s, "label": label, "count": c["by_status"].get(s, 0)}
                          for s, label in prospects.STATUSES],
        "run_meta": _run_text(dashboard.last_run(state)),
        "next_actions": prospects.next_actions(state, 12),
        "opportunities": ops,
        "prospects": [public_prospect(p) for p in listed],
        "prospect_total": len(listed),
        "statuses": [{"id": s, "label": label} for s, label in prospects.STATUSES],
        "themes": [{"id": t["id"], "label": t["label"]} for t in THEMES],
    }


def _run_summary(run):
    st = run["stats"]
    return {"id": run["id"], "finished_at": run["finished_at"], "signals": st["signals"], "new_signals": run["new_signals"],
            "prospects_new": run["prospects_new"], "prospects_total": run["prospects_total"], "verdicts": run["verdicts"],
            "built": run["built"], "ok": st["ok"], "tasks": st["tasks"], "errors": len(st["errors"])}


class ConsoleHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "discovery-console/1"
    sys_version = ""

    def log_message(self, fmt, *args):  # keep the terminal clean
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").strip()
        if host.startswith("["):
            name = host[1:].split("]", 1)[0]
        else:
            name = host.rsplit(":", 1)[0] if ":" in host else host
        return name.lower() in LOOPBACK_HOSTS

    def _send(self, status, ctype, body):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in SEC_HEADERS:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "loopback Host required"})
        parts = urlsplit(self.path)
        path = parts.path
        try:
            if path in ASSETS:
                name, ctype = ASSETS[path]
                with open(os.path.join(self.server.web_dir, name), "rb") as f:
                    return self._send(200, ctype, f.read())
            if path == "/api/state":
                return self._json(200, state_payload(store.load(pipeline.state_path(self.server.base_dir))))
            if path == "/api/opportunity":
                tid = (parse_qs(parts.query).get("theme") or [""])[0]
                if tid not in {t["id"] for t in THEMES}:
                    return self._json(400, {"error": "theme must be one of the theme ids in themes.py"})
                detail = opportunity_payload(store.load(pipeline.state_path(self.server.base_dir)), tid)
                if detail is None:
                    return self._json(404, {"error": "no opportunity stored for that theme yet; run the cycle first"})
                return self._json(200, detail)
            if path == "/favicon.ico":
                return self._send(204, "text/plain", b"")
            return self._json(404, {"error": "not found"})
        except RuntimeError as e:
            return self._json(500, {"error": str(e)})
        except OSError as e:
            return self._json(500, {"error": "server i/o error: %s" % e})

    do_HEAD = do_GET

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"error": "loopback Host required"})
        origin = self.headers.get("Origin")
        if origin is not None and (urlsplit(origin).hostname or "").lower() not in LOOPBACK_HOSTS:
            return self._json(403, {"error": "cross-origin request refused"})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self._json(415, {"error": "Content-Type must be application/json"})
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            return self._json(400, {"error": "bad Content-Length"})
        if length <= 0:
            return self._json(400, {"error": "empty body"})
        if length > MAX_BODY:
            return self._json(413, {"error": "body too large"})
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._json(400, {"error": "body is not valid JSON"})
        if not isinstance(body, dict):
            return self._json(400, {"error": "body must be a JSON object"})
        try:
            status, obj = self._dispatch(urlsplit(self.path).path, body)
        except RuntimeError as e:
            status, obj = 500, {"error": str(e)}
        except OSError as e:
            status, obj = 500, {"error": "server i/o error: %s" % e}
        return self._json(status, obj)

    def _dispatch(self, path, body):
        base = self.server.base_dir
        if path == "/api/run":
            return self._run(base, body)
        if path == "/api/prospect":
            return self._prospect(base, body)
        if path == "/api/review":
            return self._review(base, body)
        if path == "/api/build":
            return self._build(base, body)
        return 404, {"error": "not found"}

    def _run(self, base, body):
        themes = body.get("themes", [])
        days = body.get("days", 180)
        build = body.get("build", True)
        if not isinstance(themes, list) or len(themes) > 50 or not all(isinstance(t, str) for t in themes):
            return 400, {"error": "themes must be a list of theme id strings"}
        unknown = sorted(set(themes) - {t["id"] for t in THEMES})
        if unknown:
            return 400, {"error": "unknown theme id(s): " + ", ".join(unknown)}
        if isinstance(days, bool) or not isinstance(days, int) or not 1 <= days <= MAX_DAYS:
            return 400, {"error": "days must be a whole number between 1 and %d" % MAX_DAYS}
        if not isinstance(build, bool):
            return 400, {"error": "build must be true or false"}
        chosen = [t for t in THEMES if t["id"] in set(themes)] if themes else THEMES
        if not self.server.lock.acquire(blocking=False):
            return 409, {"error": "a cycle is already running; wait for it to finish"}
        try:
            run = pipeline.run_cycle(base, themes=chosen, days=days, build=build)
        finally:
            self.server.lock.release()
        return 200, {"run": _run_summary(run)}

    def _prospect(self, base, body):
        pid = body.get("id")
        status = body.get("status")
        note = body.get("note", "")
        amount = body.get("amount")
        if not isinstance(pid, str) or not pid or len(pid) > 120:
            return 400, {"error": "id must be a prospect id string"}
        if not isinstance(status, str) or status not in prospects.STATUS_IDS:
            return 400, {"error": "unknown status; use one of: " + ", ".join(prospects.STATUS_IDS)}
        if not isinstance(note, str):
            return 400, {"error": "note must be a string"}
        note = note.strip()
        if len(note) > MAX_NOTE:
            return 400, {"error": "note is longer than %d characters" % MAX_NOTE}
        if amount is not None and not isinstance(amount, (int, float, str)):
            return 400, {"error": "amount must be a number"}
        with self.server.lock:
            path = pipeline.state_path(base)
            state = store.load(path)
            if body.get("review") is True:
                try:
                    prospects.mark_reviewed(state, pid)
                except KeyError:
                    return 404, {"error": "no prospect with that id; the pipeline changed, reload the page"}
            try:
                rec = prospects.set_status(state, pid, status, note, amount=amount)
            except KeyError:
                return 404, {"error": "no prospect with that id; the pipeline changed, reload the page"}
            except ValueError as e:
                return 400, {"error": str(e)}
            store.save(path, state)
            pipeline.write_outputs(base, state)
        return 200, public_prospect(rec)

    def _review(self, base, body):
        """Mark a draft as human-reviewed (records who/when; never sends anything)."""
        pid = body.get("id")
        if not isinstance(pid, str) or not pid or len(pid) > 120:
            return 400, {"error": "id must be a prospect id string"}
        with self.server.lock:
            path = pipeline.state_path(base)
            state = store.load(path)
            try:
                rec = prospects.mark_reviewed(state, pid)
            except KeyError:
                return 404, {"error": "no prospect with that id; the pipeline changed, reload the page"}
            store.save(path, state)
            pipeline.write_outputs(base, state)
        return 200, public_prospect(rec)

    def _build(self, base, body):
        tid = body.get("theme")
        theme = next((t for t in THEMES if t["id"] == tid), None) if isinstance(tid, str) else None
        if theme is None:
            return 400, {"error": "theme must be one of the theme ids in themes.py"}
        with self.server.lock:
            path = pipeline.state_path(base)
            state = store.load(path)
            try:
                info = pipeline.build_theme(base, state, theme)
            except ValueError as e:
                return 400, {"error": str(e)}
            n = sum(1 for p in state.get("prospects", {}).values() if p.get("theme_id") == tid)
        return 200, {"name": info["name"], "dir": info["dir"], "files": info["files"], "prospects": n, "built_at": info["built_at"]}


class ConsoleServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, base_dir, host="127.0.0.1", port=8020):
        if host == "localhost":
            host = "127.0.0.1"
        if host != "127.0.0.1":
            raise ValueError("the console binds to 127.0.0.1 only (it has no login)")
        self.base_dir = os.path.abspath(base_dir)
        self.web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
        self.lock = threading.Lock()
        super().__init__((host, port), ConsoleHandler)
        self.port = self.server_address[1]


def serve(base_dir, host="127.0.0.1", port=8020, log=print):
    server = ConsoleServer(base_dir, host=host, port=port)
    log("console: http://%s:%d/  (Ctrl+C to stop)" % (host, server.port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("\nstopped")
    finally:
        server.server_close()
    return 0
