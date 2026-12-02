"""Command line: report, floods, badactors, check."""
import argparse
import csv
import sys
from datetime import datetime

from . import metrics, report, thresholds


def _ts(text):
    try:  # a time without an offset uses the log offset
        return datetime.fromisoformat(text.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(f"bad timestamp '{text}'")


def _parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("logs", nargs="+", metavar="LOG.csv")
    common.add_argument("--console", metavar="NAME")
    common.add_argument("--from", dest="start", type=_ts, metavar="TS")
    common.add_argument("--to", dest="end", type=_ts, metavar="TS")
    common.add_argument("--thresholds", metavar="FILE.json")
    common.add_argument("--format", choices=("text", "json", "csv"), default="text")
    parser = argparse.ArgumentParser(prog="alarm_flood_analyzer", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report", parents=[common], help="metrics per console")
    sub.add_parser("floods", parents=[common], help="list flood episodes")
    bad = sub.add_parser("badactors", parents=[common], help="top tags to fix first")
    bad.add_argument("--top", type=int, default=10)
    sub.add_parser("check", parents=[common], help="data findings only")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    if args.command == "badactors" and args.top < 1:
        print("error: --top must be 1 or more", file=sys.stderr)
        return 2
    try:
        th = thresholds.load(args.thresholds)
        data = metrics.analyze(args.logs, args.console, args.start, args.end, th)
    except (OSError, ValueError, csv.Error) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    has_error = any(f.severity == "error" for f in data["findings"])
    if args.command == "report":
        text = report.report(data, args.format)
        code = 1 if has_error or any(
            m["status"] == "exceeds" for r in data["results"] for m in r["metrics"]) else 0
    elif args.command == "floods":
        text, code = report.floods(data, args.format), 0
    elif args.command == "badactors":
        text, code = report.badactors(data, args.format, args.top), 0
    else:
        text, code = report.check(data, args.format), 1 if has_error else 0
    print(text)
    return code
