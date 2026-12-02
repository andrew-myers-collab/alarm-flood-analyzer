"""Window, fixed periods, and the per-console metrics AFM01 to AFM11."""
from collections import Counter
from datetime import timedelta

from . import chatter, floods, standing, state, thresholds
from . import io as logio

PRIORITY_ORDER = ("LOW", "MEDIUM", "HIGH")


def floor_period(dt, pm):
    """Round a time down to the clock-aligned period start."""
    minutes = dt.hour * 60 + dt.minute
    minutes -= minutes % pm
    return dt.replace(hour=minutes // 60, minute=minutes % 60, second=0, microsecond=0)


class Window:
    """Analysis window [start, end) split into fixed clock-aligned periods."""

    def __init__(self, start, end, pm=10):
        self.start, self.end, self.pm = start, end, pm
        self.step = timedelta(minutes=pm)
        self.hours = (end - start).total_seconds() / 3600
        self.p0 = floor_period(start, pm)
        self.periods = max(1, -((self.p0 - end) // self.step))
        self.short = (end - start) < self.step


def period_counts(times, win):
    counts = [0] * win.periods
    for t in times:
        if win.start <= t < win.end:
            counts[(t - win.p0) // win.step] += 1
    return counts


def rank_tags(annuns):
    """Return [(tag, count)] by count descending, then tag name."""
    return sorted(Counter(a.tag for a in annuns).items(), key=lambda kv: (-kv[1], kv[0]))


def _g(value):
    return f"{value:g}"


def _pct(value):
    return f"{value:.1f}%"


def _metric(mid, name, value, display, guidance, status, detail="", threshold=None,
            band=None, data=None):
    return {"id": mid, "name": name, "value": value, "display": display,
            "guidance": guidance, "status": status, "detail": detail,
            "threshold": threshold, "band": band, "data": data or {}}


def _unacknowledged(cs, end):
    flags = {}
    for ts, tag, kind in cs.ackflow:
        if ts < end:
            flags[tag] = kind == "ACT"
    return sum(1 for unacked in flags.values() if unacked)


def compute_console(name, cs, win, th):
    """Return the result dict for one console."""
    ann = [a for a in cs.annuns if win.start <= a.ts < win.end]
    n = len(ann)
    counts = period_counts([a.ts for a in ann], win)
    ms = []
    na = lambda mid, label: _metric(mid, label, None, "n/a", "", "n/a")  # noqa: E731

    # AFM01 average rate per hour
    acc, mx = th["rate_per_hour_acceptable"], th["rate_per_hour_max"]
    if win.short:
        ms.append(na("AFM01", "rate per hour"))
    else:
        rate = n / win.hours
        status = "exceeds" if rate > mx else "within"
        band = "manageable" if acc < rate <= mx else None
        ms.append(_metric("AFM01", "rate per hour", rate, f"{rate:.1f}",
                          f"guidance <= {_g(acc)} (max {_g(mx)})", status,
                          threshold={"acceptable": acc, "max": mx}, band=band))
    # AFM02 average per period
    label = f"average per {th['period_minutes']} min"
    if win.short:
        ms.append(na("AFM02", label))
    else:
        avg = n / win.periods
        ms.append(_metric("AFM02", label, avg, f"{avg:.1f}", "", "info"))
    # AFM03 peak in one period
    label = f"peak per {th['period_minutes']} min"
    peak = max(counts)
    if win.short:
        ms.append(na("AFM03", label))
    else:
        ms.append(_metric("AFM03", label, peak, str(peak),
                          f"guidance <= {_g(th['max_per_period'])}",
                          "exceeds" if peak > th["max_per_period"] else "within",
                          threshold=th["max_per_period"]))
    # AFM04 percent of periods in flood
    flood_periods = sum(1 for c in counts if c >= th["flood_start"])
    if win.short:
        ms.append(na("AFM04", "periods in flood"))
    else:
        pct = flood_periods * 100 / win.periods
        ms.append(_metric("AFM04", "periods in flood", pct, _pct(pct),
                          f"guidance <= {_pct(th['pct_periods_in_flood'])}",
                          "exceeds" if pct > th["pct_periods_in_flood"] else "within",
                          threshold=th["pct_periods_in_flood"],
                          data={"flood_periods": flood_periods, "periods": win.periods}))
    # AFM05 flood episodes
    episodes = floods.find(counts, win.p0, win.pm, th, ann)
    ms.append(_metric("AFM05", "flood episodes", len(episodes), str(len(episodes)), "", "info",
                      data={"total_minutes": sum(e["minutes"] for e in episodes),
                            "episodes": episodes}))
    for e in episodes:
        e["console"] = name
    # AFM06 top-10 share and bad actors
    ranked = rank_tags(ann)
    chatter_by_tag = {}
    times_by_tag = {}
    for a in ann:
        times_by_tag.setdefault(a.tag, []).append(a.ts)
    for tag, times in times_by_tag.items():
        eps = chatter.episodes(times, th["chatter_count"], th["chatter_window_s"])
        if eps:
            chatter_by_tag[tag] = len(eps)
    actors, running = [], 0
    for rank, (tag, count) in enumerate(ranked, 1):
        running += count
        actors.append({"rank": rank, "tag": tag, "annunciations": count,
                       "pct": count * 100 / n, "cum_pct": running * 100 / n,
                       "chatter_episodes": chatter_by_tag.get(tag, 0)})
    if n == 0:
        ms.append(na("AFM06", "top-10 share"))
    else:
        share = sum(c for _t, c in ranked[:10]) * 100 / n
        ms.append(_metric("AFM06", "top-10 share", share, _pct(share),
                          f"guidance <= {_pct(th['top10_share_pct'])}",
                          "exceeds" if share > th["top10_share_pct"] else "within",
                          threshold=th["top10_share_pct"]))
    # AFM07 chattering
    tags = sorted(chatter_by_tag)
    detail = ", ".join(f"{t} ({chatter_by_tag[t]} episodes)" for t in tags)
    ms.append(_metric("AFM07", "chattering tags", len(tags), str(len(tags)), "",
                      "exceeds" if tags else "within", detail=detail, threshold=0,
                      data={"tags": chatter_by_tag}))
    # AFM08 stale alarms
    per_day, stale_tags = standing.stale(cs.intervals, win, th)
    worst = max(per_day.values()) if per_day else 0
    ms.append(_metric("AFM08", "stale alarms (max/day)", worst, str(worst),
                      f"guidance <= {_g(th['stale_max'])}",
                      "exceeds" if worst > th["stale_max"] else "within",
                      threshold=th["stale_max"],
                      data={"per_day": per_day, "tags": stale_tags}))
    # AFM09 standing alarms
    snaps = standing.hourly(cs.intervals, win)
    if snaps:
        top, mean = max(snaps), sum(snaps) / len(snaps)
        ms.append(_metric("AFM09", "standing alarms (max)", top, str(top),
                          f"guidance <= {_g(th['standing_max'])}",
                          "exceeds" if top > th["standing_max"] else "within",
                          detail=f"mean {mean:.1f}", threshold=th["standing_max"],
                          data={"max": top, "mean": mean, "snapshots": len(snaps)}))
    else:
        ms.append(na("AFM09", "standing alarms (max)"))
    # AFM10 priority distribution
    targets, tol = th["priority_targets"], th["priority_tolerance_pct"]
    if n == 0:
        ms.append(na("AFM10", "priority mix % L/M/H"))
    else:
        mix = {p: sum(1 for a in ann if a.priority == p) * 100 / n for p in PRIORITY_ORDER}
        off = any(abs(mix[p] - targets[p]) > tol for p in PRIORITY_ORDER)
        ms.append(_metric("AFM10", "priority mix % L/M/H", mix,
                          "/".join(f"{mix[p]:.1f}" for p in PRIORITY_ORDER),
                          "targets " + "/".join(_g(targets[p]) for p in PRIORITY_ORDER)
                          + f" +-{_g(tol)}",
                          "exceeds" if off else "within",
                          threshold={"targets": targets, "tolerance": tol}))
    # AFM11 unacknowledged
    unacked = _unacknowledged(cs, win.end)
    ms.append(_metric("AFM11", "unacknowledged at end", unacked, str(unacked), "", "info"))
    return {"console": name, "window_hours": win.hours, "periods": win.periods,
            "annunciations": n, "metrics": ms, "episodes": episodes, "badactors": actors}


def analyze(paths, console=None, start=None, end=None, th=None):
    """Read logs and compute results for each console."""
    th = th or thresholds.load()
    events, findings = logio.read_logs(paths)
    out = {"findings": findings, "window": None, "results": [], "thresholds": th}
    if not events:
        return out
    zone = events[0].ts.tzinfo
    midnight = lambda t: t.replace(hour=0, minute=0, second=0, microsecond=0)  # noqa: E731
    fix = lambda t: t.replace(tzinfo=zone) if t.tzinfo is None else t.astimezone(zone)  # noqa: E731
    w_start = fix(start) if start else midnight(events[0].ts)
    w_end = fix(end) if end else midnight(events[-1].ts) + timedelta(days=1)
    if w_end <= w_start:
        raise ValueError("window end must be after window start")
    win = Window(w_start, w_end, th["period_minutes"])
    consoles, state_findings = state.run(events)
    findings.insert(0, logio.Finding("ALG004", "info", None, None,
                                     "tag state at log start is unknown; assumed inactive at "
                                     + events[0].ts.isoformat(timespec="milliseconds")))
    findings.extend(state_findings)
    names = sorted(consoles)
    if console is not None:
        if console not in consoles:
            raise ValueError(f"console '{console}' not found in the logs")
        names = [console]
    out["window"] = win
    out["results"] = [compute_console(c, consoles[c], win, th) for c in names]
    return out
