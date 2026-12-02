from django.contrib.auth import views as auth_views
from django.urls import path
from . import views

urlpatterns = [
    # Everyone: the home page shows a different version for students, teachers, admins and visitors
    path("", views.home, name="home"),

    # Students + teachers
    path("attendance/", views.attendance, name="attendance"),
    path("attendance/subject/<int:subject_id>/mark/", views.mark_attendance, name="mark_attendance"),   # teachers
    path("attendance/subject/<int:subject_id>/clear/", views.clear_attendance_day, name="clear_attendance"),   # teachers
    path("attendance/find/", views.find_students, name="find_students"),                                # teachers: live search (JSON, fetch)
    path("attendance/term/", views.update_term, name="update_term"),                                    # teachers
    path("report/", views.report_issue, name="report_issue"),

    # Admin
    path("issues/", views.issues, name="issues"),
    path("issues/<int:issue_id>/", views.issue_detail, name="issue_detail"),                          # read, reply, resolve
    path("manage/attendance/", views.manage_attendance, name="manage_attendance"),                    # search any record
    path("manage/attendance/add/", views.add_attendance, name="add_attendance"),                      # add a missing record
    path("manage/attendance/<int:record_id>/edit/", views.edit_attendance, name="edit_attendance"),   # correct a record
    path("manage/attendance/<int:record_id>/delete/", views.delete_attendance, name="delete_attendance"),
    path("timetable/", views.timetable, name="timetable"),
    path("timetable/add/", views.add_class, name="add_class"),                              # Create
    path("timetable/<int:entry_id>/edit/", views.edit_class, name="edit_class"),            # Update
    path("timetable/<int:entry_id>/delete/", views.delete_class, name="delete_class"),      # Delete
    path("timetable/clear/", views.clear_timetable, name="clear_timetable"),
    path("timetable/download/", views.download_timetable, name="download_timetable"),

    # Admin + teachers
    path("timetable/upload/", views.upload_timetable, name="upload_timetable"),
    path("timetable/sample/", views.sample_timetable, name="sample_timetable"),

    path("theme/", views.toggle_theme, name="toggle_theme"),   # cookie demo

    # Authentication
    path("signup/", views.signup, name="signup"),
    path("login/", auth_views.LoginView.as_view(), name="login"),     # uses templates/registration/login.html
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),  # must be called with POST
]
