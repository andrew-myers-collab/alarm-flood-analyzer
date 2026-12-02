"""Chattering: many annunciations of one tag in a short window."""
from datetime import timedelta


def episodes(times, count, window_s):
    """Return merged chatter windows (start, end) for one tag.

    `times` is sorted. A window starts at an annunciation and holds
    at least `count` annunciations within `window_s` seconds.
    """
    span = timedelta(seconds=window_s)
    merged = []
    for i in range(len(times) - count + 1):
        if times[i + count - 1] - times[i] <= span:
            start, end = times[i], times[i] + span
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
    return merged
