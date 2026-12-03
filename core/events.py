"""
Events
This module allows the API or other modules to post events to the main loop to be actioned
"""
import pygame
from datetime import timedelta
from utils.helper import utc_now, parse_due_at, parse_active_days, parse_active_hours

REMINDER_DUE = pygame.event.custom_type()
REMINDER_COMPLETED = pygame.event.custom_type()
MOOD_CHANGED = pygame.event.custom_type()
REMINDER_CREATED = pygame.event.custom_type()
ENERGY_TIER_DROPPED = pygame.event.custom_type()
RUMBLE_REQUESTED = pygame.event.custom_type()

def complete_reminder(store, reminder_id):
    """Marks a reminder complete (and, if recurring, spawns the next
    occurrence), posting REMINDER_COMPLETED and REMINDER_CREATED as needed.
    Returns the completed reminder dict, or None if it didn't exist."""
    reminder, next_reminder = store.complete(reminder_id)
    if reminder is not None:
        pygame.event.post(pygame.event.Event(REMINDER_COMPLETED, reminder_id=reminder["id"]))
    if next_reminder is not None:
        pygame.event.post(pygame.event.Event(REMINDER_CREATED, reminder=next_reminder))
    return reminder


def create_reminder(store, title, due_at=None, delay_seconds=None, recurrence_seconds=None,
                    active_days=None, active_start=None, active_end=None):
    """Creates a reminder and posts REMINDER_CREATED.
    Raises ValueError on bad input — same validation regardless of caller."""
    title = str(title or "").strip()
    if not title:
        raise ValueError("title is required")

    if delay_seconds is not None:
        resolved_due_at = (utc_now() + timedelta(seconds=float(delay_seconds))).isoformat()
    else:
        resolved_due_at = parse_due_at(due_at)

    if recurrence_seconds is not None:
        recurrence_seconds = int(recurrence_seconds)
        if recurrence_seconds <= 0:
            raise ValueError("recurrence_seconds must be positive")

    # optional local-time window the reminder may fire in, e.g. Mon-Fri 09:00-16:00
    active_days = parse_active_days(active_days)
    active_start, active_end = parse_active_hours(active_start, active_end)

    reminder = store.create(title, resolved_due_at, recurrence_seconds, active_days, active_start, active_end)
    pygame.event.post(pygame.event.Event(REMINDER_CREATED, reminder=reminder))
    return reminder


def delete_reminder(store, reminder_id):
    """Cancels a not-yet-completed reminder. Returns True if something was deleted."""
    return store.delete(reminder_id)

def run_reminder_scheduler(store, stop_event):
    while not stop_event.wait(1):
        for reminder in store.due():
            print('* Reminder Due: {}'.format(reminder))
            pygame.event.post(pygame.event.Event(REMINDER_DUE, reminder=reminder))


def set_mood(mood, valid_moods):
    """Validates and requests a mood change by posting MOOD_CHANGED.
    Applying the mood itself still happens on the main thread in main.py,
    since robo_eyes can't be touched from here."""
    mood = str(mood or "").strip().lower()
    if mood not in valid_moods:
        raise ValueError(f"mood must be one of {sorted(valid_moods)}")
    pygame.event.post(pygame.event.Event(MOOD_CHANGED, mood=mood))
    return mood

def update_energy(energy_state):
    """Advances one frame of energy drain and posts ENERGY_TIER_DROPPED if
    the tier just crossed a threshold."""
    dropped_tier = energy_state.tick()
    if dropped_tier is not None:
        pygame.event.post(pygame.event.Event(ENERGY_TIER_DROPPED, tier=dropped_tier))
    return dropped_tier

def request_rumble(pattern, valid_patterns):
    """Validates and requests a controller rumble by posting RUMBLE_REQUESTED.
    The controller itself is driven from the main thread in main.py."""
    pattern = str(pattern or "test").strip().lower()
    if pattern not in valid_patterns:
        raise ValueError(f"pattern must be one of {sorted(valid_patterns)}")
    pygame.event.post(pygame.event.Event(RUMBLE_REQUESTED, pattern=pattern))
    return pattern
