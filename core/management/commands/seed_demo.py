"""
python manage.py seed_demo            -> fill an empty database with demo data
python manage.py seed_demo --reset    -> also re-create the dummy attendance and reset the demo passwords

Every name, subject and number comes from sample_data/demo_data.json - none of it is in this file.
"""
import json
import random
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand, CommandError

from core.models import (AttendanceRecord, Issue, IssueType, SchoolSettings, Subject, Teacher, TermSystem,
                         TimetableEntry)
from core.roles import ADMIN_GROUP
from core.services import replace_timetable
from core.terms import add_months
from core.timetable import parse_timetable_csv


class Command(BaseCommand):
    help = "Create the staff list, subjects, demo accounts, a timetable and dummy attendance."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Re-create the dummy attendance and reset the demo passwords.")
        parser.add_argument("--file", help="Use another data file instead of sample_data/demo_data.json")

    # ------------------------------------------------------------
    def handle(self, *args, **options):
        data_path = Path(options["file"]) if options["file"] else settings.BASE_DIR / "sample_data" / "demo_data.json"
        if not data_path.exists():
            raise CommandError(f"Data file not found: {data_path}")
        data = json.loads(data_path.read_text(encoding="utf-8"))
        reset = options["reset"]

        Group.objects.get_or_create(name=ADMIN_GROUP)

        for item in data["term_systems"]:
            TermSystem.objects.update_or_create(name=item["name"], defaults={"months": item["months"]})
        for name in data["issue_types"]:
            IssueType.objects.get_or_create(name=name)
        for name in data["teachers"]:
            Teacher.objects.get_or_create(name=name)
        for subject_name, teacher_name in data["subjects"].items():
            Subject.objects.update_or_create(name=subject_name, defaults={"teacher": Teacher.objects.get(name=teacher_name)})

        school = SchoolSettings.load()
        school.term_system = TermSystem.objects.get(name=data["active_term_system"])
        school.save()

        accounts = data["demo_accounts"]
        student = self._user(accounts["student"]["username"], accounts["student"]["name"], accounts["student"]["password"], reset)
        self._user(accounts["admin"]["username"], accounts["admin"]["name"], accounts["admin"]["password"], reset, superuser=True)

        teacher_row = Teacher.objects.get(name=accounts["teacher"]["teacher"])
        teacher_user = self._user(accounts["teacher"]["username"], teacher_row.name, accounts["teacher"]["password"], reset)
        teacher_row.user = teacher_user
        teacher_row.save()

        dummy = [(self._user(d["username"], d["name"], None, reset), d.get("targets", {})) for d in data["dummy_students"]]

        if reset or not TimetableEntry.objects.exists():
            self._timetable()
        if reset or not AttendanceRecord.objects.exists():
            self._attendance(data, school, [(student, data["attendance"]["targets_for_demo_student"])] + dummy)
        else:
            self.stdout.write("Attendance already exists - left unchanged (use --reset to re-create it).")

        if reset or not Issue.objects.exists():
            self._issues(data)

        self.stdout.write(self.style.SUCCESS("\nDemo data ready. Sign in with:"))
        for role in ("student", "teacher", "admin"):
            a = accounts[role]
            self.stdout.write(f"  {role:8} username: {a['username']:8} password: {a['password']}")

    # ------------------------------------------------------------
    def _user(self, username, name, password, reset, superuser=False):
        user, created = User.objects.get_or_create(username=username, defaults={"first_name": name})
        if created or reset:
            user.first_name = name
            if password:
                user.set_password(password)
            else:
                user.set_unusable_password()          # dummy people cannot sign in, they only fill the lists
        if superuser:
            user.is_superuser = user.is_staff = True
        user.save()
        return user

    def _issues(self, data):
        Issue.objects.all().delete()
        for item in data.get("sample_issues", []):
            author = User.objects.get(username=item["author"])
            Issue.objects.create(
                author=author,
                category=IssueType.objects.get(name=item["category"]),
                date_concerned=date.today() - timedelta(days=item["days_ago"]),
                details=item["details"],
            )
        self.stdout.write(f"Sample issues created: {Issue.objects.count()}.")

    def _timetable(self):
        path = settings.BASE_DIR / "sample_data" / "timetable_sample.csv"
        rows, errors = parse_timetable_csv(path.read_bytes())
        if errors:
            raise CommandError("Sample timetable has problems: " + " ".join(errors))
        count = replace_timetable(rows)
        self.stdout.write(f"Timetable loaded from {path.name}: {count} classes.")

    def _attendance(self, data, school, people):
        settings_data = data["attendance"]
        rng = random.Random(settings_data["random_seed"])
        low, high = settings_data["random_target_range"]

        today = date.today()
        start = add_months(today.replace(day=1), -data["term_started_months_ago"])
        school.term_start_date = start
        school.save()

        weekdays = defaultdict(set)                    # subject id -> the weekdays it is taught on
        for entry in TimetableEntry.objects.all():
            weekdays[entry.subject_id].add(entry.day)
        days = [start + timedelta(n) for n in range((today - start).days)]      # up to yesterday: today is left for you to mark

        AttendanceRecord.objects.all().delete()
        records = []
        for user, targets in people:
            for subject in Subject.objects.select_related("teacher"):
                dates = [d for d in days if d.weekday() in weekdays[subject.id]]
                if not dates:
                    continue
                target = targets.get(subject.name, rng.randint(low, high))              # wanted attendance %
                absent = set(rng.sample(range(len(dates)), round(len(dates) * (100 - target) / 100)))
                for i, day in enumerate(dates):
                    if i in absent:
                        status = "Absent"
                    else:
                        status = "Late" if rng.random() < settings_data["late_share"] else "Present"
                    records.append(AttendanceRecord(student=user, subject=subject, date=day, status=status, marked_by=subject.teacher))
        AttendanceRecord.objects.bulk_create(records, batch_size=500)
        self.stdout.write(f"Dummy attendance created: {len(records)} records from {start:%d %b %Y} to yesterday.")
