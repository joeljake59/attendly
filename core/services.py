"""
The "work" that several pages share: reading from the database and turning it into numbers / tables.
Keeping it here means views.py stays short and, if the database changes later, this is the only
file that needs to know how the data is read.
"""
from collections import defaultdict
from datetime import date, datetime

from django.db import transaction
from django.db.models import Count

from .attendance import combine, summarize
from .models import AttendanceRecord, SchoolSettings, Subject, Teacher, TimetableEntry
from .terms import available_terms
from .timetable import DAY_NAMES

PALETTE_SIZE = 8     # number of subject colours in styles.css (.subj-0 ... .subj-7)


# ---------------- TERMS ----------------
def get_term(request):
    """-> (settings row, list of terms, the chosen term). The term comes from ?term=<number>."""
    school = SchoolSettings.load()
    terms = available_terms(school.term_start_date, school.term_months, date.today(), school.term_name)
    try:
        wanted = int(request.GET.get("term", terms[-1]["index"]))
    except ValueError:
        wanted = terms[-1]["index"]
    term = next((t for t in terms if t["index"] == wanted), terms[-1])
    return school, terms, term


def records_in(term):
    return AttendanceRecord.objects.filter(date__gte=term["start"], date__lte=term["end"])


# ---------------- ATTENDANCE NUMBERS ----------------
def count_records(records):
    """-> {(student_id, subject_id): {"Present": n, "Late": n, "Absent": n}}"""
    counts = defaultdict(lambda: {"Present": 0, "Late": 0, "Absent": 0})
    rows = records.order_by().values("student_id", "subject_id", "status").annotate(n=Count("id"))
    for row in rows:
        counts[(row["student_id"], row["subject_id"])][row["status"]] = row["n"]
    return counts


def student_rows(counts, student_id, subjects, policy):
    """One summary per subject for one student, plus their overall summary."""
    rows = []
    for subject in subjects:
        c = counts[(student_id, subject.id)]
        rows.append({"subject": subject, **summarize(c["Present"], c["Late"], c["Absent"], policy)})
    return rows, combine(rows, policy)


def flagged(rows):
    return [r for r in rows if r["level"] in ("warning", "critical")]


# ---------------- TIMETABLE ----------------
def decorate(entries):
    """Give every entry a colour number (same subject = same colour) and an is_now flag."""
    names = sorted({e.subject.name.lower() for e in entries})
    colors = {name: i % PALETTE_SIZE for i, name in enumerate(names)}
    now = datetime.now()
    for e in entries:
        e.color = colors[e.subject.name.lower()]
        e.is_now = e.day == now.weekday() and e.start_time <= now.time() < e.end_time
    return entries


def load_entries():
    return decorate(list(TimetableEntry.objects.select_related("subject__teacher")))


def todays_classes(entries):
    today = date.today().weekday()
    return [e for e in entries if e.day == today]


def next_class(entries, now=None):
    """
    The first class that starts after `now` (looking up to a week ahead), as {"entry", "when"}.
    `when` is "Today", "Tomorrow" or the weekday name. None if there are no classes at all.
    """
    now = now or datetime.now()
    for offset in range(0, 8):
        day = (now.weekday() + offset) % 7
        todays = sorted((e for e in entries if e.day == day), key=lambda e: e.start_time)
        if offset == 0:
            todays = [e for e in todays if e.start_time > now.time()]
        if todays:
            when = "Today" if offset == 0 else "Tomorrow" if offset == 1 else DAY_NAMES[day]
            return {"entry": todays[0], "when": when}
    return None


def build_timetable(entries):
    """Rows (time slots) x columns (days) for the table, plus a subject list for the key."""
    today = date.today().weekday()
    day_numbers = sorted({0, 1, 2, 3, 4} | {e.day for e in entries})   # Mon-Fri, plus Sat/Sun only if used
    days = [{"number": d, "name": DAY_NAMES[d], "is_today": d == today} for d in day_numbers]

    lookup = defaultdict(list)                                          # (start, end, day) -> classes
    for e in entries:
        lookup[(e.start_time, e.end_time, e.day)].append(e)
    slots = sorted({(e.start_time, e.end_time) for e in entries})
    rows = [
        {"start": s, "end": e,
         "cells": [{"entries": lookup[(s, e, d["number"])], "is_today": d["is_today"]} for d in days]}
        for s, e in slots
    ]

    summary = {}
    for e in entries:
        item = summary.setdefault(e.subject_id, {"name": e.subject.name, "color": e.color, "periods": 0})
        item["periods"] += 1
    subjects = sorted(summary.values(), key=lambda s: s["name"].lower())
    return {"days": days, "rows": rows, "subjects": subjects, "has_entries": bool(entries)}


@transaction.atomic
def replace_timetable(rows):
    """
    Replace the whole timetable with the rows of an uploaded CSV.
    New subjects are created; the CSV's teacher column is matched against the staff list.
    """
    teachers = {t.name.lower(): t for t in Teacher.objects.all()}
    subjects = {s.name.lower(): s for s in Subject.objects.all()}

    TimetableEntry.objects.all().delete()
    entries = []
    for row in rows:
        key = row["subject"].lower()
        teacher = teachers.get(row["teacher"].lower())
        subject = subjects.get(key)
        if subject is None:
            subject = Subject.objects.create(name=row["subject"], teacher=teacher)
            subjects[key] = subject
        elif subject.teacher is None and teacher:
            subject.teacher = teacher
            subject.save()
        entries.append(TimetableEntry(
            day=row["day"], start_time=row["start_time"], end_time=row["end_time"],
            subject=subject, room=row["room"],
        ))
    TimetableEntry.objects.bulk_create(entries)
    return len(entries)
