"""
Attendance maths. Plain Python (no Django), so it is easy to read and test.

NOTHING about the rules is hard-coded here: the warning %, the critical % and how much
a "Late" counts all arrive in a `policy` that is read from the database (SchoolSettings).
"""
import math
from collections import namedtuple
from fractions import Fraction

# warning / critical are percentages (e.g. 80 and 75); late_weight is how much a Late counts (1 = same as Present)
AttendancePolicy = namedtuple("AttendancePolicy", ["warning", "critical", "late_weight"])

LEVEL_LABELS = {
    "good": "Good",
    "warning": "Warning",
    "critical": "Critical",
    "none": "No classes yet",
}


def level_for(pct, policy):
    """pct -> 'good' | 'warning' | 'critical' | 'none'.  At or below a limit counts as being on it."""
    if pct is None:
        return "none"
    if pct <= policy.critical:
        return "critical"
    if pct <= policy.warning:
        return "warning"
    return "good"


def classes_can_miss(attended, total, policy):
    """How many MORE classes can be missed and still stay above the warning %?"""
    target = Fraction(policy.warning, 100)
    room = attended / target - total              # attended / (total + m) > target   =>   m < room
    return 0 if room <= 0 else math.ceil(room) - 1


def classes_to_attend(attended, total, policy):
    """How many classes in a row must be attended to get back ABOVE the warning %?"""
    target = Fraction(policy.warning, 100)
    needed = (target * total - attended) / (1 - target)   # (attended + n) / (total + n) > target   =>   n > needed
    return 0 if needed < 0 else math.floor(needed) + 1


def _tidy(number):
    """Fraction -> int when it is a whole number, otherwise a float with 1 decimal."""
    return int(number) if number.denominator == 1 else round(float(number), 1)


def summarize(present, late, absent, policy):
    """Counts -> everything a page needs to show (percentage, status, tips)."""
    total = present + late + absent
    summary = {
        "present": present, "late": late, "absent": absent, "total": total,
        "attended": 0, "pct": None, "bar": 0,
        "level": "none", "label": LEVEL_LABELS["none"],
        "can_miss": 0, "must_attend": 0,
    }
    if total == 0:
        return summary

    attended = Fraction(present) + Fraction(str(policy.late_weight)) * late
    pct = round(float(attended * 100 / total), 1)
    level = level_for(pct, policy)
    summary.update({
        "attended": _tidy(attended),
        "pct": pct,
        "bar": max(0, min(100, int(round(pct)))),
        "level": level,
        "label": LEVEL_LABELS[level],
        "can_miss": classes_can_miss(attended, total, policy),
        "must_attend": classes_to_attend(attended, total, policy),
    })
    return summary


def combine(summaries, policy):
    """Add several summaries together (e.g. all subjects -> overall)."""
    return summarize(
        sum(s["present"] for s in summaries),
        sum(s["late"] for s in summaries),
        sum(s["absent"] for s in summaries),
        policy,
    )
