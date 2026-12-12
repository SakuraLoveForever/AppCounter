"""Tray setup failure is observable without registering a real system tray icon."""
import unittest
from unittest.mock import patch

from ui.tray import TrayController


class BrokenIcon:
    def __init__(self, *args, **kwargs):
        self.stopped = False

    @property
    def visible(self):
        return False

    @visible.setter
    def visible(self, value):
        raise OSError("shell-unavailable")

    def run(self, setup):
        setup(self)

    def stop(self):
        self.stopped = True


class TrayTests(unittest.TestCase):
    def test_setup_failure_publishes_error_and_never_claims_ready(self):
        events = []
        tray = TrayController(lambda *args: events.append(args))
        with patch("pystray.Icon", BrokenIcon):
            tray.start()
            tray.thread.join(2)
        self.assertFalse(tray.thread.is_alive())
        self.assertFalse(tray.ready)
        self.assertEqual(events, [("tray_error", "shell-unavailable")])
        tray.stop()
        self.assertTrue(tray.icon.stopped)


if __name__ == "__main__":
    unittest.main()
