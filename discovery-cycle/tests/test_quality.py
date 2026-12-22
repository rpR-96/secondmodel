"""Offline tests for evidence quality, founder fit, competitor check and proof-first ranking.

Run from discovery-cycle/:  python3 -m unittest discover -s tests -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from discovery import competitors, dashboard, founder, prospects, store, validator  # noqa: E402


def _ev(i, text, date="2026-12-01T00:00:00Z", author=None, typ="pain"):
    return {
        "id": "h:%d" % i, "theme": "manual_data", "source": "hn_story", "type": typ,
        "title": "widget post %d" % i, "text": text, "url": "https://news.ycombinator.com/item?id=%d" % i,
        "author": author if author is not None else "user%d" % i, "date": date,
        "points": 5, "comments": 3, "recent": True,
    }


class EvidenceQualityTests(unittest.TestCase):
    def test_buying_intent_is_separated_from_general_discussion(self):
        buyer = [_ev(1, "we pay a consultant $400 every month to fix widget paperwork"),
                 _ev(2, "I would pay for a tool that handles widget forms; we hate doing it manually")]
        talker = [_ev(3, "is there a good tool for widget paperwork? the software pricing is unclear"),
                   _ev(4, "any service for widget forms? still manual and painful")]
        a, b = validator.evaluate(buyer), validator.evaluate(talker)
        self.assertTrue(a["matched"]["strong_wtp"])
        self.assertFalse(b["matched"]["strong_wtp"])
        self.assertTrue(b["matched"]["weak_wtp"])
        self.assertIn("buying intent", a["quality"]["buying"])
        self.assertIn("general discussion only", b["quality"]["buying"])
        self.assertGreater(a["components"]["willingness_to_pay"], b["components"]["willingness_to_pay"])
        self.assertGreaterEqual(a["score"], 45)
        self.assertIn(a["verdict"], ("validated", "promising"))
        self.assertGreater(a["score"], b["score"])

    def test_old_posts_and_one_person_repeating_are_flagged(self):
        old = [_ev(1, "we pay $400 every month for widget paperwork; it is a nightmare", date="2023-01-01T00:00:00Z"),
               _ev(2, "widget paperwork is a nightmare; we waste hours and pay a vendor", date="2023-02-01T00:00:00Z")]
        q = validator.evaluate(old)["quality"]
        self.assertEqual(q["freshness"], "mostly old")
        self.assertEqual(q["fresh"], 0)

        same = [_ev(1, "we waste hours on widget paperwork, nightmare; we pay $400", author="Alice"),
                _ev(2, "widget paperwork is still manual; we pay a consultant", author="alice")]
        q2 = validator.evaluate(same)["quality"]
        self.assertEqual(q2["repetition"], "one person complaining 2 times")
        self.assertNotIn("repeated", [k for k, ok in validator.evaluate(same)["checks"].items() if ok] or [])

    def test_distinct_voices_count_as_repeated(self):
        two = [_ev(1, "we waste hours on widget paperwork, nightmare; we pay $400"),
               _ev(2, "widget paperwork is still manual; we pay a consultant every month")]
        r = validator.evaluate(two)
        self.assertEqual(r["quality"]["repetition"], "repeated complaint (2 voices)")
        self.assertTrue(r["checks"]["repeated"])


class FounderFitTests(unittest.TestCase):
    def test_fit_is_transparent_and_bounded(self):
        for tid in ("manual_data", "processor_closures", "smb_phone", "no_such_theme"):
            f = founder.score(tid)
            self.assertEqual(f["max"], 100)
            self.assertTrue(0 <= f["score"] <= 100)
            self.assertEqual(set(f["parts"]), {"skills", "budget", "time", "reach", "path"})
            self.assertEqual(sum(p["max"] for p in f["parts"].values()), 100)
            self.assertEqual(f["profile"], founder.PROFILE)
        # a theme that needs telephony and carrier deals fits a solo part-time builder worse than manual data work
        self.assertGreater(founder.score("manual_data")["score"], founder.score("smb_phone")["score"])
        self.assertTrue(founder.score("manual_data")["notes"])
        self.assertEqual(founder.fit_for("no_such_theme")["skills"], founder.DEFAULT["skills"])

    def test_priority_weighting(self):
        self.assertEqual(founder.priority(80, 60, 50), round(0.5 * 80 + 0.3 * 60 + 0.2 * 50))
        self.assertEqual(founder.priority(None, 60, 50), founder.priority(0, 60, 50))


class CompetitorTests(unittest.TestCase):
    def test_check_reports_products_pricing_gap_and_saturation(self):
        ev = [_ev(1, "CodeRabbit is too noisy, is there an alternative to CodeRabbit that triages comments?"),
              _ev(2, "existing tools miss it; still no tool for triage, the pricing is overkill")]
        c = competitors.check({"id": "ai_code_review"}, ev, reviews=[])
        self.assertEqual(c["checked_on"], competitors.CHECKED_ON)
        self.assertEqual(c["theme_id"], "ai_code_review")
        self.assertEqual(c["product_count"], len(competitors.KB["ai_code_review"]["products"]))
        self.assertTrue(all(p["name"] and p["pricing"] and p["complaint"] for p in c["products"]))
        self.assertTrue(any(p["mentions"] > 0 for p in c["products"]))
        self.assertEqual(c["saturation"], "crowded")
        self.assertEqual(c["gap_score"], competitors.SATURATION_BASE["crowded"] + 5 * min(len(c["gap_evidence"]), 6))
        self.assertLessEqual(c["gap_score"], 95)
        gap_phrases = " ".join(g["phrase"] for g in c["gap_evidence"])
        self.assertIn("alternative to", gap_phrases)
        self.assertIn("still no", gap_phrases)
        self.assertIn("verify", c["note"])
        self.assertTrue(c["reviews"], "evidence mentioning a known product becomes a review")
        self.assertEqual(c["reviews"][0]["product"], "CodeRabbit")

    def test_thin_space_scores_higher_than_crowded_and_unknown_theme_is_neutral(self):
        self.assertGreater(competitors.SATURATION_BASE["thin"], competitors.SATURATION_BASE["crowded"])
        self.assertEqual(competitors.saturation_of(0), "empty")
        self.assertEqual(competitors.saturation_of(1), "thin")
        self.assertEqual(competitors.saturation_of(3), "competitive")
        self.assertEqual(competitors.saturation_of(9), "crowded")
        unk = competitors.check({"id": "no_such_theme"}, [])
        self.assertEqual(unk["product_count"], 0)
        self.assertEqual(unk["saturation"], "empty")
        self.assertEqual(unk["gap_score"], competitors.SATURATION_BASE["empty"])
        self.assertIn("No competitor map", unk["gap"])


def _op(tid, score, verdict, fit=60, gap=50):
    return {"theme_id": tid, "latest": {"score": score, "verdict": verdict},
            "fit": {"score": fit} if fit is not None else None,
            "competition": {"gap_score": gap} if gap is not None else None}


class RankingTests(unittest.TestCase):
    def test_paying_customer_outranks_higher_phrase_score_and_neutral_fallbacks(self):
        st = store.new_state()
        st["opportunities"] = {
            "manual_data": _op("manual_data", 62, "promising"),
            "ai_overrefill": _op("ai_overrefill", 90, "validated", fit=None, gap=None),
        }
        self.assertEqual([o["theme_id"] for o in dashboard.ranked_opportunities(st)], ["ai_overrefill", "manual_data"])
        # old records without fit/competition fall back to neutral values instead of crashing
        self.assertEqual(dashboard.priority_of(st["opportunities"]["ai_overrefill"]),
                         founder.priority(90, dashboard.NEUTRAL_FIT, 50))
        st["prospects"]["p:x:1"] = {"id": "p:x:1", "theme_id": "manual_data", "status": "paid", "amount": 40,
                                    "history": [{"ts": "2026-12-01T00:00:00Z", "status": "paid", "amount": 40}]}
        self.assertEqual([o["theme_id"] for o in dashboard.ranked_opportunities(st)], ["manual_data", "ai_overrefill"])
        self.assertEqual(dashboard.pick_top(st)["theme_id"], "manual_data")
        self.assertEqual(prospects.proof(st, "manual_data")["mrr"], 40.0)


class StaleProspectTests(unittest.TestCase):
    def _item(self, date=None, recent=False, kind="ask"):
        item = {"id": "h1", "type": kind, "source": "hn_story", "author": "alice",
                "title": "Ask HN: would you pay for a tool to chase late invoices?",
                "text": "we would pay a consultant, too expensive to hire", "recent": recent}
        if date:
            item["date"] = date
        return item

    def test_old_thread_is_demoted_below_recent_copy(self):
        fresh = prospects.score_intent(self._item("2026-11-01T00:00:00Z", recent=True))
        old = prospects.score_intent(self._item("2018-05-15T12:00:00Z"))
        self.assertGreaterEqual(fresh[0] - old[0], prospects.STALE_PENALTY)
        self.assertTrue(any("old thread" in r and "2018" in r for r in old[2]))
        self.assertNotEqual(old[1], "hot")
        self.assertEqual(fresh[1], "warm")
        self.assertEqual(old[1], "cold")

    def test_undated_item_is_not_penalised(self):
        undated = prospects.score_intent(self._item(None))
        recent_date = prospects.score_intent(self._item("2026-12-01T00:00:00Z"))
        self.assertEqual(undated[0], recent_date[0])
        self.assertFalse(any("old thread" in r for r in undated[2]))

    def test_sync_skips_and_prunes_old_threads_but_keeps_touched(self):
        st = store.new_state()
        theme = {"id": "late_payment", "label": "Late payments"}
        old_item = self._item("2018-05-15T12:00:00Z", kind="pain")
        new_item = self._item("2026-12-01T00:00:00Z", recent=True, kind="pain")
        new_item["id"], new_item["author"] = "h2", "bob"
        added, _ = prospects.sync(st, theme, [old_item, new_item], ts="2026-12-22T00:00:00Z")
        self.assertEqual(added, 1)
        self.assertEqual([p["author"] for p in st["prospects"].values()], ["bob"])
        base = {"theme_id": "late_payment", "source": "hn_comment", "date": "2018-05-15T12:00:00Z",
                "draft": "", "history": []}
        st["prospects"]["p:late_payment:old"] = dict(base, id="p:late_payment:old", author="carol", status="new")
        st["prospects"]["p:late_payment:touched"] = dict(base, id="p:late_payment:touched", author="dave", status="contacted")
        prospects.sync(st, theme, [], ts="2026-12-22T00:00:00Z")
        ids = set(st["prospects"])
        self.assertNotIn("p:late_payment:old", ids)
        self.assertIn("p:late_payment:touched", ids)
        self.assertIn(prospects.prospect_id("late_payment", new_item), ids)


if __name__ == "__main__":
    unittest.main()
