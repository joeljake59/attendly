from django.contrib import admin

from .models import (AttendanceCorrection, AttendanceRecord, Issue, IssueType, SchoolSettings, Subject, Teacher,
                     TermSystem, TimetableEntry)

# The built-in admin site (/admin/) lets a superuser edit every table: handy for changing the
# 80% / 75% limits, adding term systems or adding teachers to the staff list.
admin.site.register([Teacher, Subject, TermSystem, SchoolSettings, TimetableEntry, AttendanceRecord, AttendanceCorrection, IssueType, Issue])
