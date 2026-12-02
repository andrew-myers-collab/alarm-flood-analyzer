import unittest
from datetime import timedelta

from alarm_flood_analyzer import metrics
from tests.helpers import T, anns, compute, cs_from, spread


class PeriodTests(unittest.TestCase):
    def test_periods_align_to_the_clock(self):
        win = metrics.Window(T("10:07:30"), T("10:43"), 10)
        self.assertEqual(win.p0, T("10:00"))
        self.assertEqual(win.periods, 5)
        counts = metrics.period_counts([T("10:09:59"), T("10:10:00")], win)
        self.assertEqual(counts, [1, 1, 0, 0, 0])

    def test_empty_periods_count(self):
        m, res = compute(cs_from(anns([T("10:01")])))
        self.assertEqual(res["periods"], 6)
        self.assertAlmostEqual(m["AFM02"]["value"], 1 / 6)

    def test_afm01_band_edges(self):
        def rate(n):
            m, _ = compute(cs_from(anns(spread(n, minutes=60))))
            return m["AFM01"]
        for n, status, band in [(6, "within", None), (7, "within", "manageable"),
                                (12, "within", "manageable"), (13, "exceeds", None)]:
            with self.subTest(n=n):
                self.assertEqual((rate(n)["status"], rate(n)["band"]), (status, band))
        self.assertEqual(rate(6)["value"], 6.0)

    def test_afm02_average_per_period(self):
        m, _ = compute(cs_from(anns(spread(12, minutes=60))))
        self.assertAlmostEqual(m["AFM02"]["value"], 2.0)

    def test_afm03_peak_in_one_period(self):
        times = spread(3, "10:00") + spread(8, "10:20") + spread(2, "10:40")
        m, _ = compute(cs_from(anns(times)))
        self.assertEqual(m["AFM03"]["value"], 8)
        self.assertEqual(m["AFM03"]["status"], "within")

    def test_short_window_gives_na(self):
        m, _ = compute(cs_from(anns([T("10:01")])), start="10:00", end="10:05")
        for mid in ("AFM01", "AFM02", "AFM03", "AFM04"):
            self.assertEqual(m[mid]["status"], "n/a")
            self.assertIsNone(m[mid]["value"])

    def test_events_outside_the_window_are_not_counted(self):
        m, res = compute(cs_from(anns([T("09:59"), T("10:30"), T("11:00")])))
        self.assertEqual(res["annunciations"], 1)

    def test_window_is_a_whole_number_of_periods(self):
        win = metrics.Window(T("00:00"), T("00:00") + timedelta(days=7), 10)
        self.assertEqual(win.periods, 1008)


if __name__ == "__main__":
    unittest.main()
