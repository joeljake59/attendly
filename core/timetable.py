"""
Everything about READING a timetable CSV lives in this file.
It is plain Python (no Django), so it is easy to read and easy to test.

Expected CSV (first row = column names):

    day,start,end,subject,room,teacher
    Monday,09:00,09:50,Mathematics,R101,Ms Rao

day, start, end and subject are required. room and teacher are optional.
"""
import csv
import io
from datetime import datetime

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_LOOKUP = {name[:3].lower(): number for number, name in enumerate(DAY_NAMES)}   # "mon" -> 0

CSV_HEADER = ["day", "start", "end", "subject", "room", "teacher"]

MAX_ROWS = 500      # a school week never needs more than this
MAX_ERRORS = 8      # show the first few problems, not a wall of text

# Other column names we accept (all lower case, "_" treated as a space)
COLUMN_ALIASES = {
    "day": "day", "weekday": "day",
    "start": "start", "start time": "start", "from": "start",
    "end": "end", "end time": "end", "to": "end",
    "subject": "subject", "course": "subject", "class": "subject",
    "room": "room", "location": "room",
    "teacher": "teacher", "faculty": "teacher", "lecturer": "teacher", "instructor": "teacher",
}
REQUIRED = ["day", "start", "end", "subject"]

TIME_FORMATS = ["%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p", "%I %p", "%I%p", "%H.%M"]


def parse_day(text):
    """'Mon', 'monday', 'MON.' -> 0.  Returns None if it is not a day."""
    return DAY_LOOKUP.get(text.strip().lower()[:3]) if text.strip() else None


def parse_time(text):
    """'9:00', '09:00', '9:00 AM', '2 pm' -> datetime.time.  Returns None if it can't be read."""
    text = text.strip().upper()
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).time()
        except ValueError:
            continue
    return None


def _decode(raw):
    try:
        return raw.decode("utf-8-sig")            # utf-8, also removes Excel's invisible BOM
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")   # older Excel "CSV" files


def parse_timetable_csv(raw):
    """
    raw = the bytes of the uploaded file.
    Returns (rows, errors). If errors is not empty, nothing should be saved.
    Each row is a dict: day (0-6), start, end (time objects), subject, room, teacher.
    """
    text = _decode(raw)
    if not text.strip():
        return [], ["The file is empty."]

    # Excel in some countries uses ; or tab instead of a comma - pick whichever the header uses most
    first_line = next((ln for ln in text.splitlines() if ln.strip()), "")
    delimiter = max([",", ";", "\t"], key=first_line.count)

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = next((row for row in reader if any(c.strip() for c in row)), [])

    columns = {}                                   # "day" -> position in the row
    for position, name in enumerate(header):
        key = COLUMN_ALIASES.get(name.strip().lower().replace("_", " "))
        if key and key not in columns:
            columns[key] = position

    missing = [c for c in REQUIRED if c not in columns]
    if missing:
        return [], [
            "The first row must name the columns. Missing: " + ", ".join(missing)
            + ". Expected: " + ", ".join(CSV_HEADER) + "."
        ]

    def cell(row, key):
        position = columns.get(key)
        return row[position].strip() if position is not None and position < len(row) else ""

    rows, errors = [], []
    seen = {}                                       # (day, start, subject) -> line number, to catch duplicate rows
    for row in reader:
        if not any(c.strip() for c in row):
            continue                                # skip blank lines
        line = reader.line_num
        problems = []

        day = parse_day(cell(row, "day"))
        if day is None:
            problems.append(f"day '{cell(row, 'day')}' is not a weekday (use Monday, Tue, ...)")

        start = parse_time(cell(row, "start"))
        if start is None:
            problems.append(f"start '{cell(row, 'start')}' is not a time (use 09:00)")

        end = parse_time(cell(row, "end"))
        if end is None:
            problems.append(f"end '{cell(row, 'end')}' is not a time (use 09:50)")

        if start and end and end <= start:
            problems.append("end time must be after the start time")

        subject = cell(row, "subject")
        if not subject:
            problems.append("subject is empty")
        elif len(subject) > 100:
            problems.append("subject is longer than 100 characters")

        if not problems:
            key = (day, start, subject.lower())
            if key in seen:
                problems.append(f"repeats line {seen[key]} (same day, start time and subject)")
            else:
                seen[key] = line

        if problems:
            errors.append(f"Line {line}: " + "; ".join(problems) + ".")
        else:
            rows.append({
                "day": day, "start_time": start, "end_time": end,
                "subject": subject, "room": cell(row, "room")[:50], "teacher": cell(row, "teacher")[:100],
            })

    if len(rows) + len(errors) > MAX_ROWS:
        return [], [f"Too many rows (the limit is {MAX_ROWS})."]
    if not rows and not errors:
        errors.append("No classes found. Add at least one row under the column names.")

    if len(errors) > MAX_ERRORS:
        extra = len(errors) - MAX_ERRORS
        errors = errors[:MAX_ERRORS] + [f"...and {extra} more problem(s)."]
    return rows, errors
