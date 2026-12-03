from datetime import datetime, timezone, timedelta, time

def utc_now():
    return datetime.now(timezone.utc)


def parse_due_at(value):
    if not value:
        raise ValueError("due_at is required")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()

def next_due_at(previous_due_at, recurrence_seconds):
    prev = datetime.fromisoformat(previous_due_at)
    nxt = prev + timedelta(seconds=recurrence_seconds) # change prev to utc_now() to ensure consistent timing
    return nxt.astimezone(timezone.utc).isoformat()

def format_relative_due(due_at_iso):
    due = datetime.fromisoformat(due_at_iso)
    delta = (due - utc_now()).total_seconds()
    if delta <= 0:
        return "Due now"
    minutes = int(delta // 60)
    if minutes < 1:
        return "In under a minute"
    if minutes < 60:
        return f"In {minutes}m"
    hours, remaining_minutes = divmod(minutes, 60)
    if hours < 24:
        return f"In {hours}h {remaining_minutes}m" if remaining_minutes else f"In {hours}h"
    return f"In {hours // 24}d"


DAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

def parse_active_days(value):
    """Accepts a list of weekday ints (0=Mon) or names ("mon"), returns a
    sorted list of ints, or None for every day."""
    if value is None or value == []:
        return None
    days = set()
    for day in value:
        if isinstance(day, str) and day.strip().lower()[:3] in DAY_NAMES:
            days.add(DAY_NAMES.index(day.strip().lower()[:3]))
        elif isinstance(day, int) and 0 <= day <= 6:
            days.add(day)
        else:
            raise ValueError(f"invalid day {day!r}; use 0-6 (Mon-Sun) or mon..sun")
    return sorted(days)

def parse_active_hours(start, end):
    """Validates an "HH:MM" local-time window; returns (start, end) or (None, None)."""
    if not start and not end:
        return None, None
    if not (start and end):
        raise ValueError("active_start and active_end must be given together")
    start_time, end_time = time.fromisoformat(start), time.fromisoformat(end)
    if start_time >= end_time:
        raise ValueError("active_start must be before active_end")
    return start_time.strftime("%H:%M"), end_time.strftime("%H:%M")

def next_in_window(due_at_iso, active_days=None, active_start=None, active_end=None):
    """Returns due_at unchanged if it falls inside the active window (local
    time, end inclusive), otherwise the next time the window opens."""
    if active_days is None and active_start is None:
        return due_at_iso
    due = datetime.fromisoformat(due_at_iso).astimezone()  # system local time
    days = active_days if active_days is not None else range(7)
    start = time.fromisoformat(active_start) if active_start else time.min
    end = time.fromisoformat(active_end) if active_end else time.max
    if due.weekday() in days and start <= due.time().replace(tzinfo=None) <= end:
        return due_at_iso
    for offset in range(8):
        day = due.date() + timedelta(days=offset)
        opening = datetime.combine(day, start).astimezone()  # naive -> local, DST-aware
        if day.weekday() in days and opening > due:
            return opening.astimezone(timezone.utc).isoformat()
    return due_at_iso
