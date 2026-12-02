"""Per-tag active state machine: inactive -> ACT -> active -> RTN -> inactive."""
from collections import namedtuple

from .io import Finding

Annun = namedtuple("Annun", "ts tag priority")
Interval = namedtuple("Interval", "tag start end")  # end is None while active


class ConsoleState:
    def __init__(self):
        self.annuns = []     # counted ACT rows
        self.intervals = []  # active intervals
        self.ackflow = []    # (ts, tag, "ACT" or "ACK") in order


def run(events):
    """Run the state machine. Return ({console: ConsoleState}, findings)."""
    consoles, open_, findings = {}, {}, []
    for e in events:
        cs = consoles.setdefault(e.console, ConsoleState())
        key = (e.console, e.tag)
        if e.event == "ACT":
            if key in open_:
                findings.append(Finding("ALG002", "warning", e.file, e.line,
                                        f"ACT while active: {e.console} {e.tag}; not counted"))
                continue
            open_[key] = e.ts
            cs.annuns.append(Annun(e.ts, e.tag, e.priority))
            cs.ackflow.append((e.ts, e.tag, "ACT"))
        elif e.event == "RTN":
            if key not in open_:
                findings.append(Finding("ALG003", "warning", e.file, e.line,
                                        f"RTN while inactive: {e.console} {e.tag}; ignored"))
                continue
            cs.intervals.append(Interval(e.tag, open_.pop(key), e.ts))
        else:  # ACK does not change the active state
            cs.ackflow.append((e.ts, e.tag, "ACK"))
    for (console, tag), start in open_.items():
        consoles[console].intervals.append(Interval(tag, start, None))
    return consoles, findings
