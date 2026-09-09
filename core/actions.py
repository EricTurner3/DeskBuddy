"""
Actions
This module is called by the main game loop, typically after processing events, to advance the state
"""
import pygame
from datetime import timedelta
from utils.helper import utc_now, parse_due_at
import core.events as ev

def list_reminders(store):
    """Returns a list of all reminders, sorted by due_at ascending."""
    return store.list()

