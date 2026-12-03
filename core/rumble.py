"""
Rumble
Detects a known game controller (fingerprinted by USB vendor/product id) and
plays vibration patterns on it. Hotplug-safe: feed it pygame events and it
will pick the controller up / drop it as it's plugged in or removed.

Run directly to list connected controllers and test the rumble:
    python -m core.rumble
"""
import pygame

# (vendor_id, product_id) -> friendly name
KNOWN_CONTROLLERS = {
    (0x0E6F, 0x0213): "PDP Xbox 360 Afterglow",
}

# each step is (low_freq_strength, high_freq_strength, on_ms, off_ms)
PATTERNS = {
    "reminder": [(0.8, 0.8, 250, 150), (0.8, 0.8, 250, 150), (1.0, 1.0, 600, 0)],
    "test": [(0.6, 0.6, 400, 0)],
}


def fingerprint(joystick):
    """Returns (vendor_id, product_id) parsed from the SDL joystick GUID.
    GUID layout: bus(2) crc(2) vendor(2) 0(2) product(2) 0(2) ..., little-endian."""
    guid = joystick.get_guid()
    try:
        vendor = int(guid[10:12] + guid[8:10], 16)
        product = int(guid[18:20] + guid[16:18], 16)
    except ValueError:
        return None
    return vendor, product


class RumbleController:
    def __init__(self, known=KNOWN_CONTROLLERS):
        self.known = known
        self.joystick = None
        self._steps = []
        self._next_step_at = 0

    def handle_event(self, event):
        """Call with every pygame event; tracks controller connect/disconnect."""
        if event.type == pygame.JOYDEVICEADDED and self.joystick is None:
            joystick = pygame.joystick.Joystick(event.device_index)
            if fingerprint(joystick) in self.known:
                self.joystick = joystick
                print('* Rumble controller connected: {}'.format(joystick.get_name()))
        elif event.type == pygame.JOYDEVICEREMOVED and self.joystick is not None:
            if event.instance_id == self.joystick.get_instance_id():
                print('* Rumble controller disconnected')
                self.joystick = None
                self._steps = []

    @property
    def connected(self):
        return self.joystick is not None

    def play(self, pattern="reminder"):
        """Starts a named pattern; returns False if no controller or unknown pattern."""
        if self.joystick is None or pattern not in PATTERNS:
            return False
        self._steps = list(PATTERNS[pattern])
        self._next_step_at = 0
        self.update()
        return True

    def stop(self):
        self._steps = []
        if self.joystick is not None:
            self.joystick.stop_rumble()

    def update(self):
        """Advances the active pattern; call once per frame."""
        if not self._steps or self.joystick is None:
            return
        now = pygame.time.get_ticks()
        if now < self._next_step_at:
            return
        low, high, on_ms, off_ms = self._steps.pop(0)
        self.joystick.rumble(low, high, on_ms)
        self._next_step_at = now + on_ms + off_ms


if __name__ == "__main__":
    pygame.init()
    rumbler = RumbleController()
    for event in pygame.event.get():
        rumbler.handle_event(event)

    for index in range(pygame.joystick.get_count()):
        joystick = pygame.joystick.Joystick(index)
        ids = fingerprint(joystick)
        match = "known" if ids in KNOWN_CONTROLLERS else "unknown"
        vid_pid = "{:04x}:{:04x}".format(*ids) if ids else "?"
        print("[{}] {} (vid:pid {}, guid {}) - {}".format(index, joystick.get_name(), vid_pid, joystick.get_guid(), match))

    if not rumbler.play("reminder"):
        print("No known controller connected; add its vid:pid to KNOWN_CONTROLLERS.")
    else:
        end = pygame.time.get_ticks() + 2000
        while pygame.time.get_ticks() < end:
            pygame.event.pump()
            rumbler.update()
            pygame.time.wait(10)
        rumbler.stop()
