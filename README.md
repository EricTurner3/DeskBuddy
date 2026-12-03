# DeskBuddy

<img src="./images/default.png" width="25%" alt="Default Mood">
<img src="./images/reminder.png" width="25%" alt="Angry Mood"> <br/>
<img src="./images/happy.png" width="25%" alt="Happy Mood">
<img src="./images/tired.png" width="25%" alt="Tired Mood">

Desk Buddy is a python based application meant for raspberry pi with a touch screen. It features:
- robotic eyes via a modified [RoboEyes](https://github.com/sofianhw/RoboEyes) library for visuals
- an API to send reminders, or modify DeskBuddy's default mood
- a status bar with current time and weather
- sound effects for new notifications, or DeskBuddy's movements
- energy bar for tracking outstanding due reminders and completion of reminders
---

## Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/EricTurner3/DeskBuddy.git
   ```
2. Install required dependencies:
   ```bash
   pip install pygame # or pygame-ce
   ```
3. Run:
   ```bash
   python main.py
   # use this on linux with no desktop to spawn GUI just for this app
   xinit /usr/bin/python3 /opt/DeskBuddy/main.py
   ```
4. For upgrading, load into the folder and run `git fetch --all && git reset --hard origin/main` to pull latest changes. This will discard any local changes you made!
---


## Dashboard

While `main.py` is running, open `http://<deskbuddy-ip>:8765/dashboard` from any
browser on your network to add, complete and delete reminders, change the face's
mood, and test controller rumble. The page lives in `web/dashboard.html` and is
re-read on each request, so edits show up on refresh without restarting.

---

## API Reference

When `main.py` is running, a local reminder API listens on `0.0.0.0:8765`.
Reminders are stored locally in `reminders.db` and due reminders appear as an animated
toast at the bottom of the display.

### Reminder API

Create a reminder with an ISO-8601 timestamp (UTC is assumed when no timezone
is included):

```bash
curl -X POST http://127.0.0.1:8765/reminders \
   -H 'Content-Type: application/json' \
   -d '{"title":"Take out the trash","due_at":"2026-08-28T18:00:00Z"}'
```

For quick integrations, use a delay in seconds instead:

```bash
curl -X POST http://127.0.0.1:8765/reminders \
   -H 'Content-Type: application/json' \
   -d '{"title":"Drink water","delay_seconds":3600}'
```

To limit when a reminder fires, add an active window in DeskBuddy's local time.
Any due time outside it is pushed to the next opening, so this one fires hourly
9am–4pm on weekdays, then jumps from Friday 4pm to Monday 9am:

```bash
curl -X POST http://127.0.0.1:8765/reminders \
   -H 'Content-Type: application/json' \
   -d '{"title":"Drink water","due_at":"2026-12-07T09:00:00-05:00","recurrence_seconds":3600,
        "active_days":["mon","tue","wed","thu","fri"],"active_start":"09:00","active_end":"16:00"}'
```

- `GET /reminders` lists incomplete reminders ordered by due time.
- `POST /reminders/{id}/complete` completes a reminder through the API.

The green checkmark on the toast (or the controller's A button) completes the
reminder and makes the eyes happy briefly before returning them to the default mood.

### Controller

If a known controller (listed by USB vendor/product id in `KNOWN_CONTROLLERS`
in `core/controller.py`) is plugged in, it vibrates when a reminder goes off,
and pressing **A** completes the reminder on screen.

```bash
# list connected controllers with their vid:pid, test-rumble a known one,
# and print the names of buttons you press for 10 seconds
python -m core.controller

# trigger a rumble while main.py is running ("test" or "reminder")
curl -X POST http://127.0.0.1:8765/rumble \
   -H 'Content-Type: application/json' \
   -d '{"pattern":"reminder"}'
```

On Linux the user running DeskBuddy needs read/write access to the controller's
`/dev/input/event*` device (usually via the `input` group) for rumble to work.

---

## License

This project is licensed under the **GNU General Public License (GPL)**.

---

## Credits

- [RoboEyes](https://github.com/sofianhw/RoboEyes) - a python implementation using Pygame to create robotic eyes. 
    - this serves as the base for the animations, I made a few tweaks for DeskBuddy!
- Sounds
    - Focus 7.wav by theplax -- https://freesound.org/s/624927/ -- License: Attribution 4.0 
    - Focus 12.wav by theplax -- https://freesound.org/s/624916/ -- License: Attribution 4.0
    - Nikon D5200 Shutter Dial by mitkonikov -- https://freesound.org/s/400594/ -- License: Creative Commons 0