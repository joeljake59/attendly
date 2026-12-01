"""
python manage.py demo_checks

Pushes 11 duplicate / invalid rows straight at the database (no forms, no validation) to show that
the UNIQUE, CHECK and FOREIGN KEY constraints refuse them. Everything is rolled back at the end,
so nothing is kept. The row counts before and after prove it.

Needs some data first:  python manage.py seed_demo
"""
from datetime import date, time

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, connection, transaction

from core.models import (AttendanceRecord, Issue, SchoolSettings, Subject, Teacher, TermSystem,
                         TimetableEntry)


class Rollback(Exception):
    """Raised on purpose at the end so that the whole test is undone."""


class Command(BaseCommand):
    help = "Try 11 duplicate or invalid rows and show the database refusing them (nothing is kept)."

    def handle(self, *args, **options):
        record = AttendanceRecord.objects.select_related("student", "subject").first()
        entry = TimetableEntry.objects.select_related("subject").first()
        teacher = Teacher.objects.first()
        subject = Subject.objects.first()
        if not (record and entry and teacher and subject):
            raise CommandError("The database is empty. Run: python manage.py seed_demo")

        tables = {"core_teacher": Teacher, "core_subject": Subject, "core_attendancerecord": AttendanceRecord,
                  "core_timetableentry": TimetableEntry, "core_termsystem": TermSystem,
                  "core_schoolsettings": SchoolSettings, "core_issue": Issue}
        before = {name: model.objects.count() for name, model in tables.items()}

        # (what we try, the rule that should stop it, the code that tries it)
        tests = [
            ("Teacher with a name that already exists", "UNIQUE core_teacher.name",
             lambda: Teacher.objects.create(name=teacher.name)),
            ("Subject with a name that already exists", "UNIQUE core_subject.name",
             lambda: Subject.objects.create(name=subject.name)),
            ("Second attendance row for the same student, subject and day",
             "UNIQUE (student, subject, date)",
             lambda: AttendanceRecord.objects.create(student=record.student, subject=record.subject,
                                                     date=record.date, status="Present")),
            ("Attendance status 'Maybe'", "CHECK attendance_status_valid",
             lambda: AttendanceRecord.objects.create(student=record.student, subject=record.subject,
                                                     date=date(2000, 1, 1), status="Maybe")),
            ("Class that ends before it starts", "CHECK class_ends_after_start",
             lambda: TimetableEntry.objects.create(day=1, start_time=time(10, 0), end_time=time(9, 0),
                                                   subject=entry.subject)),
            ("Class on day number 9", "CHECK class_day_0_to_6",
             lambda: TimetableEntry.objects.create(day=9, start_time=time(8, 0), end_time=time(8, 50),
                                                   subject=entry.subject)),
            ("Same subject twice in the same slot", "UNIQUE (day, start_time, subject)",
             lambda: TimetableEntry.objects.create(day=entry.day, start_time=entry.start_time,
                                                   end_time=entry.end_time, subject=entry.subject)),
            ("Term system 15 months long", "CHECK termsystem_months_1_to_12",
             lambda: TermSystem.objects.create(name="Demo term", months=15)),
            ("Critical % higher than warning %", "CHECK settings_critical_below_warning",
             lambda: SchoolSettings.objects.create(warning_percent=70, critical_percent=90)),
            ("Late weight of 2", "CHECK settings_late_weight_0_to_1",
             lambda: SchoolSettings.objects.create(late_weight=2)),
            ("Issue that points at a user and type that do not exist", "FOREIGN KEY",
             lambda: Issue.objects.create(author_id=999999, category_id=999999,
                                          date_concerned=date.today(), details="Foreign key test")),
        ]

        self.stdout.write(f"Database file: {connection.settings_dict['NAME']}\n")
        self.stdout.write("Row counts BEFORE: " + ", ".join(f"{n}={c}" for n, c in before.items()) + "\n")

        refused = 0
        try:
            with transaction.atomic():                          # the outer transaction is thrown away at the end
                for number, (what, rule, attempt) in enumerate(tests, start=1):
                    try:
                        with transaction.atomic():              # each try is isolated, so one failure does not stop the rest
                            attempt()
                            connection.check_constraints()      # foreign keys are checked here (SQLite defers them)
                    except IntegrityError as error:
                        refused += 1
                        self.stdout.write(self.style.SUCCESS(f"{number:>2}. REFUSED  {what}"))
                        self.stdout.write(f"      rule: {rule}")
                        self.stdout.write(f"      database says: {error}")
                    else:
                        self.stdout.write(self.style.ERROR(f"{number:>2}. NOT REFUSED  {what}  (expected: {rule})"))
                raise Rollback
        except Rollback:
            pass

        after = {name: model.objects.count() for name, model in tables.items()}
        self.stdout.write("\nRow counts AFTER:  " + ", ".join(f"{n}={c}" for n, c in after.items()))
        self.stdout.write(f"\n{refused} of {len(tests)} bad rows were refused by the database.")
        self.stdout.write(self.style.SUCCESS("Row counts unchanged: nothing was stored.") if before == after
                          else self.style.ERROR("Row counts changed - something was stored!"))
