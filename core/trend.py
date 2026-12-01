"""
Week-by-week attendance trend for the student's chart. Plain Python (no Django), so it is easy to test.

weekly_trend()  -> one row per week: that week's % and the running % since the term started
build_chart()   -> turns those rows into the coordinates of an SVG line chart (all numbers are
                   already formatted as text, so the template only has to print them)
"""
import math
from datetime import timedelta

from .attendance import level_for, summarize


def weekly_trend(records, start, until, policy):
    """
    records = (date, status) pairs of ONE student. Weeks run Monday to Sunday.
    Returns rows: week_start, classes (running total), week_pct (None = no classes that week), run_pct.
    """
    if until < start:
        return []

    by_week = {}                                           # Monday -> {"Present": n, "Late": n, "Absent": n}
    for day, status in records:
        monday = day - timedelta(days=day.weekday())
        counts = by_week.setdefault(monday, {"Present": 0, "Late": 0, "Absent": 0})
        if status in counts:
            counts[status] += 1

    rows = []
    running = {"Present": 0, "Late": 0, "Absent": 0}
    monday = start - timedelta(days=start.weekday())
    while monday <= until:
        counts = by_week.get(monday, {"Present": 0, "Late": 0, "Absent": 0})
        for key in running:
            running[key] += counts[key]
        week = summarize(counts["Present"], counts["Late"], counts["Absent"], policy)
        total = summarize(running["Present"], running["Late"], running["Absent"], policy)
        rows.append({"week_start": monday, "classes": total["total"],
                     "week_pct": week["pct"], "run_pct": total["pct"]})
        monday += timedelta(days=7)
    return rows


def _f(number):
    return f"{number:.1f}"                                  # always a dot, whatever the language settings


def build_chart(rows, policy, width=760, height=320):
    """-> dict for the SVG, or None when there is nothing to draw yet."""
    values = [v for r in rows for v in (r["week_pct"], r["run_pct"]) if v is not None]
    if not values:
        return None

    left, right, top, bottom = 52, 24, 20, 48
    plot_w, plot_h = width - left - right, height - top - bottom

    # the vertical axis starts at a round number below the lowest value (and below the critical line)
    low = max(0, int((min(values + [policy.critical]) - 5) // 10 * 10))
    span = 100 - low

    def y(p):
        return top + (100 - p) / span * plot_h

    count = len(rows)

    def x(i):
        return left + (plot_w * i / (count - 1) if count > 1 else plot_w / 2)

    grid = [{"y": _f(y(v)), "label": f"{v}%"} for v in range(low, 101, 10)]

    step = math.ceil(count / 8)                              # at most about 8 date labels
    xlabels = [{"x": _f(x(i)), "label": f"{r['week_start'].day} {r['week_start']:%b}"}
               for i, r in enumerate(rows) if i % step == 0]

    points, run_pts, week_pts = [], [], []
    for i, r in enumerate(rows):
        point = {"x": _f(x(i)), "run_y": None, "week_y": None,
                 "tip": f"Week of {r['week_start'].day} {r['week_start']:%b}: "}
        if r["week_pct"] is not None:
            point["week_y"] = _f(y(r["week_pct"]))
            week_pts.append(f"{_f(x(i))},{_f(y(r['week_pct']))}")
            point["tip"] += f"{r['week_pct']}% that week, "
        else:
            point["tip"] += "no classes that week, "
        if r["run_pct"] is not None:
            point["run_y"] = _f(y(r["run_pct"]))
            run_pts.append(f"{_f(x(i))},{_f(y(r['run_pct']))}")
            point["tip"] += f"{r['run_pct']}% overall so far"
        else:
            point["tip"] += "nothing recorded yet"
        points.append(point)

    run_values = [r["run_pct"] for r in rows if r["run_pct"] is not None]
    first, last = run_values[0], run_values[-1]
    change = round(last - first, 1)
    return {
        "width": width, "height": height,
        "left": left, "right_x": width - right, "base_y": _f(top + plot_h), "label_x": left - 10,
        "grid": grid, "xlabels": xlabels, "points": points,
        "run_points": " ".join(run_pts), "week_points": " ".join(week_pts),
        "warn_y": _f(y(policy.warning)), "crit_y": _f(y(policy.critical)),
        "first": first, "last": last, "change": change, "change_abs": abs(change),
        "level": level_for(last, policy), "weeks": count,
    }
