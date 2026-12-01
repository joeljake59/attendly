from .roles import ADMIN, ROLE_LABELS, STUDENT, TEACHER, get_role


def role(request):
    # Makes {{ role }}, {{ role_label }}, {{ is_admin }}, {{ is_teacher }}, {{ is_student }} available in every template
    current = get_role(request.user)
    return {
        "role": current,
        "role_label": ROLE_LABELS.get(current, ""),
        "is_admin": current == ADMIN,
        "is_teacher": current == TEACHER,
        "is_student": current == STUDENT,
    }


def theme(request):
    # Reads the "theme" cookie so every template can use {{ theme }}
    return {"theme": request.COOKIES.get("theme", "light")}
