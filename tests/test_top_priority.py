import unittest

from alarm_flood_analyzer import metrics
from tests.helpers import T, anns, compute, cs_from, spread


class TopPriorityTests(unittest.TestCase):
    def test_top10_share_formula_and_cumulative_percent(self):
        ann = []
        for i in range(12):  # 12 tags with 5 annunciations each, one tag with 40
            ann += anns(spread(5, "10:00", 60), tag=f"DEMO-A{i:02d}.HI")
        ann += anns(spread(40, "10:00", 60), tag="DEMO-BIG.HI")
        m, res = compute(cs_from(ann))
        total = 100
        self.assertEqual(res["annunciations"], total)
        self.assertAlmostEqual(m["AFM06"]["value"], (40 + 9 * 5) * 100 / total)
        self.assertEqual(m["AFM06"]["status"], "exceeds")
        actors = res["badactors"]
        self.assertEqual(actors[0]["tag"], "DEMO-BIG.HI")
        self.assertAlmostEqual(actors[0]["cum_pct"], 40.0)
        self.assertAlmostEqual(actors[-1]["cum_pct"], 100.0)

    def test_ties_rank_by_tag_name(self):
        ann = anns(spread(2, "10:00", 60), tag="DEMO-B.HI") + anns(spread(2, "10:10", 60), tag="DEMO-A.HI")
        self.assertEqual([t for t, _ in metrics.rank_tags([metrics.state.Annun(*a) for a in ann])],
                         ["DEMO-A.HI", "DEMO-B.HI"])

    def test_afm10_tolerance_edge(self):
        def mix(low, med, high):
            ann = (anns(spread(low), "LOW") + anns(spread(med), "MEDIUM")
                   + anns(spread(high), "HIGH"))
            return compute(cs_from(ann))[0]["AFM10"]
        self.assertEqual(mix(80, 15, 5)["status"], "within")
        self.assertEqual(mix(70, 25, 5)["status"], "within")    # exactly 10 points off
        self.assertEqual(mix(69, 26, 5)["status"], "exceeds")   # 11 points off
        self.assertEqual(mix(80, 5, 15)["status"], "within")

    def test_zero_annunciations_gives_na(self):
        m, res = compute(cs_from())
        self.assertEqual(res["annunciations"], 0)
        for mid in ("AFM06", "AFM10"):
            self.assertEqual(m[mid]["status"], "n/a")
        self.assertEqual(m["AFM01"]["value"], 0.0)
        self.assertEqual(res["badactors"], [])


if __name__ == "__main__":
    unittest.main()
