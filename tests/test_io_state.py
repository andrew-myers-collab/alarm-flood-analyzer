import unittest

from alarm_flood_analyzer import io as logio
from alarm_flood_analyzer import state
from tests.helpers import csv_text, tmpdir, write_file

A = "2026-11-03T10:00:00.000-06:00"
B = "2026-11-03T10:05:00.000-06:00"
C = "2026-11-03T10:10:00.250-06:00"


def row(ts, event, tag="DEMO-PT-101.HI", console="AREA-1", prio="HIGH"):
    return (ts, console, tag, prio, event, "msg")


class IoStateTests(unittest.TestCase):
    def read(self, rows, name="a.csv", newline="\n"):
        path = write_file(tmpdir(self), name, csv_text(rows), newline)
        return logio.read_logs([path])

    def test_reads_csv(self):
        events, findings = self.read([row(A, "ACT"), row(B, "RTN")])
        self.assertEqual([e.event for e in events], ["ACT", "RTN"])
        self.assertEqual(events[0].tag, "DEMO-PT-101.HI")
        self.assertEqual(events[1].ts.minute, 5)
        self.assertEqual(findings, [])

    def test_crlf_and_lf_read_the_same(self):
        rows = [row(A, "ACT"), row(B, "RTN")]
        lf, _ = self.read(rows, newline="\n")
        crlf, _ = self.read(rows, newline="\r\n")
        self.assertEqual(lf, crlf)

    def test_sorts_unsorted_rows(self):
        events, _ = self.read([row(C, "RTN"), row(A, "ACT"), row(B, "ACK")])
        self.assertEqual([e.event for e in events], ["ACT", "ACK", "RTN"])

    def test_merges_two_files(self):
        d = tmpdir(self)
        one = write_file(d, "one.csv", csv_text([row(A, "ACT"), row(C, "RTN")]))
        two = write_file(d, "two.csv", csv_text([row(B, "ACK")]))
        events, _ = logio.read_logs([one, two])
        self.assertEqual([e.event for e in events], ["ACT", "ACK", "RTN"])

    def test_same_timestamp_keeps_file_order(self):
        d = tmpdir(self)
        one = write_file(d, "one.csv", csv_text([row(A, "ACT")]))
        two = write_file(d, "two.csv", csv_text([row(A, "RTN")]))
        events, _ = logio.read_logs([one, two])
        self.assertEqual([e.event for e in events], ["ACT", "RTN"])

    def test_alg001_bad_fields_skip_the_row(self):
        events, findings = self.read([
            row("not-a-time", "ACT"), row(A, "ACT", prio="URGENT"), row(B, "BOOM"),
            row("2026-11-03T10:00:00", "ACT"), row(C, "ACT")])
        self.assertEqual([f.code for f in findings], ["ALG001"] * 4)
        self.assertEqual(len(events), 1)
        self.assertEqual(findings[0].line, 2)

    def test_alg002_double_act_not_counted(self):
        events, _ = self.read([row(A, "ACT"), row(B, "ACT"), row(C, "RTN")])
        consoles, findings = state.run(events)
        self.assertEqual([f.code for f in findings], ["ALG002"])
        self.assertEqual(len(consoles["AREA-1"].annuns), 1)

    def test_alg003_orphan_rtn_ignored(self):
        events, _ = self.read([row(A, "RTN"), row(B, "ACT")])
        consoles, findings = state.run(events)
        self.assertEqual([f.code for f in findings], ["ALG003"])
        self.assertEqual(consoles["AREA-1"].intervals[0].end, None)

    def test_ack_keeps_the_tag_active(self):
        events, _ = self.read([row(A, "ACT"), row(B, "ACK"), row(C, "ACT")])
        consoles, findings = state.run(events)
        self.assertEqual([f.code for f in findings], ["ALG002"])
        iv = consoles["AREA-1"].intervals
        self.assertEqual((len(iv), iv[0].end), (1, None))

    def test_bad_header_raises(self):
        path = write_file(tmpdir(self), "bad.csv", "a,b,c\n1,2,3\n")
        with self.assertRaises(ValueError):
            logio.read_logs([path])


if __name__ == "__main__":
    unittest.main()
