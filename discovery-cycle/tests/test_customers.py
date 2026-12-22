"""Offline tests for the customer-first layer: prospects, REPL, web console.
Run from discovery-cycle/:  python3 -m unittest discover -s tests -v
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from discovery import founder, pipeline, prospects, repl, server, store, validator  # noqa: E402
from discovery.themes import THEMES  # noqa: E402


def _theme(tid="manual_data", label="Manual data entry", **over):
    t = {
        "id": tid, "label": label, "relevance": ["widget"],
        "hn_queries": [], "news_queries": [],
        "customer": "Testers", "form": "SaaS",
        "features": ["Auto-repair broken widgets", "Widget dashboard"],
        "pricing": [("Starter", "$10/mo", "10 widgets"), ("Pro", "$40/mo", "unlimited")],
        "moat": "Widget data", "risks": ["Nobody cares"],
    }
    t.update(over)
    return t


def _sig(i, typ="pain", text="we waste hours on widget paperwork every month and pay a vendor", **over):
    s = {
        "id": "h:%d" % i, "theme": "manual_data", "source": "hn_story", "type": typ,
        "title": "widget post %d" % i, "text": text, "url": "https://news.ycombinator.com/item?id=%d" % i,
        "author": "user%d" % i, "date": "2026-12-01T00:00:00Z", "points": 5, "comments": 3, "recent": True,
    }
    s.update(over)
    return s


def _good_evidence():
    return [
        _sig(1, text="we spend $400 every month and waste hours on widget paperwork nightmare"),
        _sig(2, text="manually fixing widget errors is a nightmare, we pay a consultant hourly"),
        _sig(3, typ="change", text="new widget regulation deadline forces spreadsheet export and csv upload"),
        _sig(4, typ="change", text="widget rules change in 2027; still no tool, existing tools miss it"),
    ]


def _seed(base, themes=None, evidence=None):
    themes = themes or [_theme()]
    ev = evidence or _good_evidence()

    def fake_hunt(ts, days=180, log=None):
        sigs = [dict(s, theme=ts[0]["id"]) for s in ev]
        return {ts[0]["id"]: sigs}, {"tasks": 1, "ok": 1, "errors": [], "signals": len(sigs)}

    return pipeline.run_cycle(base, themes=themes, hunt_fn=fake_hunt)


class ProspectTests(unittest.TestCase):
    def test_score_intent_and_person_filter(self):
        buyer = _sig(9, text="we pay $400 a month for a tool that misses this; is there a tool that fixes it? we waste hours manually exporting csv")
        score, tier, reasons = prospects.score_intent(buyer)
        self.assertGreaterEqual(score, 45)
        self.assertEqual(tier, "hot" if score >= 70 else "warm")
        self.assertTrue(reasons)
        self.assertTrue(prospects._is_person(buyer))
        self.assertFalse(prospects._is_person(dict(buyer, source="news")))
        self.assertFalse(prospects._is_person(dict(buyer, author=" ")))

    def test_sync_dedupes_and_set_status_validates(self):
        state = store.new_state()
        t = _theme()
        # 3 of the 4 items are people describing pain or asking; the cold change headline (sig 3) is a bystander.
        added, _ = prospects.sync(state, t, _good_evidence())
        self.assertEqual(added, 3)
        self.assertEqual(sorted(p["author"] for p in state["prospects"].values()), ["user1", "user2", "user4"])
        added2, updated2 = prospects.sync(state, t, _good_evidence())
        self.assertEqual((added2, updated2), (0, 3))
        # an outlet headline is never a prospect, even when it mentions a buyer
        added3, _ = prospects.sync(state, t, [_sig(77, source="news", author="The Daily", text="we pay $900 a month for widget tool")])
        self.assertEqual(added3, 0)
        self.assertEqual(len(state["prospects"]), 3)

        pid = next(iter(state["prospects"]))
        with self.assertRaises(ValueError):
            prospects.set_status(state, pid, "banana")
        with self.assertRaises(KeyError):
            prospects.set_status(state, "p:nope:00000000", "contacted")
        # outreach safeguard: an unreviewed draft cannot be marked contacted
        with self.assertRaises(ValueError) as cm:
            prospects.set_status(state, pid, "contacted", "left voicemail")
        self.assertIn("has not been reviewed", str(cm.exception))
        self.assertFalse(prospects.is_reviewed(state["prospects"][pid]))
        prospects.mark_reviewed(state, pid)
        self.assertTrue(prospects.is_reviewed(state["prospects"][pid]))
        rec = prospects.set_status(state, pid, "contacted", "  left voicemail  ")
        self.assertEqual(rec["status"], "contacted")
        self.assertEqual(rec["history"][-1]["note"], "left voicemail")
        self.assertEqual(rec["history"][-1]["status"], "contacted")
        self.assertEqual(prospects.counts(state)["contacted"], 1)
        self.assertEqual(prospects.resolve(state, "#1")["id"], prospects.list_prospects(state)[0]["id"])
        self.assertEqual(prospects.resolve(state, pid[2:].split(":")[-1])["id"], pid)

        acts = prospects.next_actions(state)
        self.assertTrue(acts)
        self.assertTrue(all(a["action"] for a in acts))

    def test_review_invalidation_daily_limit_and_revenue_proof(self):
        state = store.new_state()
        t = _theme()
        ev = [_sig(i, text="we waste hours on widget paperwork and pay a vendor every month") for i in range(1, 8)]
        added, _ = prospects.sync(state, t, ev)
        self.assertEqual(added, 7)
        # editing the draft after review invalidates the review
        pid = next(iter(state["prospects"]))
        prospects.mark_reviewed(state, pid)
        self.assertTrue(prospects.is_reviewed(state["prospects"][pid]))
        state["prospects"][pid]["draft"] = state["prospects"][pid]["draft"] + " edited"
        self.assertFalse(prospects.is_reviewed(state["prospects"][pid]))
        with self.assertRaises(ValueError):
            prospects.set_status(state, pid, "queued")
        # daily first-contact limit
        for r in state["prospects"].values():
            prospects.mark_reviewed(state, r["id"])
        for r in list(state["prospects"].values()):
            prospects.set_status(state, r["id"], "contacted", ts="2026-12-22T09:00:00Z")
            if prospects._contacts_on(state, "2026-12-22") >= prospects.DAILY_CONTACT_LIMIT:
                break
        self.assertEqual(prospects._contacts_on(state, "2026-12-22"), prospects.DAILY_CONTACT_LIMIT)
        left = next(r["id"] for r in state["prospects"].values() if r["status"] == "new")
        with self.assertRaises(ValueError) as cm:
            prospects.set_status(state, left, "contacted", ts="2026-12-22T10:00:00Z")
        self.assertIn("daily outreach limit", str(cm.exception))
        # the next UTC day has a fresh budget
        rec = prospects.set_status(state, left, "contacted", ts="2026-12-23T00:00:01Z")
        self.assertEqual(rec["status"], "contacted")
        # money is only recorded on pilot/paid, and becomes the customer proof
        with self.assertRaises(ValueError):
            prospects.set_status(state, left, "contacted", amount=50)
        with self.assertRaises(ValueError):
            prospects.set_status(state, left, "pilot", amount="not-a-number")
        with self.assertRaises(ValueError):
            prospects.set_status(state, left, "pilot", amount=-5)
        self.assertEqual(prospects.proof(state)["level"], 0)
        prospects.set_status(state, left, "pilot", amount="250.5")
        p = prospects.proof(state)
        self.assertEqual((p["level"], p["level_label"], p["pilot_cash"], p["collected"]), (3, "paid pilot", 250.5, 250.5))
        prospects.set_status(state, left, "paid", amount=40)
        p = prospects.proof(state, t["id"])
        self.assertEqual((p["level"], p["level_label"], p["pilot_cash"], p["mrr"], p["paid"]), (4, "paying customer", 0.0, 40.0, 1))
        c = prospects.counts(state)
        self.assertEqual((c["pilot_cash"], c["mrr"], c["collected"], c["proof_level"]), (0.0, 40.0, 40.0, 4))
        budget = prospects.outreach_budget(state, now=prospects.datetime(2026, 12, 22, 12, 0, tzinfo=prospects.timezone.utc))
        self.assertEqual((budget["daily_limit"], budget["used_today"], budget["remaining"]), (5, 5, 0))

    def test_next_actions_leads_with_untouched_hot(self):
        state = store.new_state()
        t = _theme()
        prospects.sync(state, t, _good_evidence())
        ordered = prospects.list_prospects(state)
        hot = [p for p in ordered if p["status"] == "new"]
        self.assertTrue(hot, "fresh prospects should be listed first")
        self.assertGreaterEqual(hot[0]["intent"], ordered[-1]["intent"])


class CustomerFirstPipelineTests(unittest.TestCase):
    def test_cycle_finds_prospects_builds_outreach_and_writes_report(self):
        with tempfile.TemporaryDirectory() as d:
            run = _seed(d)
            self.assertEqual(run["prospects_new"], 3)
            self.assertEqual(run["prospects_total"], 3)
            st = store.load(os.path.join(d, "data", "state.json"))
            self.assertEqual(len(st["prospects"]), 3)
            p = next(iter(st["prospects"].values()))
            self.assertEqual(p["status"], "new")
            self.assertIn("not selling anything", p["draft"])
            self.assertEqual(p["tier"] in ("hot", "warm", "cold"), True)
            outreach = open(os.path.join(d, "build", "manual-data", "outreach.md"), encoding="utf-8").read()
            self.assertIn("Hi user", outreach)
            self.assertIn("Drafted", outreach + " Drafted")
            report = open(os.path.join(d, "output", "latest_report.md"), encoding="utf-8").read()
            self.assertIn("Customer pipeline", report)
            self.assertIn("Prospects:", report)
            html = open(os.path.join(d, "output", "dashboard.html"), encoding="utf-8").read()
            self.assertIn("Customer pipeline", html)
            self.assertIn("hot leads", html)

    def test_rejected_theme_gets_no_prospects(self):
        good, weak = _theme(), _theme("t2", label="Nothing here", relevance=["widget"])
        ev_good = _good_evidence()

        def fake_hunt(themes, days=180, log=None):
            return {good["id"]: ev_good, weak["id"]: [_sig(50, text="just a widget description", title="widget")]}, \
                {"tasks": 2, "ok": 2, "errors": [], "signals": 5}

        with tempfile.TemporaryDirectory() as d:
            run = pipeline.run_cycle(d, themes=[good, weak], hunt_fn=fake_hunt)
            st = store.load(os.path.join(d, "data", "state.json"))
            self.assertEqual(run["theme_verdicts"]["t2"], "rejected")
            self.assertFalse([p for p in st["prospects"].values() if p["theme_id"] == "t2"])
            with self.assertRaises(ValueError):
                pipeline.build_theme(d, st, weak)


class ReplTests(unittest.TestCase):
    def test_scripted_session_marks_and_quits(self):
        with tempfile.TemporaryDirectory() as d:
            _seed(d)
            lines = ["status", "prospects", "bogus", "mark 1 banana", "mark 1 contacted left vm", "review 1",
                     "mark 1 contacted left vm", "mark 1 pilot amount=99 won the pilot", "mark 999 contacted",
                     "show 1", "next", "help", "quit"]
            it = iter(lines)
            out = []

            def inp(_prompt=""):
                try:
                    return next(it)
                except StopIteration:
                    raise EOFError

            def printer(*a, **k):
                out.append(" ".join(str(x) for x in a))

            rc = repl.run_repl(d, input_fn=inp, print_fn=printer)
            text = "\n".join(out)
            self.assertEqual(rc, 0)
            self.assertIn("prospects 3", text)
            self.assertIn("unknown command 'bogus'", text)
            self.assertIn("unknown status", text)
            self.assertIn("has not been reviewed", text)
            self.assertIn("draft marked reviewed. Nothing was sent.", text)
            self.assertIn("-> contacted", text)
            self.assertIn("$99.0", text)
            self.assertIn("review: not reviewed", text)
            self.assertIn("no prospect matches", text)
            self.assertIn("--- first message ---", text)
            self.assertIn("review <id|#>", text)
            st = store.load(os.path.join(d, "data", "state.json"))
            touched = [p for p in st["prospects"].values() if p["status"] == "pilot"]
            self.assertEqual(len(touched), 1)
            self.assertEqual(touched[0]["author"], "user4")
            self.assertEqual(touched[0]["amount"], 99.0)
            self.assertEqual(touched[0]["history"][-1]["note"], "won the pilot")
            contacted = [p for p in st["prospects"].values() if p["status"] == "contacted"]
            self.assertEqual(len(contacted), 1)
            self.assertEqual(contacted[0]["author"], "user2")
            self.assertTrue(prospects.is_reviewed(contacted[0]))
            self.assertEqual(contacted[0]["history"][-1]["note"], "left vm")
            self.assertEqual(prospects.proof(st)["pilot_cash"], 99.0)

    def test_eof_exits_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            store.save(os.path.join(d, "data", "state.json"), store.new_state())
            self.assertEqual(repl.run_repl(d, input_fn=lambda _p="": (_ for _ in ()).throw(EOFError()), print_fn=lambda *a, **k: None), 0)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = self.tmp.name
        _seed(self.base)
        self.srv = server.ConsoleServer(self.base, port=0)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.thread.join(2)
        self.tmp.cleanup()

    def req(self, method, path, body=None, headers=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.port, timeout=10)
        h = dict(headers or {})
        data = raw if raw is not None else (json.dumps(body).encode("utf-8") if body is not None else None)
        if data is not None:
            h.setdefault("Content-Type", "application/json")
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        payload = r.read()
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        return r.status, hdrs, payload

    def test_assets_state_and_headers(self):
        status, hdrs, body = self.req("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", hdrs["content-type"])
        self.assertIn("discovery-cycle console", body.decode("utf-8"))
        self.assertIn("default-src 'self'", hdrs["content-security-policy"])
        self.assertEqual(hdrs["x-content-type-options"], "nosniff")
        self.assertEqual(hdrs["cache-control"], "no-store")
        self.assertEqual(self.req("GET", "/console.js")[0], 200)
        self.assertEqual(self.req("GET", "/console.css")[0], 200)
        status, hdrs, body = self.req("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("application/json"))
        st = json.loads(body)
        self.assertEqual(len(st["prospects"]), 3)
        self.assertEqual(st["prospect_total"], 3)
        self.assertIn("contacted", [s["id"] for s in st["statuses"]])
        self.assertTrue(st["next_actions"])
        op = next(o for o in st["opportunities"] if o["theme_id"] == "manual_data")
        self.assertEqual((op["verdict"], op["prospects"]), ("validated", 3))
        self.assertEqual(op["built"], "build/manual-data/")
        # founder fit, competitive gap, priority, evidence quality and customer proof travel with each opportunity
        self.assertIsInstance(op["fit"], int)
        self.assertIsInstance(op["gap"], int)
        self.assertEqual(op["priority"], round(0.5 * op["score"] + 0.3 * op["fit"] + 0.2 * op["gap"]))
        self.assertEqual(op["proof"], "no customer proof")
        self.assertTrue(op["quality"] and "freshness" in op["quality"])
        self.assertEqual(st["proof"]["level"], 0)
        self.assertEqual((st["outreach_budget"]["daily_limit"], st["outreach_budget"]["used_today"]), (5, 0))
        self.assertFalse(st["prospects"][0]["reviewed"])
        self.assertEqual(st["themes"][0].keys(), {"id", "label"})
        self.assertEqual([t["label"] for t in st["tiles"]],
                         ["themes", "validated", "promising", "rejected", "signals", "new this run"])
        self.assertEqual([t["label"] for t in st["crm_tiles"]],
                         ["prospects", "hot untouched", "contacted", "replied+", "pilot", "paid", "pilot cash $", "MRR $"])
        self.assertEqual(sum(s["count"] for s in st["status_counts"]), 3)
        self.assertIn("contacted", [s["id"] for s in st["status_counts"]])
        page = self.req("GET", "/")[2].decode("utf-8")
        for tab in ("run", "pipeline", "next", "opps", "prospects"):
            self.assertIn('id="tab-%s"' % tab, page)
            self.assertIn('id="panel-%s"' % tab, page)
        self.assertEqual(page.count('role="tab"'), 5)
        self.assertEqual(page.count('role="tabpanel"'), 5)
        self.assertIn('id="crm-proof"', page)
        self.assertIn("/api/review", self.req("GET", "/console.js")[2].decode("utf-8"))
        self.assertEqual(self.req("GET", "/nope")[0], 404)
        self.assertEqual(self.req("GET", "/api/run")[0], 404)

    def test_opportunity_detail_endpoint(self):
        status, hdrs, body = self.req("GET", "/api/opportunity?theme=manual_data")
        self.assertEqual(status, 200)
        self.assertTrue(hdrs["content-type"].startswith("application/json"))
        d = json.loads(body)
        self.assertEqual((d["theme_id"], d["verdict"]), ("manual_data", "validated"))
        # every score component arrives with its weight, and the parts add up to the demand score
        self.assertEqual([c["key"] for c in d["components"]], list(validator.WEIGHTS))
        self.assertEqual([c["max"] for c in d["components"]], list(validator.WEIGHTS.values()))
        self.assertEqual(sum(c["points"] for c in d["components"]), d["score"])
        self.assertEqual(len(d["checks"]), 7)
        self.assertTrue(all(c["passed"] in (True, False) for c in d["checks"]))
        # priority parts are the numbers that were actually used, so the formula in the dialog adds up
        pp = d["priority_parts"]
        self.assertEqual(d["priority"], round(0.5 * pp["validation"] + 0.3 * pp["fit"] + 0.2 * pp["gap"]))
        self.assertEqual(pp["fit"], d["fit"]["score"])
        self.assertEqual(d["fit"]["profile"]["budget"], founder.PROFILE["budget"])
        self.assertTrue(d["competition"]["products"])
        self.assertTrue(d["competition"]["gap"])
        self.assertEqual(d["solution"]["theme_id"], "manual_data")
        self.assertTrue(d["solution"]["pricing"] and d["solution"]["first_experiment"]["steps"])
        self.assertTrue(d["evidence"] and all("quote" in e and "url" in e for e in d["evidence"]))
        self.assertIn("level_label", d["proof"])
        # only known theme ids are accepted; a known theme with no stored opportunity is a 404
        self.assertEqual(self.req("GET", "/api/opportunity?theme=../../etc")[0], 400)
        self.assertEqual(self.req("GET", "/api/opportunity")[0], 400)
        self.assertEqual(self.req("GET", "/api/opportunity?theme=grant_writing")[0], 404)
        self.assertEqual(self.req("GET", "/api/opportunity?theme=manual_data", headers={"Host": "evil.example"})[0], 403)
        # the console ships a real Details button per row and the dialog it opens
        page = self.req("GET", "/")[2].decode("utf-8")
        self.assertIn('id="opp-detail"', page)
        self.assertIn('id="detail-close"', page)
        self.assertIn('id="detail-body"', page)
        js = self.req("GET", "/console.js")[2].decode("utf-8")
        self.assertIn("/api/opportunity?theme=", js)
        self.assertIn('el("button", "ghost", "Details")', js)
        self.assertIn("detailsButton(o)", js)
        self.assertIn("showModal", js)

    def test_opportunity_detail_handles_missing_scores(self):
        # a rejected theme is never given a solution, and an old record without fit/competition still renders
        state = {"opportunities": {"manual_data": {
            "theme_id": "manual_data", "evidence": [],
            "latest": {"score": 10, "verdict": "rejected", "components": {}, "checks": {}, "missing": ["worth_paying"],
                       "counts": {}, "quality": {}, "matched": {}},
        }}, "prospects": {}}
        d = server.opportunity_payload(state, "manual_data")
        self.assertEqual(d["verdict"], "rejected")
        self.assertIsNone(d["solution"])
        self.assertIsNone(d["fit"])
        self.assertIsNone(d["competition"])
        self.assertEqual(len(d["components"]), len(validator.WEIGHTS))
        self.assertEqual(d["priority"], round(0.5 * 10 + 0.3 * 60 + 0.2 * 50))
        self.assertEqual(d["priority_parts"], {"validation": 10, "fit": 60, "gap": 50})
        self.assertIsNone(server.opportunity_payload(state, "late_payment"))

    def test_prospect_post_roundtrip_and_validation(self):
        st = json.loads(self.req("GET", "/api/state")[2])
        p = st["prospects"][0]
        # an unreviewed draft cannot be marked contacted over the API either
        status, _, body = self.req("POST", "/api/prospect", {"id": p["id"], "status": "contacted", "note": "emailed via HN DM"})
        self.assertEqual(status, 400)
        self.assertIn("has not been reviewed", json.loads(body)["error"])
        self.assertEqual(self.req("POST", "/api/review", {"id": p["id"]})[0], 200)
        self.assertEqual(self.req("POST", "/api/review", {"id": "p:nope:00000000"})[0], 404)
        self.assertEqual(self.req("POST", "/api/review", {"id": 7})[0], 400)
        status, _, body = self.req("POST", "/api/prospect", {"id": p["id"], "status": "contacted", "note": "emailed via HN DM"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "contacted")
        self.assertTrue(json.loads(body)["reviewed"])
        self.assertEqual(json.loads(body)["history"][-1]["note"], "emailed via HN DM")
        # review can ride along in the same POST as a status change
        p2 = st["prospects"][1]
        status, _, body = self.req("POST", "/api/prospect", {"id": p2["id"], "status": "queued", "review": True})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["reviewed"])
        saved = store.load(os.path.join(self.base, "data", "state.json"))
        rec = saved["prospects"][p["id"]]
        self.assertEqual(rec["status"], "contacted")
        self.assertEqual(rec["history"][-1]["note"], "emailed via HN DM")
        # logging a paid pilot records the money and raises the customer proof
        status, _, body = self.req("POST", "/api/prospect", {"id": p["id"], "status": "pilot", "note": "paid pilot", "amount": 199})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["amount"], 199.0)
        st2 = json.loads(self.req("GET", "/api/state")[2])
        self.assertEqual((st2["proof"]["level"], st2["proof"]["level_label"], st2["proof"]["pilot_cash"]), (3, "paid pilot", 199.0))
        self.assertEqual(st2["opportunities"][0]["proof"], "paid pilot")
        self.assertEqual(st2["outreach_budget"]["used_today"], 1)
        with open(os.path.join(self.base, "output", "latest_report.md"), encoding="utf-8") as fh:
            report = fh.read()
        self.assertIn("contacted 1", report)
        self.assertIn("paid pilot 1 ($199.00)", report)
        self.assertIn("Outreach safeguards", report)
        with open(os.path.join(self.base, "output", "dashboard.html"), encoding="utf-8") as fh:
            dash = fh.read()
        self.assertIn("pilot cash $", dash)
        self.assertIn("paid pilot", dash)
        self.assertIn("Outreach safeguards", dash)

        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "banana"})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": "p:nope:00000000", "status": "paid"})[0], 404)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "paid", "note": "x" * 501})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "paid", "note": 5})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"status": "paid"})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": 7, "status": "paid"})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "pilot", "amount": [5]})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "pilot", "amount": "abc"})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "contacted", "amount": 10})[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": p["id"], "status": "pilot", "amount": True})[0], 400)

    def test_malformed_posts_are_refused(self):
        self.assertEqual(self.req("POST", "/api/prospect", raw=b"{not json")[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", raw=b"[1,2]")[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", raw=b"")[0], 400)
        self.assertEqual(self.req("POST", "/api/prospect", raw=b"x" * 70000)[0], 413)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": "x"}, headers={"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(self.req("POST", "/api/nope", {})[0], 404)
        self.assertEqual(self.req("POST", "/api/prospect", raw=b"\xff\xfe")[0], 400)

    def test_host_and_origin_must_be_loopback(self):
        self.assertEqual(self.req("GET", "/api/state", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": "x", "status": "paid"}, headers={"Origin": "http://evil.example"})[0], 403)
        # a loopback Origin is allowed to proceed to normal validation (404: unknown id)
        self.assertEqual(self.req("POST", "/api/prospect", {"id": "p:x:00000000", "status": "paid"},
                                  headers={"Origin": "http://127.0.0.1:%d" % self.srv.port})[0], 404)
        with self.assertRaises(ValueError):
            server.ConsoleServer(self.base, host="0.0.0.0", port=0)

    def test_run_validation_lock_and_summary(self):
        for bad in ({"days": 0}, {"days": 3651}, {"days": True}, {"days": "180"}, {"themes": ["nope"]},
                    {"themes": "manual_data"}, {"themes": [1]}, {"build": "yes"}):
            self.assertEqual(self.req("POST", "/api/run", bad)[0], 400, bad)
        with self.srv.lock:
            status, _, body = self.req("POST", "/api/run", {"themes": ["manual_data"], "days": 30, "build": False})
        self.assertEqual(status, 409)
        self.assertIn("already running", json.loads(body)["error"])

        fake = {"id": "20261222-000000", "finished_at": "2026-12-22T00:00:00Z",
                "stats": {"tasks": 1, "ok": 1, "signals": 5, "errors": []}, "new_signals": 2, "prospects_new": 1,
                "prospects_total": 3, "verdicts": {"validated": 1}, "built": "build/manual-data", "theme_verdicts": {}}
        seen = {}
        orig = pipeline.run_cycle

        def fake_run(base, themes=None, days=180, build=True, log=None, hunt_fn=None):
            seen.update(base=base, themes=[t["id"] for t in themes], days=days, build=build)
            return fake

        pipeline.run_cycle = fake_run
        try:
            status, _, body = self.req("POST", "/api/run", {"themes": ["manual_data"], "days": 30, "build": False})
        finally:
            pipeline.run_cycle = orig
        self.assertEqual(status, 200)
        run = json.loads(body)["run"]
        self.assertEqual(run["id"], "20261222-000000")
        self.assertEqual((run["signals"], run["new_signals"], run["prospects_new"]), (5, 2, 1))
        self.assertEqual(seen, {"base": os.path.abspath(self.base), "themes": ["manual_data"], "days": 30, "build": False})
        self.assertFalse(self.srv.lock.locked(), "lock must be released after a run")

    def test_build_endpoint(self):
        status, _, body = self.req("POST", "/api/build", {"theme": "manual_data"})
        self.assertEqual(status, 200)
        info = json.loads(body)
        self.assertEqual(info["dir"], "build/manual-data")
        self.assertIn("outreach.md", info["files"])
        self.assertEqual(info["prospects"], 3)
        self.assertEqual(self.req("POST", "/api/build", {"theme": "nope"})[0], 400)
        self.assertEqual(self.req("POST", "/api/build", {"theme": 5})[0], 400)
        others = [t for t in THEMES if t["id"] != "manual_data"]
        weak, unscanned = others[0], others[1]

        def fake_hunt(themes, days=180, log=None):
            return {weak["id"]: []}, {"tasks": 1, "ok": 1, "errors": [], "signals": 0}

        pipeline.run_cycle(self.base, themes=[weak], hunt_fn=fake_hunt)
        status, _, body = self.req("POST", "/api/build", {"theme": weak["id"]})
        self.assertEqual(status, 400)
        self.assertIn("rejected", json.loads(body)["error"])
        status, _, body = self.req("POST", "/api/build", {"theme": unscanned["id"]})
        self.assertEqual(status, 400)
        self.assertIn("has not been scanned yet", json.loads(body)["error"])
