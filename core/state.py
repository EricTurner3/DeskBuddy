import threading
import sqlite3
import os
from utils.helper import utc_now, next_due_at, next_in_window
from dataclasses import dataclass, field
import ui.roboeyes as r
import pygame

class MoodState:
    """Thread-safe mood state, shared between the API thread and the main loop.

    .get() is safe to call from either thread.
    .set() mutates the bound RoboEyes instance directly, so it must only ever
    be called from the main/pygame thread (i.e. from main.py's event loop,
    never from inside an API route handler).
    """

    MOOD_MAP = {
        "default": r.DEFAULT,
        "tired": r.TIRED,
        "angry": r.ANGRY,
        "happy": r.HAPPY,
    }
    MOOD_NAMES = {const: name for name, const in MOOD_MAP.items()} # reverse lookup to get the mood name from the RoboEyes constant

    def __init__(self, robo_eyes=None, initial="default"):
        if initial not in self.MOOD_MAP:
            raise ValueError(f"mood must be one of {sorted(self.MOOD_MAP)}")
        self.lock = threading.Lock()
        self.robo_eyes = robo_eyes
        self._mood = initial
        if robo_eyes is not None:
            robo_eyes.setMood(self.MOOD_MAP[initial])

    def get(self):
        with self.lock:
            return self._mood

    def set(self, mood, sound=None):
        print('> [MoodState] Setting mood to {}'.format(mood))
        if mood not in self.MOOD_MAP:
            raise ValueError(f"mood must be one of {sorted(self.MOOD_MAP)}")
        with self.lock:
            self._mood = mood
            if self.robo_eyes is not None:
                self.robo_eyes.setMood(self.MOOD_MAP[mood])
            if sound:
                sound.play()

    def set_const(self, mood_const):
        """Convenience for callers that already have a roboeyes constant (r.ANGRY, etc.)."""
        self.set(self.MOOD_NAMES[mood_const])

class EnergyState:
    """Thread-safe energy state, shared between the API thread and the main loop.

    This owns ALL energy logic: the current value, drain-over-time, gain on
    completion, and tier bookkeeping. RoboEyes only ever renders whatever
    value .set()/.tick()/.gain() last pushed to it via setEnergy() — it has
    no drain/gain/tier logic of its own.

    .get() and .get_tier() are safe to call from either thread.
    .set(), .start_draining(), .stop_draining(), .gain(), and .tick() mutate
    the bound RoboEyes instance directly, so they must only ever be called
    from the main/pygame thread (i.e. from main.py's event loop, never from
    inside an API route handler).

    This class never touches the pygame event queue itself. tick() just
    reports whether the tier dropped this frame (returning the new tier, or
    None)
    """

    def __init__(self, robo_eyes=None, initial=1.0, tiers=4,
                 drain_per_second=0.0167, gain_per_completion=0.35):
        self.lock = threading.Lock()
        self.robo_eyes = robo_eyes
        self.tiers = max(1, tiers)
        self.drain_per_second = drain_per_second
        self.gain_per_completion = gain_per_completion
        self._energy = initial
        self._draining = False
        self._last_tick = pygame.time.get_ticks()
        self._tier = self._tier_for(initial)
        if robo_eyes is not None:
            robo_eyes.setEnergy(initial)

    def get(self):
        with self.lock:
            return self._energy

    def get_tier(self):
        with self.lock:
            return self._tier

    def _tier_for(self, energy):
        return min(self.tiers, max(0, int(energy * self.tiers)))

    def _apply(self, energy):
        self._energy = max(0.0, min(1.0, energy))
        if self.robo_eyes is not None:
            self.robo_eyes.setEnergy(self._energy)

    def set(self, energy):
        print('> [EnergyState] Setting energy to {}'.format(energy))
        with self.lock:
            self._apply(energy)
            self._tier = self._tier_for(self._energy)

    def start_draining(self):
        with self.lock:
            self._last_tick = pygame.time.get_ticks()
            self._draining = True

    def stop_draining(self):
        with self.lock:
            self._draining = False

    def gain(self, amount=None):
        amount = self.gain_per_completion if amount is None else amount
        with self.lock:
            self._apply(self._energy + amount)
            self._tier = self._tier_for(self._energy)

    def tick(self, current_time=None):
        """Advances drain based on elapsed time. Call once per frame from
        the main loop (e.g. via actions.update_energy()). Returns the new
        tier if it just dropped below the previous tier, else None."""
        current_time = pygame.time.get_ticks() if current_time is None else current_time
        with self.lock:
            if self._draining:
                dt = (current_time - self._last_tick) / 1000.0
                self._apply(self._energy - self.drain_per_second * dt)
            self._last_tick = current_time

            new_tier = self._tier_for(self._energy)
            dropped = new_tier if new_tier < self._tier else None
            self._tier = new_tier
            return dropped


class ReminderStore:
    def __init__(self, path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reminders.db")):
        self.path = path
        self.lock = threading.Lock()
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    due_at TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    triggered INTEGER NOT NULL DEFAULT 0,
                    recurrence_seconds INTEGER
                )"""
            )
            # migrate older databases: optional active window (local time) for when a reminder may fire
            columns = {row[1] for row in connection.execute("PRAGMA table_info(reminders)")}
            for column in ("active_days", "active_start", "active_end"):
                if column not in columns:
                    connection.execute(f"ALTER TABLE reminders ADD COLUMN {column} TEXT")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=10)

    COLUMNS = "id, title, due_at, completed, recurrence_seconds, active_days, active_start, active_end"

    def create(self, title, due_at, recurrence_seconds=None, active_days=None, active_start=None, active_end=None):
        # push the due time forward into the active window, if one is set
        due_at = next_in_window(due_at, active_days, active_start, active_end)
        days_text = ",".join(str(day) for day in active_days) if active_days is not None else None
        with self.lock, self._connect() as connection:
            print('+ Adding Reminder {} - due at {}{}{}'.format(
                title, due_at,
                f' (recurring every {recurrence_seconds}s)' if recurrence_seconds else '',
                f' (active days {days_text}, {active_start or "any"}-{active_end or "any"})' if days_text or active_start else ''
            ))
            cursor = connection.execute(
                "INSERT INTO reminders (title, due_at, recurrence_seconds, active_days, active_start, active_end) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (title, due_at, recurrence_seconds, days_text, active_start, active_end),
            )
            reminder_id = cursor.lastrowid
        return self.get(reminder_id)

    def get(self, reminder_id):
        with self._connect() as connection:
            row = connection.execute(
                f"SELECT {self.COLUMNS} FROM reminders WHERE id = ?",
                (reminder_id,),
            ).fetchone()
        return self._as_dict(row) if row else None

    def list(self):
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT {self.COLUMNS} FROM reminders "
                "WHERE completed = 0 ORDER BY due_at"
            ).fetchall()
        return [self._as_dict(row) for row in rows]

    def complete(self, reminder_id):
        original = self.get(reminder_id)
        with self.lock, self._connect() as connection:
            connection.execute(
                "UPDATE reminders SET completed = 1 WHERE id = ?",
                (reminder_id,),
            )

        completed_reminder = self.get(reminder_id)
        # for recurring reminders, create the next occurrence immediately after completing this one
        next_reminder = None
        if original is not None and original["recurrence_seconds"]:
            next_due = next_due_at(original["due_at"], original["recurrence_seconds"])
            next_reminder = self.create(
                original["title"], next_due, original["recurrence_seconds"],
                original["active_days"], original["active_start"], original["active_end"],
            )

        return completed_reminder, next_reminder

    def delete(self, reminder_id):
        """Delete a not-yet-completed reminder. For a recurring reminder, this
        cancels the whole series, since no future occurrence exists until this
        one completes."""
        with self.lock, self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM reminders WHERE id = ? AND completed = 0",
                (reminder_id,),
            )
        return cursor.rowcount > 0

    def due(self):
        now = utc_now().isoformat()
        with self.lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, title, due_at FROM reminders "
                "WHERE completed = 0 AND triggered = 0 AND due_at <= ?",
                (now,),
            ).fetchall()
            connection.executemany(
                "UPDATE reminders SET triggered = 1 WHERE id = ?",
                [(row[0],) for row in rows],
            )
        return [{"id": row[0], "title": row[1], "due_at": row[2]} for row in rows]

    @staticmethod
    def _as_dict(row):
        return {
            "id": row[0],
            "title": row[1],
            "due_at": row[2],
            "completed": bool(row[3]),
            "recurrence_seconds": row[4],
            "active_days": [int(day) for day in row[5].split(",")] if row[5] else None,
            "active_start": row[6],
            "active_end": row[7],
        }



@dataclass
class ToastState:
    active_reminder: dict | None = None
    pending_reminders: list = field(default_factory=list)
    toast_started: int = 0
    toast_completed: bool = False
    happy_until: int = 0
    flash_toast: dict | None = None
    flash_started: int = 0

class WeatherState:
    """Thread-safe weather cache. Unlike MoodState, this never touches pygame
    objects directly, so both the fetch thread and main thread may call it."""

    def __init__(self):
        self.lock = threading.Lock()
        self._condition = None   # e.g. "clear", "cloudy", "rain", "snow", "storm"
        self._temp_f = None
        self._updated_at = None

    def set(self, condition, temp_f):
        with self.lock:
            self._condition = condition
            self._temp_f = temp_f
            self._updated_at = utc_now()

    def get(self):
        with self.lock:
            return {
                "condition": self._condition,
                "temp_f": self._temp_f,
                "updated_at": self._updated_at,
            }

@dataclass
class PanelState:
    open: bool = False
    toggle_started: int = 0
    reminders: list = field(default_factory=list)

@dataclass
class BlurbState:
    text: str = ""
    corner: str = "top-left"
    started: int = 0
    revealed_chars: int = 0
    finished_typing_at: int | None = None
    active: bool = False