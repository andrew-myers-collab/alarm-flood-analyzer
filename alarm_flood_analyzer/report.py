"""Render results as text, CSV, or JSON."""
import csv
import io
import json
from datetime import datetime

NOTE = ("Metrics follow the style of public alarm management guidance. "
        "This is not a conformance assessment.")


def _default(obj):
    if isinstance(obj, datetime):
        return obj.isoformat(timespec="milliseconds")
    raise TypeError(f"cannot serialize {type(obj).__name__}")


def _json(obj):
    return json.dumps(obj, indent=2, default=_default)


def _csv(header, rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buf.getvalue().rstrip("\n")


def status_text(m):
    if m["status"] == "within":
        return "within guidance" + (" (manageable)" if m.get("band") == "manageable" else "")
    if m["status"] == "exceeds":
        return "exceeds guidance"
    return "" if m["status"] == "info" else m["status"]


def _span(e):
    start, end = e["start"], e["end"]
    end_fmt = "%H:%M" if start.date() == end.date() else "%Y-%m-%d %H:%M"
    return f"{start:%Y-%m-%d %H:%M}-{end:{end_fmt}}"


def _finding_lines(findings):
    lines = []
    for f in findings:
        where = f"{f.file}:{f.line} " if f.file else ""
        lines.append(f"{f.code} {f.severity:<7} {where}{f.message}")
    return lines


def _counts(findings):
    n = {s: sum(1 for f in findings if f.severity == s) for s in ("error", "warning", "info")}
    return f"{n['error']} errors, {n['warning']} warnings, {n['info']} info"


def _window_text(r):
    hours = r["window_hours"]
    return f"{hours / 24:.1f} days" if hours >= 24 else f"{hours:.1f} hours"


def report(a, fmt):
    if fmt == "json":
        consoles = []
        for r in a["results"]:
            metrics = {m["id"]: {k: m[k] for k in
                                 ("name", "value", "threshold", "status", "band", "detail", "data")}
                       for m in r["metrics"]}
            consoles.append({"console": r["console"], "window_hours": r["window_hours"],
                             "periods": r["periods"], "annunciations": r["annunciations"],
                             "metrics": metrics})
        win = a["window"]
        return _json({
            "note": NOTE, "thresholds": a["thresholds"],
            "window": None if win is None else {"start": win.start, "end": win.end},
            "consoles": consoles,
            "findings": [f._asdict() for f in a["findings"]]})
    if fmt == "csv":
        rows = [(r["console"], m["id"], m["name"],
                 "" if m["value"] is None or isinstance(m["value"], dict) else m["value"],
                 m["display"], m["guidance"], m["status"], m["band"] or "", m["detail"])
                for r in a["results"] for m in r["metrics"]]
        return _csv(["console", "metric", "name", "value", "display", "guidance",
                     "status", "band", "detail"], rows)
    lines = []
    if not a["results"]:
        lines.append("no valid alarm events")
    for r in a["results"]:
        lines.append(f"console {r['console']}   window {_window_text(r)}   "
                     f"annunciations {r['annunciations']}")
        for m in r["metrics"]:
            if m["id"] == "AFM05":
                eps = r["episodes"]
                first = f"{_span(eps[0])}, {eps[0]['annunciations']} alarms" if eps else ""
                lines.append(f"{m['id']}  {m['name']:<26}{m['display']:<15}{first}".rstrip())
                lines.extend(" " * 48 + f"{_span(e)}, {e['annunciations']} alarms" for e in eps[1:])
                if len(eps) > 1:
                    lines.append(" " * 48 + f"total {m['data']['total_minutes']} min")
                continue
            text = "  ".join(x for x in (m["guidance"], m["detail"]) if x)
            status = status_text(m)
            line = f"{m['id']}  {m['name']:<26}{m['display']:<15}"
            line += f"{text:<34}{status}" if status else text
            lines.append(line.rstrip())
        lines.append("")
    lines.append(f"data findings: {_counts(a['findings'])} (run check for detail)")
    lines.append(NOTE)
    return "\n".join(lines)


def floods(a, fmt):
    eps = [e for r in a["results"] for e in r["episodes"]]
    if fmt == "json":
        return _json({"episodes": eps})
    if fmt == "csv":
        return _csv(["console", "start", "end", "minutes", "annunciations", "peak", "top_tags"],
                    [(e["console"], e["start"].isoformat(), e["end"].isoformat(), e["minutes"],
                      e["annunciations"], e["peak"],
                      ";".join(f"{t['tag']}={t['count']}" for t in e["top_tags"])) for e in eps])
    if not eps:
        return "no flood episodes"
    lines = []
    for e in eps:
        tags = ", ".join(f"{t['tag']} ({t['count']})" for t in e["top_tags"])
        lines.append(f"{e['console']}  {e['start']:%Y-%m-%d %H:%M} to {e['end']:%Y-%m-%d %H:%M}  "
                     f"{e['minutes']} min  {e['annunciations']} alarms  "
                     f"peak {e['peak']} per period  top: {tags}")
    return "\n".join(lines)


def badactors(a, fmt, top):
    if fmt == "json":
        return _json({"consoles": [{"console": r["console"],
                                    "annunciations": r["annunciations"],
                                    "tags": r["badactors"][:top]} for r in a["results"]]})
    if fmt == "csv":
        return _csv(["console", "rank", "tag", "annunciations", "pct", "cum_pct",
                     "chatter_episodes"],
                    [(r["console"], x["rank"], x["tag"], x["annunciations"], x["pct"],
                      x["cum_pct"], x["chatter_episodes"])
                     for r in a["results"] for x in r["badactors"][:top]])
    lines = []
    for r in a["results"]:
        lines.append(f"console {r['console']}   annunciations {r['annunciations']}")
        lines.append(f"{'#':>3}  {'tag':<22}{'count':>6}{'%':>8}{'cum %':>8}  chatter episodes")
        for x in r["badactors"][:top]:
            lines.append(f"{x['rank']:>3}  {x['tag']:<22}{x['annunciations']:>6}"
                         f"{x['pct']:>7.1f}%{x['cum_pct']:>7.1f}%  {x['chatter_episodes']}")
        lines.append("")
    return "\n".join(lines).rstrip() or "no valid alarm events"


def check(a, fmt):
    if fmt == "json":
        return _json({"findings": [f._asdict() for f in a["findings"]]})
    if fmt == "csv":
        return _csv(["code", "severity", "file", "line", "message"],
                    [(f.code, f.severity, f.file or "", f.line or "", f.message)
                     for f in a["findings"]])
    return "\n".join(_finding_lines(a["findings"]) + [f"data findings: {_counts(a['findings'])}"])
