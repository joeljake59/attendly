# Attendly - attendance for students, teachers and admins

## Setup (Windows / VS Code terminal, inside this folder)
Needs Python 3.10 or newer. Get the code first, either way:

    git clone https://github.com/<your-username>/<repo-name>.git
    cd <repo-name>/attendly_django          # (skip the last cd if manage.py is in the repo root)

(or unzip the submitted zip and open the folder in VS Code.) Then:

    python -m venv .venv
    .venv\Scripts\activate                  # macOS / Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate                # builds db.sqlite3 from the migration files in core/migrations/
    python manage.py seed_demo              # staff list, subjects, timetable, dummy attendance, issues, demo accounts
    python manage.py db_summary             # optional: every table with its columns and row count
    python manage.py demo_checks            # optional: shows the database refusing 11 bad rows (nothing is kept)
    python manage.py runserver

Open http://127.0.0.1:8000/

The migration files are part of the repository (`core/migrations/`), so `makemigrations` is only needed after you
change `core/models.py`. Starting over with a new database? Delete `db.sqlite3` and run `migrate` and `seed_demo` again.

## Demo accounts (created by seed_demo)
| Role    | Username  | Password     | What you see |
|---------|-----------|--------------|--------------|
| Student | `student` | `student123` | own attendance (warning / critical examples), timetable |
| Teacher | `iyer`    | `iyer123`    | Mr Iyer's subject (Physics), marking, students near the cutoff |
| Admin   | `admin`   | `admin123`   | overview, timetable add / edit / delete, attendance corrections, issues (reply and resolve) |

Any student can also sign up from the Sign up page. A teacher can only sign up by picking
their name from the staff list (the `Teacher` table), so only people on the list can become teachers.

## Pages per role
| Role    | Pages |
|---------|-------|
| Student | Home (overview), Attendance (own attendance per subject + overall + weekly trend chart + timetable), Report an issue |
| Teacher | Home (overview + upload timetable), Attendance (students attended, students near the cutoff, mark attendance, term system, live "Find a student" search), Report an issue |
| Admin   | Home (overview), Timetable (upload / add / edit / delete), Attendance (search, correct, add, delete any record; every change is logged with a reason), Issues (open, reply, mark Resolved, linked corrections) |

## Attendance rules
- Attendance is worked out per term. The teacher picks the term system on the Attendance page:
  semester = 4-month terms, trimester = 3-month terms (these live in the `TermSystem` table).
- 80% or lower = Warning, 75% or lower = Critical. Late counts as attended.
  The limits and the Late weight are in the `SchoolSettings` table (edit them at /admin/).

## Nothing is hard-coded
| What | Where it lives |
|------|----------------|
| Staff list, subjects, students, demo accounts, dummy attendance | `sample_data/demo_data.json` (read by `seed_demo`) |
| Example timetable | `sample_data/timetable_sample.csv` |
| Term systems (4 / 3 months), 80% / 75% limits, current term start | tables `TermSystem`, `SchoolSettings` |
| Request types on "Report an issue" | table `IssueType` |
| Which database | `DATABASES` in `attendly_project/settings.py` (the pages only use the models) |

## Files
- `core/models.py` - all tables. `core/services.py` - shared database reading. `core/views.py` - the pages.
- `core/attendance.py` - percentages, warning levels, "classes you can miss". `core/terms.py` - term dates.
- `core/timetable.py` - reads + checks an uploaded timetable CSV.
- `core/roles.py` - who is a student / teacher / admin, and the `role_required` guard.
- `templates/` (one home + attendance template per role, `partials/` for shared pieces), `static/`.

## Database evaluation
- Report (project report, database design, 12 SQL queries, evidence, setup): `docs/Attendly_Project_Report.docx`. SQL file: `docs/sql_queries.sql`.
- ER diagram (Chen notation): `docs/er_diagram_latest.png` / `docs/er_diagram_latest.svg`. Data-flow diagram: `docs/flow_diagram.png`.
- The database file `db.sqlite3` appears in this folder after `migrate` + `seed_demo`. Open it with DB Browser for SQLite.
- Database rules (UNIQUE / CHECK / FOREIGN KEY) are in `core/models.py`; `python manage.py demo_checks` proves them.
- Search / filter: teacher "Find a student", admin Issues search, admin Timetable filter.
- Asynchronous feature: the teacher "Find a student" box updates the table while typing, using `fetch()` to call `/attendance/find/` (JSON) without reloading the page (`static/js/find_student.js`, view `find_students`).
- Insert / update / delete: add, edit, delete class; mark and delete attendance; sign up; report an issue; term settings.

## Admin tools (attendance corrections and complaints)
- `Attendance` (admin menu): search every record by student, subject, status and date range; **Correct** a status, **Add a record** that was never marked, or **Delete** a wrong one. A reason (5+ characters) is required, and each change is saved in `core_attendancecorrection` (old status, new status, reason, who, when).
- `Issues`: open an issue, jump to the student's records for the date concerned, fix them, write a reply and mark the issue **Resolved**. The sender sees the status and the reply on their Report an issue page. Corrections made from an issue are linked to it.
- Database changes: `core_issue` gained `status`, `admin_response`, `resolved_by_id`, `resolved_at`; new table `core_attendancecorrection`. After copying these files into an existing project run:

      python manage.py makemigrations core
      python manage.py migrate
