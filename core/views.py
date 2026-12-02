import csv
from datetime import date, datetime

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.db.models import Max, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .attendance import combine, summarize
from .forms import (ClassForm, IssueForm, SignupForm, TermSettingsForm, TimetableUploadForm)
from .models import (STATUS_CHOICES, AttendanceRecord, Issue, IssueType, SchoolSettings, Subject, Teacher,
                     TimetableEntry)
from .roles import ADMIN, STUDENT, TEACHER, get_role, role_required, students_queryset, teacher_of
from .services import (build_timetable, count_records, flagged, get_term, load_entries, next_class, records_in,
                       replace_timetable, student_rows, todays_classes)
from .timetable import CSV_HEADER, DAY_NAMES
from .trend import build_chart, weekly_trend

STATUSES = [value for value, _ in STATUS_CHOICES]


# =====================================================================
#  SIGNUP  (login / logout use Django's built-in views, see core/urls.py)
# =====================================================================
def signup(request):
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            user = form.save()                                          # create the account
            if form.cleaned_data["role"] == "teacher":
                teacher = form.cleaned_data["teacher"]
                # link the account to the staff-list row, but only if nobody else has taken it meanwhile
                taken = Teacher.objects.filter(pk=teacher.pk, user__isnull=True).update(user=user) == 0
                if taken:
                    user.delete()
                    form.add_error("teacher", "That name has just been taken. Please choose another.")
                    return render(request, "registration/signup.html", {"form": form})
                user.first_name = teacher.name                          # teachers are shown by their staff-list name
                user.save()
            login(request, user)                                        # log them in straight away
            messages.success(request, f"Welcome, {user.get_full_name() or user.username}!")
            return redirect("home")
    else:
        form = SignupForm()
    return render(request, "registration/signup.html", {"form": form})


# =====================================================================
#  HOME  (one address, a different page for each kind of visitor)
# =====================================================================
def home(request):
    current = get_role(request.user)
    if current == STUDENT:
        return _student_home(request)
    if current == TEACHER:
        return _teacher_home(request)
    if current == ADMIN:
        return _admin_home(request)
    return render(request, "home_public.html")


def _student_home(request):
    school, terms, term = get_term(request)
    subjects = list(Subject.objects.select_related("teacher"))
    counts = count_records(records_in(term).filter(student=request.user))      # only THIS student's records
    rows, overall = student_rows(counts, request.user.id, subjects, school.policy)
    context = {
        "term": term, "policy": school.policy, "overall": overall, "flagged": flagged(rows),
        "todays_classes": todays_classes(load_entries()),
    }
    return render(request, "home_student.html", context)


def _teacher_home(request):
    teacher = teacher_of(request.user)
    school, terms, term = get_term(request)
    students, subject_rows, attention, _ = _teacher_overview(teacher, school, term)
    mine = [e for e in load_entries() if e.subject.teacher_id == teacher.id]
    context = {
        "teacher": teacher, "term": term, "policy": school.policy,
        "subject_count": len(subject_rows), "student_count": len(students),
        "attention_count": len({row["student"].id for row in attention}),
        "todays_classes": todays_classes(mine),
        "next_class": next_class(mine),
        "class_count": len(mine),                                  # this teacher's classes in the whole week
        "total_classes": TimetableEntry.objects.count(),           # classes in the whole school timetable
        **build_timetable(mine),                                   # the weekly grid of THEIR classes only
    }
    return render(request, "home_teacher.html", context)


def _admin_home(request):
    school, terms, term = get_term(request)
    students = list(students_queryset())
    subjects = list(Subject.objects.select_related("teacher"))
    counts = count_records(records_in(term))
    overview = []
    for student in students:
        rows, overall = student_rows(counts, student.id, subjects, school.policy)
        overview.append({"student": student, "flagged": len(flagged(rows)), **overall})
    at_risk = sorted((o for o in overview if o["level"] in ("warning", "critical")), key=lambda o: o["pct"])
    context = {
        "term": term, "policy": school.policy, "subjects": subjects, "at_risk": at_risk,
        "student_count": len(students), "teacher_count": Teacher.objects.count(),
        "subject_count": len(subjects), "issue_count": Issue.objects.count(),
    }
    return render(request, "home_admin.html", context)


# =====================================================================
#  ATTENDANCE  (students and teachers each get their own version)
# =====================================================================
@role_required(STUDENT, TEACHER)
def attendance(request):
    if get_role(request.user) == TEACHER:
        return _teacher_attendance(request)
    return _student_attendance(request)


def _student_attendance(request):
    school, terms, term = get_term(request)
    subjects = list(Subject.objects.select_related("teacher"))
    term_records = records_in(term).filter(student=request.user)                # only THIS student's records
    counts = count_records(term_records)
    rows, overall = student_rows(counts, request.user.id, subjects, school.policy)

    # TREND: one point per week of the term, from this student's (date, status) pairs
    weeks = weekly_trend(term_records.values_list("date", "status"), term["start"],
                         min(term["end"], date.today()), school.policy)
    context = {
        "term": term, "terms": terms, "policy": school.policy,
        "subject_rows": rows, "overall": overall, "flagged": flagged(rows),
        "chart": build_chart(weeks, school.policy),
        **build_timetable(load_entries()),
    }
    return render(request, "attendance_student.html", context)


def _teacher_overview(teacher, school, term):
    """-> (students, one row per subject of this teacher, students nearing / below the cutoff)."""
    policy = school.policy
    subjects = list(teacher.subjects.all())
    students = list(students_queryset())
    counts = count_records(records_in(term).filter(subject__in=subjects))

    subject_rows, attention, every_row = [], [], []
    for subject in subjects:
        summaries = []
        for student in students:
            c = counts[(student.id, subject.id)]
            summary = summarize(c["Present"], c["Late"], c["Absent"], policy)
            summaries.append(summary)
            every_row.append({"student": student, "subject": subject, **summary})
            if summary["level"] in ("warning", "critical"):
                attention.append({"student": student, "subject": subject, **summary})

        # "How many students attended the last class?"
        last_date = AttendanceRecord.objects.filter(subject=subject).aggregate(day=Max("date"))["day"]
        last_total = last_attended = 0
        if last_date:
            that_day = AttendanceRecord.objects.filter(subject=subject, date=last_date)
            last_total = that_day.count()
            last_attended = that_day.exclude(status="Absent").count()        # Present + Late

        subject_rows.append({
            "subject": subject, "last_date": last_date,
            "last_attended": last_attended, "last_total": last_total,
            "flagged": sum(1 for s in summaries if s["level"] in ("warning", "critical")),
            **combine(summaries, policy),
        })
    attention.sort(key=lambda row: row["pct"])
    return students, subject_rows, attention, every_row


def _search_rows(every_row, q, level):
    """Narrow the student rows by name text and/or attendance level. Shared by the page and the live search."""
    found = every_row
    if q:
        needle = q.lower()
        found = [r for r in found if needle in (r["student"].get_full_name() or r["student"].username).lower()
                 or needle in r["student"].username.lower()]
    if level in ("good", "warning", "critical", "none"):
        found = [r for r in found if r["level"] == level]
    return sorted(found, key=lambda r: (r["pct"] is None, r["pct"] or 0))


def _teacher_attendance(request):
    teacher = teacher_of(request.user)
    school, terms, term = get_term(request)
    students, subject_rows, attention, every_row = _teacher_overview(teacher, school, term)

    # SEARCH: find a student by name and/or by attendance level (the "WHERE" conditions of the lookup)
    q = request.GET.get("q", "").strip()
    level = request.GET.get("level", "")
    found = _search_rows(every_row, q, level)

    context = {
        "teacher": teacher, "term": term, "terms": terms, "policy": school.policy, "school": school,
        "term_form": TermSettingsForm(instance=school),
        "student_count": len(students), "subject_rows": subject_rows, "attention": attention,
        "found": found, "q": q, "level": level,
    }
    return render(request, "attendance_teacher.html", context)


@role_required(TEACHER)
def find_students(request):
    """
    ASYNCHRONOUS feature: the "Find a student" box calls this with fetch() while the teacher types.
    It returns JSON (not a page), so the table updates without reloading the page.
    Same search rules as the normal page, so the two always agree.
    """
    teacher = teacher_of(request.user)
    school, terms, term = get_term(request)
    _, _, _, every_row = _teacher_overview(teacher, school, term)
    found = _search_rows(every_row, request.GET.get("q", "").strip(), request.GET.get("level", ""))
    results = [{
        "student": r["student"].get_full_name() or r["student"].username,
        "subject": r["subject"].name,
        "present": r["present"], "late": r["late"], "absent": r["absent"],
        "pct": round(r["pct"], 1) if r["pct"] is not None else None,
        "level": r["level"], "label": r["label"],
    } for r in found]
    return JsonResponse({"count": len(results), "results": results})


@role_required(TEACHER)
def update_term(request):
    """Teachers choose semester / trimester (the options come from the TermSystem table)."""
    if request.method == "POST":
        form = TermSettingsForm(request.POST, instance=SchoolSettings.load())
        if form.is_valid():
            school = form.save()
            messages.success(request, f"Term system set to {school.term_name} ({school.term_months} months), "
                                      f"starting {school.term_start_date:%d %b %Y}.")
        else:
            messages.error(request, "Please choose a term system and a valid start date.")
    return redirect("attendance")


def _parse_date(text, fallback):
    """'2026-11-24' -> date. Bad text or a future date -> today."""
    try:
        chosen = datetime.strptime(text or "", "%Y-%m-%d").date()
    except ValueError:
        return fallback
    return min(chosen, fallback)


@role_required(TEACHER)
def mark_attendance(request, subject_id):
    teacher = teacher_of(request.user)
    subject = get_object_or_404(Subject, id=subject_id)
    if subject.teacher_id != teacher.id:                         # a teacher can only mark their OWN subjects
        return render(request, "access_denied.html", status=403)

    today = date.today()
    students = list(students_queryset())

    if request.method == "POST":
        day = _parse_date(request.POST.get("date"), today)
        saved = 0
        for student in students:
            status = request.POST.get(f"status_{student.id}")
            if status in STATUSES:
                AttendanceRecord.objects.update_or_create(
                    student=student, subject=subject, date=day,
                    defaults={"status": status, "marked_by": teacher},
                )
                saved += 1
        messages.success(request, f"Attendance saved for {subject.name} on {day:%d %b %Y} ({saved} students).")
        return redirect(f"{reverse('mark_attendance', args=[subject.id])}?date={day:%Y-%m-%d}")

    day = _parse_date(request.GET.get("date"), today)
    school, terms, term = get_term(request)
    existing = {r.student_id: r.status for r in AttendanceRecord.objects.filter(subject=subject, date=day)}
    counts = count_records(records_in(term).filter(subject=subject))
    rows = []
    for student in students:
        c = counts[(student.id, subject.id)]
        rows.append({
            "student": student,
            "current": existing.get(student.id, "Present"),          # Present is pre-selected (quickest for teachers)
            "term": summarize(c["Present"], c["Late"], c["Absent"], school.policy),
        })
    context = {
        "subject": subject, "day": day, "today": today, "rows": rows, "already_marked": bool(existing),
        "term": term, "statuses": STATUSES,
    }
    return render(request, "mark_attendance.html", context)


@role_required(TEACHER)
def clear_attendance_day(request, subject_id):
    """Delete the attendance records of ONE subject on ONE day (e.g. marked on the wrong date)."""
    teacher = teacher_of(request.user)
    subject = get_object_or_404(Subject, id=subject_id)
    if subject.teacher_id != teacher.id:
        return render(request, "access_denied.html", status=403)
    day = _parse_date(request.POST.get("date"), date.today())
    if request.method == "POST":
        deleted, _ = AttendanceRecord.objects.filter(subject=subject, date=day).delete()
        messages.success(request, f"Deleted {deleted} attendance record(s) for {subject.name} on {day:%d %b %Y}.")
    return redirect(f"{reverse('mark_attendance', args=[subject.id])}?date={day:%Y-%m-%d}")


# =====================================================================
#  REPORT AN ISSUE (students + teachers write) / ISSUES (admin reads)
# =====================================================================
@role_required(STUDENT, TEACHER, ADMIN)
def report_issue(request):
    if get_role(request.user) == ADMIN:                          # admins only READ issues
        return redirect("issues")

    if request.method == "POST":
        form = IssueForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            already_sent = Issue.objects.filter(author=request.user, category=data["category"],
                                                date_concerned=data["date_concerned"], details=data["details"]).exists()
            if already_sent:                                           # duplicate entry: refuse it
                form.add_error(None, "You have already sent exactly this request.")
            else:
                issue = form.save(commit=False)
                issue.author = request.user
                issue.save()
                messages.success(request, "Thank you! Your request has been sent to the admin.")
                return redirect("report_issue")
    else:
        form = IssueForm(initial={"date_concerned": date.today()})

    context = {
        "form": form,
        "my_issues": Issue.objects.filter(author=request.user).select_related("category")[:5],   # only their own
        "has_types": IssueType.objects.exists(),
    }
    return render(request, "report_issue.html", context)


@role_required(ADMIN)
def issues(request):
    # SEARCH + FILTER: every condition becomes part of the SQL WHERE clause
    all_issues = Issue.objects.select_related("author", "category")
    chosen = request.GET.get("category", "")
    q = request.GET.get("q", "").strip()
    if chosen.isdigit():
        all_issues = all_issues.filter(category_id=int(chosen))
    if q:
        all_issues = all_issues.filter(
            Q(details__icontains=q) | Q(author__first_name__icontains=q) | Q(author__username__icontains=q)
        )
    teacher_users = set(Teacher.objects.exclude(user=None).values_list("user_id", flat=True))
    rows = [{"issue": i, "from_teacher": i.author_id in teacher_users} for i in all_issues]
    context = {"rows": rows, "types": IssueType.objects.all(), "chosen": chosen, "q": q}
    return render(request, "issues.html", context)


# =====================================================================
#  TIMETABLE  (admin: view / add / edit / delete / upload.  teachers: upload only)
# =====================================================================
@role_required(ADMIN)
def timetable(request):
    entries = load_entries()                                      # the grid always shows everything

    # SEARCH: the "Manage classes" table can be narrowed by day and/or subject (SQL WHERE)
    day, subject_id = request.GET.get("day", ""), request.GET.get("subject", "")
    found = TimetableEntry.objects.select_related("subject__teacher")
    if day.isdigit():
        found = found.filter(day=int(day))
    if subject_id.isdigit():
        found = found.filter(subject_id=int(subject_id))

    context = {
        **build_timetable(entries),
        "entries": found, "total_entries": len(entries),
        "day_choices": list(enumerate(DAY_NAMES)), "subject_choices": Subject.objects.all(),
        "chosen_day": day, "chosen_subject": subject_id,
    }
    return render(request, "timetable_admin.html", context)


def _class_form(request, entry):
    form = ClassForm(request.POST or None, instance=entry)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Class saved.")
        return redirect("timetable")
    return render(request, "class_form.html", {"form": form, "entry": entry})


@role_required(ADMIN)
def add_class(request):                                          # Create
    return _class_form(request, None)


@role_required(ADMIN)
def edit_class(request, entry_id):                               # Update
    return _class_form(request, get_object_or_404(TimetableEntry, id=entry_id))


@role_required(ADMIN)
def delete_class(request, entry_id):                             # Delete
    entry = get_object_or_404(TimetableEntry, id=entry_id)
    if request.method == "POST":
        entry.delete()
        messages.success(request, "Class deleted.")
    return redirect("timetable")


@role_required(ADMIN, TEACHER)
def upload_timetable(request):
    back = "timetable" if get_role(request.user) == ADMIN else "home"
    if request.method == "POST":
        form = TimetableUploadForm(request.POST, request.FILES)
        if form.is_valid():
            count = replace_timetable(form.rows)                 # all-or-nothing: never a half timetable
            messages.success(request, f"Timetable uploaded: {count} classes.")
        else:
            for error in form.errors.get("file", []):
                messages.error(request, error)
    return redirect(back)


@role_required(ADMIN)
def clear_timetable(request):
    if request.method == "POST":
        TimetableEntry.objects.all().delete()
        messages.success(request, "Timetable cleared.")
    return redirect("timetable")


@role_required(ADMIN)
def download_timetable(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="timetable.csv"'    # make the browser save it
    writer = csv.writer(response)
    writer.writerow(CSV_HEADER)
    for e in TimetableEntry.objects.select_related("subject__teacher"):
        teacher = e.subject.teacher.name if e.subject.teacher else ""
        writer.writerow([e.get_day_display(), f"{e.start_time:%H:%M}", f"{e.end_time:%H:%M}", e.subject.name, e.room, teacher])
    return response


@role_required(ADMIN, TEACHER)
def sample_timetable(request):
    path = settings.BASE_DIR / "sample_data" / "timetable_sample.csv"        # the example lives in a file, not in the code
    if not path.exists():
        raise Http404("Sample file not found.")
    return FileResponse(open(path, "rb"), as_attachment=True, filename="timetable_sample.csv")


# =====================================================================
#  COOKIE: THEME
# =====================================================================
def toggle_theme(request):
    # request.COOKIES holds the cookies the browser sent us
    current = request.COOKIES.get("theme", "light")
    new_theme = "dark" if current == "light" else "light"

    response = redirect(request.META.get("HTTP_REFERER", reverse("home")))   # go back where we were
    # set_cookie asks the browser to store it (max_age = seconds it lives: 30 days)
    response.set_cookie("theme", new_theme, max_age=60 * 60 * 24 * 30)
    return response
