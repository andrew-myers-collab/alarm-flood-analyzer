"""Flood episodes from fixed-period annunciation counts."""
from collections import Counter
from datetime import timedelta


def top_tags(annuns, n=3):
    """Return the n most frequent tags as [{"tag", "count"}]. Ties go by tag name."""
    counts = Counter(a.tag for a in annuns)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return [{"tag": tag, "count": count} for tag, count in ranked]


def find(counts, p0, pm, th, annuns):
    """Return flood episodes.

    An episode starts at a period with count >= flood_start. It ends at the
    end of the first later period with count < flood_end.
    """
    step = timedelta(minutes=pm)
    episodes, i, n = [], 0, len(counts)
    while i < n:
        if counts[i] < th["flood_start"]:
            i += 1
            continue
        j = i + 1
        while j < n and counts[j] >= th["flood_end"]:
            j += 1
        last = min(j, n - 1)  # the closing period belongs to the episode
        start, end = p0 + i * step, p0 + (last + 1) * step
        inside = [a for a in annuns if start <= a.ts < end]
        episodes.append({
            "start": start, "end": end,
            "minutes": (last - i + 1) * pm,
            "annunciations": len(inside),
            "peak": max(counts[i:last + 1]),
            "top_tags": top_tags(inside),
        })
        i = last + 1
    return episodes
