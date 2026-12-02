"""
All the data of Attendly lives in these tables (so a different database can be plugged in later:
only DATABASES in settings.py has to change - the pages never talk to the database directly).

Settings / lists that used to be "typed into the code" are tables here:
    TermSystem      -> Semester = 4 months, Trimester = 3 months, ...
    SchoolSettings  -> which term system is used, when it starts, the 80% / 75% limits
    Teacher         -> the staff list (a teacher can only sign up if they are on it)
    IssueType       -> the choices on the "Report an issue" form
"""
from datetime import date

import django
from django.contrib.auth.models import User
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q

from .attendance import AttendancePolicy
from .terms import FALLBACK_MONTHS
from .timetable import DAY_NAMES

STATUS_CHOICES = [("Present", "Present"), ("Late", "Late"), ("Absent", "Absent")]


def check(condition, name, message):
    """
    A CHECK constraint: the database itself refuses a row that breaks the rule, and the
    forms show `message` instead of crashing. (Django 5.1 renamed check= to condition=.)
    """
    keyword = "condition" if django.VERSION >= (5, 1) else "check"
    return models.CheckConstraint(**{keyword: condition}, name=name, violation_error_message=message)


# ---------------- PEOPLE ----------------
class Teacher(models.Model):
    """The staff list. `user` stays empty until that teacher signs up and picks their name."""
    name = models.CharField(max_length=100, unique=True)                       # e.g. "Mr Iyer"
    user = models.OneToOneField(User, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="teacher_profile")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Subject(models.Model):
    name = models.CharField(max_length=100, unique=True)
    teacher = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="subjects")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


# ---------------- SETTINGS ----------------
class TermSystem(models.Model):
    name = models.CharField(max_length=30, unique=True)                        # "Semester"
    months = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])   # 4

    class Meta:
        ordering = ["-months", "name"]
        constraints = [check(Q(months__gte=1, months__lte=12), "termsystem_months_1_to_12",
                             "A term must be between 1 and 12 months long.")]

    def __str__(self):
        return f"{self.name} ({self.months} months)"


def default_term_start():
    return date.today().replace(day=1)


class SchoolSettings(models.Model):
    """One row only. Teachers change the term system on their Attendance page."""
    term_system = models.ForeignKey(TermSystem, null=True, blank=True, on_delete=models.SET_NULL)
    term_start_date = models.DateField(default=default_term_start)
    warning_percent = models.PositiveSmallIntegerField(default=80, validators=[MaxValueValidator(100)])
    critical_percent = models.PositiveSmallIntegerField(default=75, validators=[MaxValueValidator(100)])
    late_weight = models.FloatField(default=1.0, validators=[MinValueValidator(0), MaxValueValidator(1)],
                                    help_text="How much a Late counts: 1 = same as Present, 0.5 = half, 0 = like Absent.")

    class Meta:
        verbose_name_plural = "school settings"
        constraints = [
            check(Q(critical_percent__lt=F("warning_percent")), "settings_critical_below_warning",
                  "The critical % must be lower than the warning %."),
            check(Q(warning_percent__lte=100), "settings_warning_max_100", "The warning % cannot be above 100."),
            check(Q(late_weight__gte=0, late_weight__lte=1), "settings_late_weight_0_to_1",
                  "The Late weight must be between 0 and 1."),
        ]

    def __str__(self):
        return "School settings"

    @classmethod
    def load(cls):
        settings_row, _ = cls.objects.get_or_create(pk=1)
        if settings_row.term_system_id is None:                                # first run: use the first system in the table
            first = TermSystem.objects.first()
            if first:
                settings_row.term_system = first
                settings_row.save()
        return settings_row

    @property
    def term_months(self):
        return self.term_system.months if self.term_system else FALLBACK_MONTHS

    @property
    def term_name(self):
        return self.term_system.name if self.term_system else "Term"

    @property
    def policy(self):
        return AttendancePolicy(self.warning_percent, self.critical_percent, self.late_weight)


# ---------------- TIMETABLE ----------------
class TimetableEntry(models.Model):
    """One class in the weekly timetable, e.g. Monday 09:00-09:50 Mathematics in R101."""
    day = models.PositiveSmallIntegerField(choices=list(enumerate(DAY_NAMES)))   # 0 = Monday ... 6 = Sunday
    start_time = models.TimeField()
    end_time = models.TimeField()
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="timetable_entries")
    room = models.CharField(max_length=50, blank=True)

    class Meta:
        ordering = ["day", "start_time"]
        verbose_name_plural = "timetable entries"
        constraints = [
            models.UniqueConstraint(fields=["day", "start_time", "subject"], name="one_class_per_subject_slot",
                                    violation_error_message="This subject already has a class at that time on that day."),
            check(Q(end_time__gt=F("start_time")), "class_ends_after_start", "End time must be after the start time."),
            check(Q(day__gte=0, day__lte=6), "class_day_0_to_6", "Day must be Monday to Sunday."),
        ]

    def __str__(self):
        return f"{self.get_day_display()} {self.start_time:%H:%M} {self.subject}"


# ---------------- ATTENDANCE ----------------
class AttendanceRecord(models.Model):
    """One student, one subject, one date -> Present / Late / Absent."""
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attendance_records")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="records")
    date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    marked_by = models.ForeignKey(Teacher, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="marked_records")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["student", "subject", "date"], name="one_record_per_student_subject_day"),
            check(Q(status__in=[value for value, _ in STATUS_CHOICES]), "attendance_status_valid",
                  "Status must be Present, Late or Absent."),
        ]

    def __str__(self):
        return f"{self.student} {self.subject} {self.date} {self.status}"


# ---------------- REPORT AN ISSUE ----------------
class IssueType(models.Model):
    name = models.CharField(max_length=80, unique=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


ISSUE_STATUS_CHOICES = [("Open", "Open"), ("Resolved", "Resolved")]


class Issue(models.Model):
    """
    What students and teachers send from the "Report an issue" page.
    Admins read it, correct the attendance if needed, write a reply and mark it Resolved.
    """
    author = models.ForeignKey(User, on_delete=models.CASCADE, related_name="issues")
    category = models.ForeignKey(IssueType, on_delete=models.PROTECT)
    date_concerned = models.DateField()
    details = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=ISSUE_STATUS_CHOICES, default="Open")
    admin_response = models.TextField(blank=True)
    resolved_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="resolved_issues")
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            check(Q(status__in=[value for value, _ in ISSUE_STATUS_CHOICES]), "issue_status_valid",
                  "Status must be Open or Resolved."),
        ]

    def __str__(self):
        return f"{self.category} from {self.author}"


# ---------------- ATTENDANCE CORRECTIONS (audit log) ----------------
class AttendanceCorrection(models.Model):
    """
    One line for every change an admin makes to attendance, with the reason.
    old_status "" means the record did not exist (it was added); new_status "" means it was deleted.
    The log keeps student, subject and date itself, so it survives even when the record is deleted.
    """
    student = models.ForeignKey(User, on_delete=models.CASCADE, related_name="attendance_corrections")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="corrections")
    date = models.DateField()
    old_status = models.CharField(max_length=10, blank=True)
    new_status = models.CharField(max_length=10, blank=True)
    reason = models.TextField()
    changed_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="corrections_made")
    changed_at = models.DateTimeField(auto_now_add=True)
    issue = models.ForeignKey(Issue, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="corrections")

    class Meta:
        ordering = ["-changed_at"]
        constraints = [
            check(Q(old_status__in=["", *[value for value, _ in STATUS_CHOICES]]), "correction_old_status_valid",
                  "Old status must be empty, Present, Late or Absent."),
            check(Q(new_status__in=["", *[value for value, _ in STATUS_CHOICES]]), "correction_new_status_valid",
                  "New status must be empty, Present, Late or Absent."),
        ]

    def __str__(self):
        return f"{self.student} {self.subject} {self.date}: {self.old_status or 'none'} -> {self.new_status or 'deleted'}"
