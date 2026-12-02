"""Write synthetic alarm logs to samples/. All data is fake. Seed 2026."""
import csv
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ = timezone(timedelta(hours=-6))
START = datetime(2026, 11, 2, tzinfo=TZ)
END = datetime(2026, 11, 9, tzinfo=TZ)
MIN, SEC = timedelta(minutes=1), timedelta(seconds=1)
HEADER = ["timestamp", "console", "tag", "priority", "event", "message"]
TAGS = [f"DEMO-{kind}-{400 + 10 * i + j}.{'HI' if (i + j) % 2 else 'LO'}"
        for j, kind in enumerate(["TT", "AT", "XV", "PDT", "SW", "VT"])
        for i in range(10)]
# Quiet spans with no background events, so the planted numbers are exact.
BLACKOUT = {
    "AREA-1": (datetime(2026, 11, 4, 9, 50, tzinfo=TZ), datetime(2026, 11, 4, 10, 50, tzinfo=TZ)),
    "AREA-2": (datetime(2026, 11, 6, 13, 0, tzinfo=TZ), datetime(2026, 11, 6, 15, 0, tzinfo=TZ)),
}


def at(day, hour, minute, second=0):
    return datetime(2026, 11, day, hour, minute, second, tzinfo=TZ)


def background(rng, console, rows):
    """Add about 3 annunciations per hour. No flood and no chatter by design."""
    quiet_start, quiet_end = BLACKOUT[console]
    busy, last_act = {}, {}
    for p in range(1008):
        period = START + p * 10 * MIN
        count = rng.choices([0, 1, 2, 3, 4], weights=[60, 32, 7, 1, 0])[0]
        times = sorted(period + timedelta(milliseconds=rng.randrange(600000))
                       for _ in range(count))
        for t in times:
            if quiet_start - MIN <= t < quiet_end or t + 21 * MIN >= END:
                continue
            free = [g for g in TAGS if busy.get(g, START) < t
                    and t - last_act.get(g, START - 10 * MIN) >= 10 * MIN]
            if not free:
                continue
            tag = rng.choice(free)
            prio = rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[80, 15, 5])[0]
            rtn = t + rng.randrange(60, 1201) * SEC
            if t < quiet_start and rtn >= quiet_start:
                rtn = quiet_start - SEC
            busy[tag], last_act[tag] = rtn, t
            rows.append((t, console, tag, prio, "ACT", f"Synthetic alarm {tag}"))
            rows.append((rtn, console, tag, prio, "RTN", "Returned to normal"))
            if rng.random() < 0.9:
                ack = t + rng.randrange(5, 300) * SEC
                if not quiet_start <= ack < quiet_end:
                    rows.append((ack, console, tag, prio, "ACK", "Acknowledged"))


def flood(rng, rows):
    """AREA-1: 25, 20, 7 and 2 annunciations in four periods from 10:00."""
    n = 0
    for p, count in enumerate([25, 20, 7, 2]):
        start = at(4, 10, 10 * p)
        for k in range(count):
            n += 1
            tag, t = f"DEMO-FL-{n:03d}.HI", start + (1 + k * 600 // count) * SEC
            prio = rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[80, 15, 5])[0]
            rows.append((t, "AREA-1", tag, prio, "ACT", "Synthetic flood alarm"))
            rows.append((t + 90 * SEC, "AREA-1", tag, prio, "RTN", "Returned to normal"))


def chatter(rows):
    """AREA-1: four ACT/RTN pairs within 40 s, on three different days."""
    for t0 in (at(3, 14, 3), at(5, 3, 21, 10), at(7, 21, 44, 30)):
        for k in range(4):
            rows.append((t0 + 10 * k * SEC, "AREA-1", "DEMO-PT-101.HI", "HIGH", "ACT",
                         "Reactor pressure high"))
            rows.append((t0 + (10 * k + 5) * SEC, "AREA-1", "DEMO-PT-101.HI", "HIGH", "RTN",
                         "Returned to normal"))


def planted(rows):
    rows.append((at(2, 8, 0), "AREA-1", "DEMO-LS-205.LO", "MEDIUM", "ACT", "Tank level low"))
    for i in range(12):  # 12 tags active together at 14:00 on AREA-2
        tag = f"DEMO-SD-{500 + i}.HI"
        rows.append((at(6, 13, 30) + 2 * i * MIN, "AREA-2", tag, "MEDIUM", "ACT",
                     "Synthetic standing alarm"))
        rows.append((at(6, 14, 20) + 150 * i * SEC, "AREA-2", tag, "MEDIUM", "RTN",
                     "Returned to normal"))
    for k in range(300):  # one bad actor on AREA-2
        t = at(2, 0, 5) + 33 * k * MIN
        rows.append((t, "AREA-2", "DEMO-FT-310.LO", "HIGH", "ACT", "Flow low"))
        rows.append((t + MIN, "AREA-2", "DEMO-FT-310.LO", "HIGH", "RTN", "Returned to normal"))


def fmt(row):
    return [row[0].isoformat(timespec="milliseconds"), *row[1:]]


def build_week():
    rng = random.Random(2026)
    rows = []
    background(rng, "AREA-1", rows)
    background(rng, "AREA-2", rows)
    flood(rng, rows)
    chatter(rows)
    planted(rows)
    rows.sort(key=lambda r: r[0])
    return [fmt(r) for r in rows]


def build_defects():
    d = "2026-11-03T08:{:02d}:00.000-06:00"
    return [
        [d.format(0), "AREA-1", "DEMO-TT-401.HI", "MEDIUM", "ACT", "Synthetic alarm"],
        [d.format(5), "AREA-1", "DEMO-TT-401.HI", "MEDIUM", "RTN", "Returned to normal"],
        ["not-a-time", "AREA-1", "DEMO-TT-402.HI", "LOW", "ACT", "Bad timestamp"],
        [d.format(10), "AREA-1", "DEMO-AT-402.LO", "LOW", "ACT", "Synthetic alarm"],
        [d.format(11), "AREA-1", "DEMO-AT-402.LO", "LOW", "ACT", "Double ACT"],
        [d.format(20), "AREA-1", "DEMO-AT-402.LO", "LOW", "RTN", "Returned to normal"],
        [d.format(30), "AREA-1", "DEMO-XV-403.HI", "HIGH", "RTN", "Orphan RTN"],
    ]


def write(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(HEADER)
        writer.writerows(rows)


def main(outdir=None):
    out = Path(outdir) if outdir else Path(__file__).resolve().parent.parent / "samples"
    out.mkdir(parents=True, exist_ok=True)
    write(out / "week.csv", build_week())
    write(out / "defects.csv", build_defects())
    print(f"wrote {out / 'week.csv'} and {out / 'defects.csv'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
