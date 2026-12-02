"""Read alarm event logs from CSV files."""
import csv
from collections import namedtuple
from datetime import datetime
from pathlib import Path

HEADER = ["timestamp", "console", "tag", "priority", "event", "message"]
PRIORITIES = ("HIGH", "MEDIUM", "LOW")
EVENTS = ("ACT", "RTN", "ACK")

Event = namedtuple("Event", "ts console tag priority event message file line")
Finding = namedtuple("Finding", "code severity file line message")


def parse_ts(text):
    """Parse an ISO 8601 timestamp. An offset is required."""
    ts = datetime.fromisoformat(text.strip())
    if ts.tzinfo is None:
        raise ValueError("timestamp has no offset")
    return ts


def _read_file(path, file_index, raw, findings):
    name = Path(path).name
    with open(path, newline="", encoding="utf-8-sig") as handle:
        rows = csv.reader(handle)
        header = next(rows, None)
        if header is None or [h.strip().lower() for h in header] != HEADER:
            raise ValueError(f"{name}: header must be {','.join(HEADER)}")
        for row in rows:
            line = rows.line_num
            if not any(cell.strip() for cell in row):
                continue
            problem = None
            if len(row) < 5:
                problem = "row has fewer than 5 fields"
            else:
                try:
                    ts = parse_ts(row[0])
                except ValueError:
                    problem = f"bad timestamp '{row[0]}'"
                priority = row[3].strip().upper()
                event = row[4].strip().upper()
                if problem is None and priority not in PRIORITIES:
                    problem = f"bad priority '{row[3]}'"
                if problem is None and event not in EVENTS:
                    problem = f"bad event '{row[4]}'"
                if problem is None and (not row[1].strip() or not row[2].strip()):
                    problem = "empty console or tag"
            if problem:
                findings.append(Finding("ALG001", "error", name, line, problem + "; row skipped"))
                continue
            message = ",".join(row[5:])
            raw.append((ts, file_index, line, row[1].strip(), row[2].strip(),
                        priority, event, message, name))


def read_logs(paths):
    """Return (events sorted by timestamp then file order, findings).

    All timestamps move to the offset of the first valid row.
    """
    raw, findings = [], []
    for index, path in enumerate(paths):
        _read_file(path, index, raw, findings)
    events = []
    if raw:
        zone = raw[0][0].tzinfo
        raw.sort(key=lambda r: (r[0], r[1], r[2]))
        for ts, _fi, line, console, tag, priority, event, message, name in raw:
            events.append(Event(ts.astimezone(zone), console, tag, priority,
                                event, message, name, line))
    return events, findings
