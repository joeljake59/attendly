"""
Terms (semester / trimester). Plain Python, no Django.

The length of a term in months comes from the database (TermSystem.months), so this file
knows nothing about "4 months" or "3 months".

Terms are counted from a start date: term 1 = start .. start + length months, term 2 follows, and so on.
"""
import calendar
from datetime import timedelta

FALLBACK_MONTHS = 4      # only used if no term system has been set up in the database yet


def add_months(day, months):
    """date + N months (clamps the day, e.g. 31 Jan + 1 month = 28/29 Feb)."""
    year_extra, month_index = divmod(day.month - 1 + months, 12)
    year, month = day.year + year_extra, month_index + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def term_bounds(start, months, index):
    """-> (first day, last day) of term number `index` (0 = the first term)."""
    first = add_months(start, index * months)
    last = add_months(start, (index + 1) * months) - timedelta(days=1)
    return first, last


def current_term_index(start, months, today):
    """Which term is `today` in?  Before the start date we show the first term."""
    if today < start:
        return 0
    index = ((today.year - start.year) * 12 + (today.month - start.month)) // months
    while term_bounds(start, months, index)[1] < today:
        index += 1
    while index > 0 and term_bounds(start, months, index)[0] > today:
        index -= 1
    return index


def _nice(day):
    return f"{day.day} {day:%b %Y}"


def available_terms(start, months, today, name="Term", limit=8):
    """The current term and the ones before it (newest last), as dicts for the pages."""
    current = current_term_index(start, months, today)
    terms = []
    for index in range(max(0, current - limit + 1), current + 1):
        first, last = term_bounds(start, months, index)
        terms.append({
            "index": index,
            "label": f"{name} {index + 1}",
            "range": f"{_nice(first)} to {_nice(last)}",
            "start": first,
            "end": last,
            "is_current": index == current,
        })
    return terms
