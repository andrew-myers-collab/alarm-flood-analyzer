import unittest
from datetime import timedelta

from alarm_flood_analyzer import floods, metrics, state, thresholds
from tests.helpers import T, anns, compute, cs_from, spread

TH = thresholds.DEFAULTS
P0 = T("10:00")


def find(counts):
    return floods.find(counts, P0, 10, TH, [])


class FloodTests(unittest.TestCase):
    def test_ten_in_a_period_is_a_flood_and_nine_is_not(self):
        self.assertEqual(len(find([9, 0, 0])), 0)
        eps = find([10, 0, 0])
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["minutes"], 20)  # flood period plus closing period

    def test_episode_extends_through_a_period_of_seven(self):
        eps = find([12, 7, 6, 3, 0])
        self.assertEqual(len(eps), 1)
        self.assertEqual((eps[0]["start"], eps[0]["end"]), (T("10:00"), T("10:40")))

    def test_episode_ends_after_a_period_of_four(self):
        eps = find([12, 4, 9, 0])
        self.assertEqual(len(eps), 1)
        self.assertEqual(eps[0]["end"], T("10:20"))
        self.assertEqual(eps[0]["minutes"], 20)

    def test_two_separate_episodes(self):
        eps = find([11, 2, 0, 15, 1])
        self.assertEqual([e["start"] for e in eps], [T("10:00"), T("10:30")])

    def test_episode_open_at_window_end_stops_there(self):
        eps = find([3, 12, 8])
        self.assertEqual((eps[0]["start"], eps[0]["end"]), (T("10:10"), T("10:30")))

    def test_afm04_percent_of_periods_in_flood(self):
        times = spread(10, "10:00") + spread(25, "10:10")
        m, _ = compute(cs_from(anns(times)), start="10:00", end="12:00")
        self.assertEqual(m["AFM04"]["data"]["flood_periods"], 2)
        self.assertAlmostEqual(m["AFM04"]["value"], 2 * 100 / 12)
        self.assertEqual(m["AFM04"]["status"], "exceeds")

    def test_top_three_tags_per_episode(self):
        events = []
        for tag, n in [("DEMO-A.HI", 5), ("DEMO-B.HI", 4), ("DEMO-C.HI", 4), ("DEMO-D.HI", 3)]:
            events += [(T("10:00") + timedelta(seconds=10 * len(events) + 1), tag, "LOW")
                       for _ in range(n)]
        ann = [state.Annun(*e) for e in events]
        eps = floods.find(metrics.period_counts([a.ts for a in ann],
                                                metrics.Window(T("10:00"), T("11:00"))),
                          P0, 10, TH, ann)
        self.assertEqual(eps[0]["annunciations"], 16)
        self.assertEqual([(t["tag"], t["count"]) for t in eps[0]["top_tags"]],
                         [("DEMO-A.HI", 5), ("DEMO-B.HI", 4), ("DEMO-C.HI", 4)])

    def test_afm05_total_minutes(self):
        times = spread(12, "10:00") + spread(12, "10:30")
        m, _ = compute(cs_from(anns(times)), start="10:00", end="12:00")
        self.assertEqual((m["AFM05"]["value"], m["AFM05"]["data"]["total_minutes"]), (2, 40))


if __name__ == "__main__":
    unittest.main()
