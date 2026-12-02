"""Thresholds. Defaults follow the style of public alarm management guidance."""
import copy
import json

DEFAULTS = {
    "period_minutes": 10,
    "flood_start": 10,
    "flood_end": 5,
    "rate_per_hour_acceptable": 6,
    "rate_per_hour_max": 12,
    "max_per_period": 10,
    "pct_periods_in_flood": 1.0,
    "top10_share_pct": 5.0,
    "chatter_count": 3,
    "chatter_window_s": 60,
    "stale_hours": 24,
    "stale_max": 5,
    "standing_max": 10,
    "priority_targets": {"LOW": 80, "MEDIUM": 15, "HIGH": 5},
    "priority_tolerance_pct": 10,
}
INT_KEYS = {"period_minutes", "flood_start", "flood_end", "chatter_count",
            "stale_max", "standing_max"}


def _number(key, value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"threshold '{key}' must be a number >= 0")
    if key in INT_KEYS:
        if value != int(value):
            raise ValueError(f"threshold '{key}' must be a whole number")
        value = int(value)
    return value


def merge(base, data):
    """Return a copy of base with the values in data applied."""
    th = copy.deepcopy(base)
    if not isinstance(data, dict):
        raise ValueError("thresholds file must hold a JSON object")
    for key, value in data.items():
        if key not in DEFAULTS:
            raise ValueError(f"unknown threshold '{key}'")
        if key == "priority_targets":
            if not isinstance(value, dict):
                raise ValueError("'priority_targets' must be an object")
            for prio, target in value.items():
                if prio not in DEFAULTS[key]:
                    raise ValueError(f"unknown priority '{prio}' in 'priority_targets'")
                th[key][prio] = _number(prio, target)
        else:
            th[key] = _number(key, value)
    if not 1 <= th["period_minutes"] <= 1440:
        raise ValueError("'period_minutes' must be from 1 to 1440")
    if th["chatter_count"] < 2:
        raise ValueError("'chatter_count' must be 2 or more")
    return th


def load(path=None):
    """Load thresholds from a JSON file. Missing keys keep their defaults."""
    if path is None:
        return copy.deepcopy(DEFAULTS)
    try:
        with open(path, encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as err:
        raise ValueError(f"cannot read thresholds file {path}: {err}")
    return merge(DEFAULTS, data)
