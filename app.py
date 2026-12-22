#!/usr/bin/env python3
"""SecondModel MVP server - Python standard library only.

Run:  python3 app.py            (http://localhost:8000)
API:  /api/health /api/catalog /api/scan /api/route /api/events /api/stats /api/events/clear
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import engine
import router

VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = ROOT / "data"
EVENTS_FILE = DATA / "events.jsonl"
MAX_BODY = 64 * 1024
MAX_EVENTS = 2000

_lock = threading.Lock()

MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
}


class BadRequest(Exception):
    pass


# --------------------------------------------------------------------------- storage

def _read_events() -> list[dict]:
    if not EVENTS_FILE.exists():
        return []
    events = []
    try:
        with EVENTS_FILE.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # skip a torn line, never crash the dashboard
    except OSError:
        return []
    return events


def append_event(ev: dict) -> None:
    DATA.mkdir(exist_ok=True)
    with _lock:
        events = _read_events()
        with EVENTS_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ev, ensure_ascii=False) + "\n")
        # keep the log bounded: rewrite only when it grows past the cap
        if len(events) + 1 > MAX_EVENTS:
            keep = (events + [ev])[-MAX_EVENTS:]
            tmp = EVENTS_FILE.with_suffix(".tmp")
            with tmp.open("w", encoding="utf-8") as fh:
                for e in keep:
                    fh.write(json.dumps(e, ensure_ascii=False) + "\n")
            tmp.replace(EVENTS_FILE)


def list_events(limit: int = 50) -> list[dict]:
    with _lock:
        events = _read_events()
    return events[-limit:][::-1]


def clear_events() -> int:
    with _lock:
        events = _read_events()
        DATA.mkdir(exist_ok=True)
        EVENTS_FILE.write_text("", encoding="utf-8")
    return len(events)


def compute_stats() -> dict:
    with _lock:
        events = _read_events()
    total = len(events)
    statuses = Counter(e.get("status", "unknown") for e in events)
    attempts_total = refusals = 0
    models: dict[str, dict] = {}
    for e in events:
        for a in e.get("attempts", []):
            entry = a.get("entry", "?")
            m = models.setdefault(entry, {"entry": entry, "attempts": 0, "refusals": 0, "served": 0})
            m["attempts"] += 1
            attempts_total += 1
            if a.get("outcome") == "refused":
                m["refusals"] += 1
                refusals += 1
            elif a.get("outcome") == "ok":
                m["served"] += 1
    for m in models.values():
        m["refusal_rate"] = round(m["refusals"] / m["attempts"], 3) if m["attempts"] else 0.0
    served = sum(1 for e in events if e.get("served_by"))
    fell_over = statuses.get("failover", 0) + statuses.get("recovered", 0)
    return {
        "total": total,
        "served": served,
        "blocked": statuses.get("blocked", 0),
        "statuses": dict(statuses),
        "attempts": attempts_total,
        "refusals": refusals,
        "refusal_rate": round(refusals / attempts_total, 3) if attempts_total else 0.0,
        "failover_share": round(fell_over / total, 3) if total else 0.0,
        "models": sorted(models.values(), key=lambda x: -x["attempts"]),
        "recent": events[-20:][::-1],
    }


# --------------------------------------------------------------------------- handlers

class Handler(BaseHTTPRequestHandler):
    server_version = "SecondModel/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # concise request log
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ---- responses

    def _headers(self, code: int, content_type: str, length: int) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, code: int, payload) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def _file(self, rel: str) -> None:
        target = (STATIC / rel).resolve()
        try:
            target.relative_to(STATIC.resolve())
        except ValueError:
            return self._json(404, {"error": "not found"})
        if not target.is_file():
            return self._json(404, {"error": "not found"})
        body = target.read_bytes()
        self._headers(200, MIME.get(target.suffix.lower(), "application/octet-stream"), len(body))
        self.wfile.write(body)

    # ---- GET

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path in ("/", "/index.html"):
                return self._file("index.html")
            if path in ("/app", "/app/"):
                return self._file("app.html")
            if path == "/api/health":
                return self._json(200, {"ok": True, "service": "secondmodel", "version": VERSION})
            if path == "/api/catalog":
                return self._json(200, {
                    "catalog": engine.catalog(),
                    "default_chain": router.DEFAULT_CHAIN,
                    "samples": engine.SAMPLES,
                    "max_prompt": engine.MAX_PROMPT,
                })
            if path == "/api/events":
                qs = parse_qs(parsed.query)
                try:
                    limit = int(qs.get("limit", ["50"])[0])
                except ValueError:
                    limit = 50
                limit = max(1, min(200, limit))
                return self._json(200, {"events": list_events(limit)})
            if path == "/api/stats":
                return self._json(200, compute_stats())
            if path.startswith("/assets/"):
                return self._file(path[len("/"):])
            return self._json(404, {"error": "not found"})
        except Exception as exc:  # never leak a traceback to the client
            sys.stderr.write(f"GET {path} failed: {exc!r}\n")
            return self._json(500, {"error": "internal error"})

    # ---- POST

    def _read_json(self) -> dict:
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            raise BadRequest("chunked bodies are not supported")
        raw_len = self.headers.get("Content-Length")
        if raw_len is None:
            raise BadRequest("missing Content-Length")
        try:
            length = int(raw_len)
        except ValueError:
            raise BadRequest("invalid Content-Length")
        if length < 0 or length > MAX_BODY:
            raise BadRequest(f"body must be at most {MAX_BODY} bytes")
        if length == 0:
            return {}
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise BadRequest("Content-Type must be application/json")
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise BadRequest("body is not valid JSON")
        if not isinstance(body, dict):
            raise BadRequest("body must be a JSON object")
        return body

    def do_POST(self):
        path = urlparse(self.path).path
        try:
            if path not in ("/api/scan", "/api/route", "/api/events/clear"):
                # body is left unread: close so its bytes cannot be parsed as a next request
                self.close_connection = True
                return self._json(404, {"error": "not found"})
            body = self._read_json()
            if path == "/api/scan":
                return self._json(200, self._handle_scan(body))
            if path == "/api/route":
                return self._json(200, self._handle_route(body))
            if path == "/api/events/clear":
                return self._json(200, {"cleared": clear_events()})
        except BadRequest as exc:
            # an unread or oversized body desyncs keep-alive connections: close after replying
            self.close_connection = True
            return self._json(400, {"error": str(exc)})
        except Exception as exc:
            sys.stderr.write(f"POST {path} failed: {exc!r}\n")
            return self._json(500, {"error": "internal error"})

    def _handle_scan(self, body: dict) -> dict:
        prompt = body.get("prompt")
        if not isinstance(prompt, str):
            raise BadRequest("prompt must be a string")
        try:
            result = engine.scan(prompt)
        except ValueError as exc:
            raise BadRequest(str(exc))
        result["privacy"] = "not stored: /api/scan keeps nothing"
        return result

    def _handle_route(self, body: dict) -> dict:
        prompt = body.get("prompt")
        if not isinstance(prompt, str):
            raise BadRequest("prompt must be a string")
        chain = body.get("chain")
        threshold = body.get("threshold", 0.5)
        apply_reframe = body.get("apply_reframe", True)
        if chain is not None and not isinstance(chain, list):
            raise BadRequest("chain must be a list of 'provider/model' strings")
        try:
            result = router.route(prompt, chain=chain, threshold=threshold,
                                  apply_reframe=apply_reframe)
        except ValueError as exc:
            raise BadRequest(str(exc))
        append_event(result["event"])
        result["privacy"] = "stored: prompt snippet (80 chars), risk score and routing only"
        return result


def main() -> None:
    parser = argparse.ArgumentParser(description="SecondModel MVP server")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    args = parser.parse_args()
    if not (STATIC / "index.html").is_file():
        sys.exit(f"static files missing under {STATIC}")
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True
    print(f"SecondModel listening on http://{args.host}:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping", flush=True)
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
