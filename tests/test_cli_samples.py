import contextlib
import importlib.util
import io
import json
import re
import subprocess
import sys
import unittest

from alarm_flood_analyzer import cli, metrics, thresholds
from tests.helpers import ROOT, T, anns, compute, cs_from, csv_text, spread, tmpdir, write_file

WEEK = str(ROOT / "samples" / "week.csv")
DEFECTS = str(ROOT / "samples" / "defects.csv")


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as exit_:
            code = exit_.code
    return code, out.getvalue(), err.getvalue()


def load_generator():
    spec = importlib.util.spec_from_file_location("gen_samples", ROOT / "tools" / "gen_samples.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metric(console_block, mid):
    return console_block["metrics"][mid]


class CliSampleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        code, out, _ = run("report", WEEK, "--format", "json")
        cls.code, cls.data = code, json.loads(out)
        cls.area = {c["console"]: c for c in cls.data["consoles"]}

    def test_exit_1_on_week_csv(self):
        self.assertEqual(self.code, 1)
        proc = subprocess.run([sys.executable, "-m", "alarm_flood_analyzer", "report", WEEK],
                              cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("AFM03", proc.stdout)

    def test_json_schema_keys(self):
        self.assertEqual(set(self.data), {"note", "thresholds", "window", "consoles", "findings"})
        block = self.data["consoles"][0]
        self.assertEqual(set(block), {"console", "window_hours", "periods", "annunciations",
                                      "metrics"})
        self.assertEqual(set(block["metrics"]), {f"AFM{i:02d}" for i in range(1, 12)})
        self.assertEqual(set(metric(block, "AFM01")),
                         {"name", "value", "threshold", "status", "band", "detail", "data"})

    def test_generator_is_deterministic(self):
        gen = load_generator()
        self.assertEqual(gen.build_week(), gen.build_week())
        one, two = tmpdir(self), tmpdir(self)
        with contextlib.redirect_stdout(io.StringIO()):
            gen.main(one)
            gen.main(two)
        for name in ("week.csv", "defects.csv"):
            with open(f"{one}/{name}", "rb") as a, open(f"{two}/{name}", "rb") as b:
                self.assertEqual(a.read(), b.read())

    def test_committed_samples_match_the_generator(self):
        gen = load_generator()
        import csv
        for name, rows in (("week.csv", gen.build_week()), ("defects.csv", gen.build_defects())):
            with open(ROOT / "samples" / name, newline="", encoding="utf-8") as handle:
                read = list(csv.reader(handle))
            self.assertEqual(read[0], gen.HEADER)
            self.assertEqual(read[1:], rows)

    def test_planted_findings_appear(self):
        a1, a2 = self.area["AREA-1"], self.area["AREA-2"]
        self.assertEqual((a1["periods"], a2["periods"]), (1008, 1008))
        self.assertEqual(a1["window_hours"], 168.0)
        # AREA-1 flood: 40 minutes, 54 annunciations, peak 25
        self.assertEqual(metric(a1, "AFM03")["value"], 25)
        self.assertEqual(metric(a1, "AFM03")["status"], "exceeds")
        flood = metric(a1, "AFM05")
        self.assertEqual(flood["value"], 1)
        episode = flood["data"]["episodes"][0]
        self.assertEqual((episode["minutes"], episode["annunciations"]), (40, 54))
        self.assertTrue(episode["start"].startswith("2026-11-04T10:00"))
        self.assertAlmostEqual(metric(a1, "AFM04")["value"], 2 * 100 / 1008)
        # AREA-1 chatter and stale
        self.assertEqual(metric(a1, "AFM07")["data"]["tags"], {"DEMO-PT-101.HI": 3})
        self.assertEqual(metric(a1, "AFM08")["value"], 1)
        self.assertEqual(metric(a1, "AFM08")["data"]["tags"], ["DEMO-LS-205.LO"])
        self.assertEqual(metric(a1, "AFM08")["data"]["per_day"]["2026-11-03"], 1)
        self.assertEqual(metric(a1, "AFM08")["data"]["per_day"]["2026-11-02"], 0)
        # AREA-2 standing, bad actor, priority
        self.assertEqual(metric(a2, "AFM09")["value"], 12)
        self.assertEqual(metric(a2, "AFM09")["status"], "exceeds")
        self.assertEqual(metric(a2, "AFM05")["value"], 0)
        self.assertEqual(metric(a2, "AFM07")["value"], 0)
        self.assertEqual(metric(a2, "AFM06")["status"], "exceeds")
        self.assertEqual(metric(a2, "AFM10")["status"], "exceeds")
        self.assertLess(metric(a2, "AFM03")["value"], 10)
        _, out, _ = run("badactors", WEEK, "--console", "AREA-2", "--format", "json")
        top = json.loads(out)["consoles"][0]["tags"]
        self.assertEqual((top[0]["tag"], top[0]["annunciations"]), ("DEMO-FT-310.LO", 300))
        self.assertEqual(len(top), 10)
        # defects.csv: one finding of each kind
        _, out, _ = run("check", DEFECTS, "--format", "json")
        codes = sorted(f["code"] for f in json.loads(out)["findings"])
        self.assertEqual(codes, ["ALG001", "ALG002", "ALG003", "ALG004"])

    def test_lf_and_crlf_checkouts_give_the_same_result(self):
        d = tmpdir(self)
        for newline in ("\n", "\r\n"):
            with open(WEEK, newline="", encoding="utf-8") as handle:
                text = handle.read().replace("\r\n", "\n")
            path = write_file(d, f"week_{len(newline)}.csv", text, newline)
            code, out, _ = run("report", path, "--format", "json")
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["consoles"], self.data["consoles"])

    def test_floods_and_badactors_exit_0(self):
        code, out, _ = run("floods", WEEK)
        self.assertEqual(code, 0)
        self.assertIn("54 alarms", out)
        code, out, _ = run("badactors", WEEK, "--top", "3")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("DEMO-FT-310.LO"), 1)

    def test_demo_text_lines(self):
        code, out, _ = run("report", WEEK)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"AFM03  peak per 10 min\s+25\s+guidance <= 10\s+exceeds guidance")
        self.assertIn("2026-11-04 10:00-10:40, 54 alarms", out)
        self.assertRegex(out, r"AFM09  standing alarms \(max\)\s+12 ")
        self.assertTrue(out.rstrip().endswith("This is not a conformance assessment."))

    def test_exit_2_on_usage_and_file_errors(self):
        self.assertEqual(run("report")[0], 2)
        self.assertEqual(run("nothing", WEEK)[0], 2)
        self.assertEqual(run("report", str(ROOT / "missing.csv"))[0], 2)
        self.assertEqual(run("report", WEEK, "--console", "NOPE")[0], 2)
        self.assertEqual(run("report", WEEK, "--thresholds", str(ROOT / "missing.json"))[0], 2)
        self.assertEqual(run("badactors", WEEK, "--top", "0")[0], 2)

    def test_check_exit_codes(self):
        self.assertEqual(run("check", DEFECTS)[0], 1)
        d = tmpdir(self)
        path = write_file(d, "ok.csv", csv_text([("2026-11-03T10:00:00-06:00", "AREA-1", "DEMO-A.HI",
                                                   "LOW", "ACT", "m")]))
        self.assertEqual(run("check", path)[0], 0)

    def test_window_options(self):
        code, out, _ = run("report", WEEK, "--console", "AREA-1", "--from",
                           "2026-11-04T10:00:00-06:00", "--to", "2026-11-04T10:50:00-06:00",
                           "--format", "json")
        block = json.loads(out)["consoles"][0]
        self.assertAlmostEqual(block["window_hours"], 50 / 60)
        self.assertEqual(block["annunciations"], 54)

    def test_csv_format_has_one_row_per_metric(self):
        _, out, _ = run("report", WEEK, "--format", "csv")
        self.assertEqual(len(out.strip().splitlines()), 1 + 2 * 11)


class ThresholdTests(unittest.TestCase):
    def test_a_threshold_change_alters_a_status(self):
        cs = cs_from(anns(spread(13, minutes=60)))
        before, _ = compute(cs)
        self.assertEqual(before["AFM01"]["status"], "exceeds")
        th = thresholds.merge(thresholds.DEFAULTS, {"rate_per_hour_max": 20})
        after, _ = compute(cs, th=th)
        self.assertEqual((after["AFM01"]["status"], after["AFM01"]["band"]), ("within", "manageable"))

    def test_thresholds_file_changes_a_cli_status(self):
        d = tmpdir(self)
        path = write_file(d, "th.json", json.dumps({"max_per_period": 30}))
        _, base, _ = run("report", WEEK, "--format", "json")
        _, changed, _ = run("report", WEEK, "--format", "json", "--thresholds", path)
        get = lambda out: json.loads(out)["consoles"][0]["metrics"]["AFM03"]["status"]  # noqa
        self.assertEqual((get(base), get(changed)), ("exceeds", "within"))

    def test_every_default_key_can_be_set(self):
        for key, value in thresholds.DEFAULTS.items():
            with self.subTest(key=key):
                new = {k: v + 1 for k, v in value.items()} if isinstance(value, dict) else value + 1
                th = thresholds.merge(thresholds.DEFAULTS, {key: new})
                self.assertNotEqual(th[key], value)

    def test_bad_thresholds_are_rejected(self):
        for bad in ({"nope": 1}, {"flood_start": "ten"}, {"flood_start": 1.5},
                    {"priority_targets": {"URGENT": 1}}, {"chatter_count": 1}, [1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                thresholds.merge(thresholds.DEFAULTS, bad)


class WordingTests(unittest.TestCase):
    def test_no_standard_claims_in_the_repository(self):
        words = [a + b for a, b in (("compl", "iant"), ("conf", "orms"), ("pa", "ss"))]
        pattern = re.compile(r"\b(" + "|".join(words) + r")\b", re.I)
        for path in ROOT.rglob("*"):
            if path.suffix in {".py", ".md", ".yml", ".json"} and ".git" not in path.parts \
                    and "__pycache__" not in path.parts:
                with self.subTest(path=path.name):
                    self.assertIsNone(pattern.search(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
