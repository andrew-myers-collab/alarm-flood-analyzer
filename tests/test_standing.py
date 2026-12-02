import unittest
from datetime import timedelta

from alarm_flood_analyzer import metrics, standing, thresholds
from alarm_flood_analyzer.state import Interval
from tests.helpers import T, compute, cs_from

TH = thresholds.DEFAULTS
DAY = timedelta(days=1)


def win(start, end):
    return metrics.Window(T(start, 2), T(end, 8), 10)


class StaleStandingTests(unittest.TestCase):
    def stale(self, start, end, window=("00:00", "00:00")):
        return standing.stale([Interval("DEMO-S.LO", start, end)], win(*window), TH)

    def test_stale_after_24_h_plus_1_s_but_not_at_exactly_24_h(self):
        t0 = T("08:00", 2)
        _, tags = self.stale(t0, t0 + DAY + timedelta(seconds=1))
        self.assertEqual(tags, ["DEMO-S.LO"])
        per_day, tags = self.stale(t0, t0 + DAY)
        self.assertEqual((tags, max(per_day.values())), ([], 0))

    def test_stale_runs_to_the_window_end(self):
        per_day, tags = self.stale(T("08:00", 2), None)
        self.assertEqual(tags, ["DEMO-S.LO"])
        self.assertEqual(per_day["2026-11-03"], 1)
        self.assertEqual(per_day["2026-11-07"], 1)
        self.assertEqual(per_day["2026-11-02"], 0)

    def test_stale_count_per_calendar_day(self):
        ivs = [Interval(f"DEMO-S{i}.LO", T("08:00", 2), T("12:00", 3 + i)) for i in range(3)]
        per_day, _ = standing.stale(ivs, win("00:00", "00:00"), TH)
        self.assertEqual([per_day[f"2026-11-0{d}"] for d in (2, 3, 4, 5, 6)], [0, 3, 2, 1, 0])
        m, _ = compute(cs_from(intervals=ivs), start="2026-11-02T00:00", end="2026-11-08T00:00")
        self.assertEqual((m["AFM08"]["value"], m["AFM08"]["status"]), (3, "within"))

    def test_stale_max_threshold_exceeds(self):
        ivs = [Interval(f"DEMO-S{i}.LO", T("08:00", 2), None) for i in range(6)]
        m, _ = compute(cs_from(intervals=ivs), start="2026-11-02T00:00", end="2026-11-08T00:00")
        self.assertEqual((m["AFM08"]["value"], m["AFM08"]["status"]), (6, "exceeds"))

    def test_hourly_snapshot_count(self):
        w = metrics.Window(T("10:00"), T("13:00"), 10)
        ivs = [Interval("A", T("10:30"), T("11:30")), Interval("B", T("10:00"), None),
               Interval("C", T("09:00"), T("12:15"))]
        self.assertEqual(standing.hourly(ivs, w), [2, 3, 2])

    def test_rtn_at_the_snapshot_second_is_inactive(self):
        w = metrics.Window(T("10:00"), T("12:00"), 10)
        ivs = [Interval("A", T("09:30"), T("11:00:00")), Interval("B", T("11:00:00"), T("11:30"))]
        self.assertEqual(standing.hourly(ivs, w), [1, 1])

    def test_afm09_max_and_mean_and_status(self):
        ivs = [Interval(f"T{i}", T("10:30"), T("11:30")) for i in range(11)]
        m, _ = compute(cs_from(intervals=ivs), start="10:00", end="13:00")
        self.assertEqual(m["AFM09"]["value"], 11)
        self.assertEqual(m["AFM09"]["status"], "exceeds")
        self.assertAlmostEqual(m["AFM09"]["data"]["mean"], 11 / 3)

    def test_afm11_unacknowledged_at_window_end(self):
        flow = [(T("10:01"), "A", "ACT"), (T("10:02"), "A", "ACK"),
                (T("10:03"), "B", "ACT"), (T("10:04"), "C", "ACT"), (T("10:05"), "C", "ACK"),
                (T("10:06"), "C", "ACT"), (T("11:30"), "D", "ACT")]
        m, _ = compute(cs_from(ackflow=flow))
        self.assertEqual(m["AFM11"]["value"], 2)  # B and C; D is after the window end


if __name__ == "__main__":
    unittest.main()
