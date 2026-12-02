from datetime import date

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import STATUS_CHOICES, Issue, SchoolSettings, Subject, Teacher, TimetableEntry
from .roles import students_queryset
from .timetable import parse_timetable_csv


# ---------------- SIGNUP ----------------
class SignupForm(UserCreationForm):
    first_name = forms.CharField(label="Full name", max_length=150, required=False)
    role = forms.ChoiceField(
        label="I am a",
        choices=[("student", "Student"), ("teacher", "Teacher")],
        initial="student",
    )
    teacher = forms.ModelChoiceField(
        label="Pick your name from the staff list",
        queryset=Teacher.objects.none(),            # filled in __init__ (only teachers that have no account yet)
        required=False,
        empty_label="Choose your name",
    )

    field_order = ["role", "teacher", "first_name", "username", "password1", "password2"]

    class Meta(UserCreationForm.Meta):
        fields = ("username", "first_name")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["teacher"].queryset = Teacher.objects.filter(user__isnull=True)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("role") == "teacher":
            # Teachers can only sign up if they are on the staff list
            if not cleaned.get("teacher"):
                self.add_error("teacher", "Teachers must pick their name from the staff list.")
        elif not (cleaned.get("first_name") or "").strip():
            self.add_error("first_name", "Please enter your full name.")
        return cleaned


# ---------------- SETTINGS (teachers) ----------------
class TermSettingsForm(forms.ModelForm):
    class Meta:
        model = SchoolSettings
        fields = ["term_system", "term_start_date"]
        widgets = {"term_start_date": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["term_system"].required = True
        self.fields["term_system"].empty_label = None


# ---------------- TIMETABLE ----------------
class TimetableUploadForm(forms.Form):
    file = forms.FileField(
        label="CSV file",
        widget=forms.FileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        if f.size > 1024 * 1024:
            raise forms.ValidationError("File is too big (max 1 MB).")

        rows, errors = parse_timetable_csv(f.read())   # read + check every row
        if errors:
            raise forms.ValidationError(errors)        # nothing is saved if any row is wrong
        self.rows = rows                               # the view saves these
        return f


class ClassForm(forms.ModelForm):
    """
    Add / edit ONE class of the timetable (used by the admin).
    The rules (end after start, no duplicate class in the same slot) are CHECK / UNIQUE constraints
    on the TimetableEntry table, and the form shows their messages instead of crashing.
    """
    class Meta:
        model = TimetableEntry
        fields = ["day", "subject", "start_time", "end_time", "room"]
        widgets = {
            "start_time": forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
            "end_time": forms.TimeInput(format="%H:%M", attrs={"type": "time"}),
        }


# ---------------- REPORT AN ISSUE ----------------
class IssueForm(forms.ModelForm):
    class Meta:
        model = Issue
        fields = ["category", "date_concerned", "details"]
        labels = {"category": "Request type", "date_concerned": "Date concerned"}
        widgets = {
            "date_concerned": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "details": forms.Textarea(attrs={"placeholder": "Tell us what happened..."}),
        }

    def clean_date_concerned(self):
        chosen = self.cleaned_data["date_concerned"]
        if chosen > date.today():
            raise forms.ValidationError("The date cannot be in the future.")
        return chosen

    def clean_details(self):
        details = self.cleaned_data["details"].strip()
        if len(details) < 10:
            raise forms.ValidationError("Please write at least 10 characters.")
        return details


# ---------------- ADMIN: CORRECT ATTENDANCE ----------------
def _clean_reason(text):
    text = (text or "").strip()
    if len(text) < 5:
        raise forms.ValidationError("Please write a reason (at least 5 characters). It is kept in the correction log.")
    return text


class AttendanceCorrectionForm(forms.Form):
    """Change the status of ONE existing attendance record."""
    status = forms.ChoiceField(label="New status", choices=STATUS_CHOICES)
    reason = forms.CharField(
        label="Reason for the change",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "e.g. Teacher confirmed the student was present"}),
    )

    def clean_reason(self):
        return _clean_reason(self.cleaned_data.get("reason"))


class AttendanceAddForm(AttendanceCorrectionForm):
    """Add a record that is missing (for example a class the teacher forgot to mark)."""
    student = forms.ModelChoiceField(label="Student", queryset=User.objects.none(), empty_label="Choose a student")
    subject = forms.ModelChoiceField(label="Subject", queryset=Subject.objects.all(), empty_label="Choose a subject")
    date = forms.DateField(label="Date of the class", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}))

    field_order = ["student", "subject", "date", "status", "reason"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = students_queryset()
        self.fields["student"].label_from_instance = lambda user: user.get_full_name() or user.username
        self.fields["status"].label = "Status"

    def clean_date(self):
        chosen = self.cleaned_data["date"]
        if chosen > date.today():
            raise forms.ValidationError("The date cannot be in the future.")
        return chosen


class IssueResponseForm(forms.Form):
    """The admin's reply to a reported issue. Saving it marks the issue Resolved."""
    admin_response = forms.CharField(
        label="Reply to the sender",
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "What was checked and what was changed..."}),
    )

    def clean_admin_response(self):
        text = (self.cleaned_data.get("admin_response") or "").strip()
        if len(text) < 5:
            raise forms.ValidationError("Please write at least 5 characters.")
        return text
