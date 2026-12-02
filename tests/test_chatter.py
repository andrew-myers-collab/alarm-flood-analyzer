import unittest
from datetime import timedelta

from alarm_flood_analyzer import chatter
from tests.helpers import T, anns, compute, cs_from


def at(*seconds):
    return [T("10:00") + timedelta(seconds=s) for s in seconds]


class ChatterTests(unittest.TestCase):
    def test_three_in_60_s_fires(self):
        self.assertEqual(len(chatter.episodes(at(0, 30, 60), 3, 60)), 1)

    def test_three_in_61_s_does_not(self):
        self.assertEqual(chatter.episodes(at(0, 30, 61), 3, 60), [])

    def test_overlapping_windows_merge(self):
        self.assertEqual(len(chatter.episodes(at(0, 30, 60, 90), 3, 60)), 1)

    def test_separate_episodes(self):
        self.assertEqual(len(chatter.episodes(at(0, 10, 20, 200, 210, 220), 3, 60)), 2)

    def test_per_tag_count_in_afm07(self):
        times = at(0, 10, 20, 300, 310, 320)
        other = at(0, 100, 200, 300)
        cs = cs_from(anns(times, tag="DEMO-X.HI") + anns(other, tag="DEMO-Y.HI"))
        m, res = compute(cs)
        self.assertEqual(m["AFM07"]["data"]["tags"], {"DEMO-X.HI": 2})
        self.assertEqual(m["AFM07"]["status"], "exceeds")
        actor = [a for a in res["badactors"] if a["tag"] == "DEMO-X.HI"][0]
        self.assertEqual(actor["chatter_episodes"], 2)

    def test_no_chatter_is_within(self):
        m, _ = compute(cs_from(anns(at(0, 100, 200))))
        self.assertEqual((m["AFM07"]["value"], m["AFM07"]["status"]), (0, "within"))


if __name__ == "__main__":
    unittest.main()
