"""Offline tests for the discovery cycle. Run from discovery-cycle/:
    python3 -m unittest discover -s tests -v
No network: every fetcher is exercised against canned payloads.
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from discovery import builder, dashboard, hunter, inventor, pipeline, store, validator  # noqa: E402


def _theme(**over):
    t = {
        "id": "t1", "label": "Test problem", "relevance": ["widget"],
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
        "id": "h:%d" % i, "theme": "t1", "source": "hn_story", "type": typ,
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


class HunterTests(unittest.TestCase):
    def test_classify_pain_and_change(self):
        self.assertEqual(hunter.classify("hn_story", "Ask HN: widget", "we waste hours manually doing this"), "pain")
        self.assertEqual(hunter.classify("hn_story", "Widget rule change", "new regulation forces csv export"), "change")
        self.assertIsNone(hunter.classify("hn_story", "Show HN: my widget", "launching today, excited"))

    def test_relevance_filters_theme_mismatch(self):
        self.assertTrue(hunter._relevant(_theme(), "A WIDGET broke"))
        self.assertFalse(hunter._relevant(_theme(), "unrelated tax question"))

    def test_fetch_hn_parses_filters_and_is_stable(self):
        payload = {"hits": [
            {"objectID": 1, "title": "Ask HN: widget pain", "author": "a", "points": 10, "num_comments": 4,
             "created_at": "2026-12-01T00:00:00Z", "story_text": "wasting hours on widget paperwork", "url": None},
            {"objectID": 2, "title": "Totally unrelated", "author": "b", "points": 1, "num_comments": 0,
             "created_at": "2026-12-01T00:00:00Z", "story_text": "nothing to do with it"},
            {"objectID": 3, "title": "A widget story", "author": "c", "points": 2, "num_comments": 0,
             "created_at": "2026-12-01T00:00:00Z", "story_text": "just a description"},
        ]}
        orig = hunter._get
        hunter._get = lambda url, timeout=20: json.dumps(payload).encode("utf-8")
        try:
            out = hunter.fetch_hn("widget", _theme(), 180)
        finally:
            hunter._get = orig
        self.assertEqual([s["id"] for s in out], ["hn:1"])
        self.assertEqual(out[0]["type"], "pain")
        self.assertEqual(out[0]["url"], "https://news.ycombinator.com/item?id=1")
        self.assertIn("wasting hours", out[0]["text"])

    def test_fetch_google_news_parses_rss(self):
        rss = b"""<rss><channel><item>
          <title>Widget rule change hits small firms - The Daily</title>
          <link>https://example.com/a</link><pubDate>Mon, 01 Dec 2026 10:00:00 GMT</pubDate>
          <source url="https://daily.example">The Daily</source>
          <description>&lt;p&gt;New widget regulation deadline for 2027.&lt;/p&gt;</description>
        </item><item>
          <title>Sports result - The Daily</title><link>https://example.com/b</link>
          <pubDate>Mon, 01 Dec 2026 10:00:00 GMT</pubDate><source>The Daily</source>
          <description>Goals.</description>
        </item></channel></rss>"""
        orig = hunter._get
        hunter._get = lambda url, timeout=20: rss
        try:
            out = hunter.fetch_google_news("widget", _theme())
        finally:
            hunter._get = orig
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["title"], "Widget rule change hits small firms")
        self.assertEqual(out[0]["type"], "change")
        self.assertTrue(out[0]["id"].startswith("gn:"))

    def test_hunt_records_errors_without_crashing(self):
        def boom(query, theme, days, **kw):
            raise RuntimeError("network down")
        orig_hn, orig_comments = hunter.fetch_hn, hunter.fetch_hn_comments
        hunter.fetch_hn = boom
        hunter.fetch_hn_comments = boom
        try:
            by_theme, stats = hunter.hunt([_theme(hn_queries=["a"])], max_workers=2)
        finally:
            hunter.fetch_hn, hunter.fetch_hn_comments = orig_hn, orig_comments
        self.assertEqual(stats["ok"], 0)
        self.assertEqual(len(stats["errors"]), 3)
        self.assertEqual(by_theme["t1"], [])


class ValidatorTests(unittest.TestCase):
    def test_empty_evidence_is_rejected(self):
        v = validator.evaluate([], _theme())
        self.assertEqual(v["score"], 0)
        self.assertEqual(v["verdict"], "rejected")
        self.assertFalse(v["checks"]["real"])
        self.assertTrue(v["missing"])

    def test_good_evidence_validates_with_capped_components(self):
        v = validator.evaluate(_good_evidence(), _theme())
        self.assertEqual(v["verdict"], "validated", v["missing"])
        self.assertTrue(all(v["checks"].values()))
        for k, mx in validator.WEIGHTS.items():
            self.assertLessEqual(v["components"][k], mx)
            self.assertGreaterEqual(v["components"][k], 0)
        self.assertEqual(v["score"], sum(v["components"].values()))

    def test_matched_phrases_come_from_evidence(self):
        v = validator.evaluate(_good_evidence(), _theme())
        self.assertIn("consultant", v["matched"]["wtp"])
        self.assertTrue(v["matched"]["cost_groups"])
        blob = " ".join(e["text"].lower() for e in _good_evidence())
        for terms in v["matched"].values():
            flat = terms.values() if isinstance(terms, dict) else [terms]
            for group in flat:
                for term in group:
                    self.assertIn(term, blob)

    def test_single_post_is_not_validated(self):
        v = validator.evaluate([_sig(1)], _theme())
        self.assertNotEqual(v["verdict"], "validated")
        self.assertFalse(v["checks"]["real"])


class StoreTests(unittest.TestCase):
    def test_merged_evidence_dedupes_orders_and_counts(self):
        old = [_sig(1, date="2026-01-01T00:00:00Z"), _sig(5, typ="change", date="2026-11-01T00:00:00Z")]
        new = [_sig(1), _sig(2, date="2026-12-15T00:00:00Z")]
        ev, added = store.merged_evidence(old, new)
        self.assertEqual(added, 1)
        self.assertEqual(len(ev), 3)
        self.assertEqual(ev[0]["type"], "pain")  # pain before change
        self.assertEqual(ev[0]["id"], "h:2")     # newest pain first

    def test_merged_evidence_caps(self):
        new = [_sig(i) for i in range(store.MAX_EVIDENCE_PER_THEME + 30)]
        ev, added = store.merged_evidence([], new)
        self.assertEqual(added, len(new))
        self.assertEqual(len(ev), store.MAX_EVIDENCE_PER_THEME)

    def test_save_load_and_corrupt_state(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "s.json")
            st = store.new_state()
            store.merge_theme(st, _theme(), _good_evidence(), validator.evaluate(_good_evidence(), _theme()), "r1", store.now_iso())
            store.record_run(st, {"id": "r1"})
            store.save(p, st)
            self.assertEqual(store.load(p)["opportunities"]["t1"]["history"][0]["run"], "r1")
            self.assertEqual(store.load(os.path.join(d, "missing.json"))["runs"], [])
            with open(p, "w") as f:
                f.write("{not json")
            with self.assertRaises(RuntimeError):
                store.load(p)
            with open(p, "w") as f:
                json.dump({"version": 999}, f)
            with self.assertRaises(RuntimeError):
                store.load(p)


class InventorAndBuilderTests(unittest.TestCase):
    def setUp(self):
        self.theme = _theme(id="manual_data")  # inventor has a name seed for this id
        self.ev = _good_evidence()
        self.val = validator.evaluate(self.ev, self.theme)
        self.sol = inventor.invent(self.theme, self.val)

    def test_invent_shape(self):
        self.assertEqual(self.sol["name"], "RowHand")
        self.assertEqual(self.sol["theme_id"], "manual_data")
        self.assertEqual([t["price"] for t in self.sol["pricing"]], ["$10/mo", "$40/mo"])
        self.assertEqual(self.sol["first_experiment"]["name"], "Witness outreach + concierge")

    def test_build_package_writes_all_files_and_escapes(self):
        st = store.new_state()
        theme = _theme(id="manual_data", label="Widget <script>alert(1)</script> pain")
        store.merge_theme(st, theme, self.ev, self.val, "r1", store.now_iso())
        with tempfile.TemporaryDirectory() as d:
            out, files = builder.build_package(theme, st["opportunities"]["manual_data"], self.sol, d)
            self.assertEqual(os.path.relpath(out, d), "manual-data")
            self.assertEqual(len(files), 6)
            for name in files:
                self.assertTrue(os.path.getsize(os.path.join(out, name)) > 0)
            with open(os.path.join(out, "landing.html"), encoding="utf-8") as f:
                landing = f.read()
            self.assertNotIn("<script>alert(1)</script>", landing)
            self.assertIn("&lt;script&gt;", landing)
            with open(os.path.join(out, "outreach.md"), encoding="utf-8") as f:
                outreach = f.read()
            self.assertIn("https://news.ycombinator.com/item?id=1", outreach)
            with open(os.path.join(out, "solution.json"), encoding="utf-8") as f:
                json.load(f)


class DashboardTests(unittest.TestCase):
    def test_dashboard_and_report_render_and_escape(self):
        st = store.new_state()
        ev = _good_evidence() + [_sig(9, title='<img src=x onerror=alert(1)> widget')]
        val = validator.evaluate(ev, _theme())
        store.merge_theme(st, _theme(id="manual_data", label="Widget <b>pain</b>"), ev, val, "r1", store.now_iso())
        store.record_run(st, {"id": "r1", "finished_at": store.now_iso(), "stats": {"tasks": 1, "ok": 1, "signals": 5, "errors": []},
                              "verdicts": {val["verdict"]: 1}, "new_signals": 5, "built": None})
        html = dashboard.render_dashboard(st)
        self.assertIn("discovery-cycle", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;img src=x", html)
        md = dashboard.render_report_md(st)
        self.assertIn("## Ranking", md)
        self.assertIn("RowHand", md)
        for label in ('<span>themes</span>', '<span>validated</span>', '<span>promising</span>',
                      '<span>rejected</span>', '<span>signals</span>', '<span>new this run</span>'):
            self.assertIn(label, html)
        for tab in ("Top candidate", "Customer pipeline", "Ranking", "Detail", "Runs"):
            self.assertIn('<label for="tab-', html)
            self.assertIn(">%s</label>" % tab, html)
        self.assertIn('role="tablist"', html)
        self.assertIn('id="tab-top" checked', html)

    def test_empty_state_dashboard_still_renders(self):
        html = dashboard.render_dashboard(store.new_state())
        self.assertIn("No validated or promising opportunity yet", html)


class PipelineTests(unittest.TestCase):
    def test_two_runs_accumulate_state_build_once_and_dedupe(self):
        theme = _theme(id="manual_data", hn_queries=["widget"], news_queries=["widget"])
        sigs = _good_evidence()
        calls = {"n": 0}

        def fake_hunt(themes, days=180, log=None):
            calls["n"] += 1
            stats = {"tasks": 1, "ok": 1, "errors": [], "signals": len(sigs)}
            return {theme["id"]: sigs if calls["n"] == 1 else sigs[:2]}, stats

        with tempfile.TemporaryDirectory() as d:
            r1 = pipeline.run_cycle(d, themes=[theme], hunt_fn=fake_hunt)
            r2 = pipeline.run_cycle(d, themes=[theme], hunt_fn=fake_hunt)
            self.assertEqual(r1["new_signals"], 4)
            self.assertEqual(r2["new_signals"], 0)
            self.assertEqual(r1["theme_verdicts"]["manual_data"], "validated")
            self.assertTrue(os.path.isdir(os.path.join(d, "build", "manual-data")))
            for rel in ("data/state.json", "output/dashboard.html", "output/latest_report.md",
                        "build/manual-data/one_pager.md", "build/manual-data/landing.html",
                        "build/manual-data/outreach.md", "build/manual-data/experiments.md",
                        "build/manual-data/mvp_backlog.md", "build/manual-data/solution.json"):
                self.assertTrue(os.path.exists(os.path.join(d, rel)), rel)
            st = store.load(os.path.join(d, "data", "state.json"))
            self.assertEqual(len(st["runs"]), 2)
            self.assertEqual(len(st["opportunities"]["manual_data"]["history"]), 2)
            self.assertEqual(len(st["opportunities"]["manual_data"]["evidence"]), 4)

    def test_no_pick_writes_outputs_and_skips_build(self):
        theme = _theme(id="manual_data")

        def fake_hunt(themes, days=180, log=None):
            return {theme["id"]: []}, {"tasks": 0, "ok": 0, "errors": [], "signals": 0}

        with tempfile.TemporaryDirectory() as d:
            run = pipeline.run_cycle(d, themes=[theme], hunt_fn=fake_hunt)
            self.assertIsNone(run["built"])
            self.assertFalse(os.path.exists(os.path.join(d, "build")))
            self.assertTrue(os.path.exists(os.path.join(d, "output", "dashboard.html")))


if __name__ == "__main__":
    unittest.main()
