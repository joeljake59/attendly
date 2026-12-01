from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import render

from .models import Teacher

STUDENT, TEACHER, ADMIN = "student", "teacher", "admin"
ROLE_LABELS = {STUDENT: "Student", TEACHER: "Teacher", ADMIN: "Admin"}
ADMIN_GROUP = "Admin"


def get_role(user):
    """
    'admin'   -> superuser, or member of the 'Admin' group
    'teacher' -> linked to a name on the staff list (Teacher table)
    'student' -> everybody else who is logged in
    None      -> not logged in
    """
    if not user.is_authenticated:
        return None
    if not hasattr(user, "_role_cache"):                       # work it out once per request
        if user.is_superuser or user.groups.filter(name=ADMIN_GROUP).exists():
            user._role_cache = ADMIN
        elif Teacher.objects.filter(user=user).exists():
            user._role_cache = TEACHER
        else:
            user._role_cache = STUDENT
    return user._role_cache


def teacher_of(user):
    """The staff-list row for a logged-in teacher (None for everyone else)."""
    return Teacher.objects.filter(user=user).first() if user.is_authenticated else None


def students_queryset():
    """Every student account (not teachers, not admins)."""
    return (User.objects.filter(is_active=True, is_superuser=False, teacher_profile__isnull=True)
            .exclude(groups__name=ADMIN_GROUP)
            .order_by("first_name", "username"))


def role_required(*allowed):
    """Only logged-in users with one of the allowed roles may open the view; others see Access Denied."""
    def decorator(view):
        @wraps(view)
        @login_required                                         # step 1: must be logged in
        def wrapper(request, *args, **kwargs):
            if get_role(request.user) in allowed:               # step 2: role must be allowed
                return view(request, *args, **kwargs)
            return render(request, "access_denied.html", status=403)
        return wrapper
    return decorator
