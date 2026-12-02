"""Small fixtures for the tests."""
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alarm_flood_analyzer import metrics, state, thresholds
from alarm_flood_analyzer.io import HEADER

ROOT = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=-6))


def T(text, day=3):
    """Time on 2026-11-<day>. Text is HH:MM[:SS[.fff]] or a full ISO string."""
    if "-" in text:
        dt = datetime.fromisoformat(text)
        return dt.replace(tzinfo=TZ) if dt.tzinfo is None else dt.astimezone(TZ)
    return datetime.fromisoformat(f"2026-11-{day:02d}T{text}-06:00")


def csv_text(rows):
    """Build CSV text from (timestamp, console, tag, priority, event, message) tuples."""
    return "\n".join([",".join(HEADER)] + [",".join(r) for r in rows]) + "\n"


def write_file(directory, name, text, newline="\n"):
    path = Path(directory) / name
    path.write_bytes(text.replace("\n", newline).encode("utf-8"))
    return str(path)


def tmpdir(testcase):
    holder = tempfile.TemporaryDirectory()
    testcase.addCleanup(holder.cleanup)
    return holder.name


def cs_from(annuns=(), intervals=(), ackflow=()):
    """Build a ConsoleState. annuns: (time, tag, priority); intervals: (tag, start, end)."""
    cs = state.ConsoleState()
    cs.annuns = [state.Annun(*a) for a in annuns]
    cs.intervals = [state.Interval(*i) for i in intervals]
    cs.ackflow = list(ackflow)
    return cs


def anns(times, prio="LOW", tag=None):
    """Annunciations at the given times. Each gets its own tag unless tag is set."""
    return [(t, tag or f"DEMO-T-{i:03d}.HI", prio) for i, t in enumerate(times)]


def spread(count, start="10:00", minutes=10):
    """`count` times spread inside [start, start + minutes)."""
    base = T(start)
    step = timedelta(minutes=minutes) / max(count, 1)
    return [base + i * step for i in range(count)]


def compute(cs, start="10:00", end="11:00", th=None):
    win = metrics.Window(T(start), T(end), (th or thresholds.DEFAULTS)["period_minutes"])
    res = metrics.compute_console("C1", cs, win, th or thresholds.DEFAULTS)
    return {m["id"]: m for m in res["metrics"]}, res
