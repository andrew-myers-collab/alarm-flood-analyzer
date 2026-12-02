"""Stale alarms (active too long) and standing alarms (hourly snapshots)."""
from datetime import timedelta


def stale(intervals, win, th):
    """Return ({day: stale count}, sorted stale tags).

    A tag is stale after it stays active for more than stale_hours.
    The stale span ends at the RTN or at the window end.
    """
    limit = timedelta(hours=th["stale_hours"])
    spans = []
    for iv in intervals:
        end = win.end if iv.end is None or iv.end > win.end else iv.end
        if end > iv.start + limit:
            spans.append((iv.tag, iv.start + limit, end))
    per_day = {}
    day = win.start.replace(hour=0, minute=0, second=0, microsecond=0)
    while day < win.end:
        nxt = day + timedelta(days=1)
        per_day[day.date().isoformat()] = sum(1 for _t, s, e in spans if s < nxt and e > day)
        day = nxt
    return per_day, sorted({t for t, _s, _e in spans})


def hourly(intervals, win):
    """Return the active-tag count at each whole hour in the window.

    A tag is active from its ACT second up to, not including, its RTN second.
    """
    hour = timedelta(hours=1)
    first = win.start.replace(minute=0, second=0, microsecond=0)
    if first < win.start:
        first += hour
    k = -((first - win.end) // hour)
    if k <= 0:
        return []
    diff = [0] * (k + 1)
    for iv in intervals:
        lo = max(0, -((first - iv.start) // hour))
        hi = k if iv.end is None else min(k, -((first - iv.end) // hour))
        if hi > lo:
            diff[lo] += 1
            diff[hi] -= 1
    out, run = [], 0
    for i in range(k):
        run += diff[i]
        out.append(run)
    return out
