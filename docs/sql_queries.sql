-- Attendly: 12 read-only SQL queries for db.sqlite3
-- Run in DB Browser for SQLite: Execute SQL tab, paste one query, press Ctrl+Return.

-- Query 1: Subjects with their teacher
-- Purpose: Shows how core_subject refers to core_teacher through teacher_id (one teacher, many subjects). LEFT JOIN keeps a subject even if it has no teacher yet.
-- Concepts: LEFT JOIN, ORDER BY
SELECT s.id, s.name AS subject, t.name AS teacher
FROM core_subject s
LEFT JOIN core_teacher t ON t.id = s.teacher_id
ORDER BY s.name;

-- Query 2: Monday timetable
-- Purpose: The classes the Student and Teacher pages show for a weekday (day 0 = Monday), in time order, with subject, room and teacher.
-- Concepts: JOIN of 3 tables, WHERE, ORDER BY
SELECT te.start_time, te.end_time, s.name AS subject, te.room, t.name AS teacher
FROM core_timetableentry te
JOIN core_subject s ON s.id = te.subject_id
JOIN core_teacher t ON t.id = s.teacher_id
WHERE te.day = 0
ORDER BY te.start_time;

-- Query 3: List of student accounts
-- Purpose: Role is not stored, so a student is worked out as a user who is not a superuser, not in the Admin group and not linked to a staff-list row. This is the same rule the app uses to build its student lists.
-- Concepts: LEFT JOIN with IS NULL, NOT IN subquery
SELECT u.id, u.username, u.first_name AS full_name
FROM auth_user u
LEFT JOIN core_teacher t ON t.user_id = u.id
WHERE u.is_superuser = 0
  AND t.id IS NULL
  AND u.id NOT IN (SELECT user_id FROM auth_user_groups)
ORDER BY u.first_name;

-- Query 4: Attendance records per status
-- Purpose: Counts how many Present, Late and Absent rows exist in core_attendancerecord, the table that resolves the student-subject many-to-many relationship.
-- Concepts: GROUP BY, COUNT, aggregate ordering
SELECT status, COUNT(*) AS records
FROM core_attendancerecord
GROUP BY status
ORDER BY records DESC;

-- Query 5: Demo student's attendance per subject
-- Purpose: The calculation behind the student Attendance page: attended = Present + Late, percentage = attended / all classes. Percentages are never stored, they are computed from the rows.
-- Concepts: JOIN, SUM(CASE), ROUND, GROUP BY
SELECT s.name AS subject,
       COUNT(*) AS classes,
       SUM(CASE WHEN r.status IN ('Present','Late') THEN 1 ELSE 0 END) AS attended,
       ROUND(100.0 * SUM(CASE WHEN r.status IN ('Present','Late') THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct
FROM core_attendancerecord r
JOIN core_subject s ON s.id = r.subject_id
JOIN auth_user u ON u.id = r.student_id
WHERE u.username = 'student'
GROUP BY s.id, s.name
ORDER BY pct;

-- Query 6: Students at or below the warning limit overall
-- Purpose: Finds the students the Admin Home page lists as 'at risk'. The limit is read from core_schoolsettings (a table, not typed into the code) using a subquery.
-- Concepts: GROUP BY, HAVING, subquery on the settings table
SELECT u.first_name AS student,
       COUNT(*) AS classes,
       ROUND(100.0 * SUM(CASE WHEN r.status IN ('Present','Late') THEN 1 ELSE 0 END) / COUNT(*), 1) AS pct
FROM core_attendancerecord r
JOIN auth_user u ON u.id = r.student_id
GROUP BY u.id, u.first_name
HAVING pct <= (SELECT warning_percent FROM core_schoolsettings LIMIT 1)
ORDER BY pct;

-- Query 7: Classes per week for every subject
-- Purpose: Counts the timetable rows of each subject. LEFT JOIN means a subject with no classes still appears with 0 (an inner join would hide it).
-- Concepts: LEFT JOIN, COUNT, GROUP BY
SELECT s.name AS subject, COUNT(te.id) AS classes_per_week
FROM core_subject s
LEFT JOIN core_timetableentry te ON te.subject_id = s.id
GROUP BY s.id, s.name
ORDER BY classes_per_week DESC, s.name;

-- Query 8: Staff-list names that can still be claimed at sign-up
-- Purpose: A person can register as a teacher only by choosing a staff-list row that has no account yet (user_id is NULL). This is exactly the list shown in the sign-up drop-down.
-- Concepts: WHERE ... IS NULL
SELECT id, name
FROM core_teacher
WHERE user_id IS NULL
ORDER BY name;

-- Query 9: Search a student by name
-- Purpose: Same condition as the teacher's Find a student box: the name contains the typed text (here 'mei').
-- Concepts: LIKE with wildcards, OR
SELECT id, username, first_name AS full_name
FROM auth_user
WHERE first_name LIKE '%mei%'
   OR username LIKE '%mei%';

-- Query 10: Physics absences in November 2026
-- Purpose: Retrieval by a date range and a status, newest first. Shows the UNIQUE (student, subject, date) design: each row is one student on one day.
-- Concepts: JOIN, BETWEEN, multiple conditions
SELECT r.date, u.first_name AS student, r.status
FROM core_attendancerecord r
JOIN auth_user u ON u.id = r.student_id
JOIN core_subject s ON s.id = r.subject_id
WHERE s.name = 'Physics'
  AND r.status = 'Absent'
  AND r.date BETWEEN '2026-11-01' AND '2026-11-30'
ORDER BY r.date DESC, u.first_name;

-- Query 11: Search the issues for 'bus'
-- Purpose: The Admin Issues search: the text is looked for in the details or the sender's name, and each issue is shown with its sender and type through two foreign keys.
-- Concepts: JOIN of 3 tables, LIKE
SELECT i.id, u.first_name AS sent_by, c.name AS issue_type, i.date_concerned, i.details
FROM core_issue i
JOIN auth_user u ON u.id = i.author_id
JOIN core_issuetype c ON c.id = i.category_id
WHERE i.details LIKE '%bus%'
   OR u.first_name LIKE '%bus%';

-- Query 12: Number of issues per request type
-- Purpose: Summarises core_issue by the lookup table core_issuetype. LEFT JOIN keeps types that nobody has used yet (count 0), which is why the types are kept in a table.
-- Concepts: LEFT JOIN, COUNT, GROUP BY
SELECT c.name AS issue_type, COUNT(i.id) AS issues
FROM core_issuetype c
LEFT JOIN core_issue i ON i.category_id = c.id
GROUP BY c.id, c.name
ORDER BY issues DESC, c.name;
