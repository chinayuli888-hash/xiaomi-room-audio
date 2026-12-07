"""Native route recovery with fake device controls."""
from pathlib import Path
import tempfile
import unittest

from native_route import NativeRoute, recover_native
from windows_audio import Endpoint, Level


class Volume:
    def __init__(self, level, journal):
        self.level = level
        self.journal = journal
        self.actions = []
        self.fail_scalar = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def read(self):
        return self.level

    def set_scalar(self, value):
        if self.fail_scalar:
            raise OSError("device rejected scalar")
        self.actions.append(("scalar", value))
        self.level = Level(value, self.level.muted)

    def set_muted(self, value):
        if not self.journal.is_file():
            raise AssertionError("save recovery record before changing mute")
        self.actions.append(("mute", value))
        self.level = Level(self.level.scalar, value)


class Audio:
    def __init__(self, journal, original):
        self.endpoint = Endpoint("original", "speakers")
        self.devices = {"original": Volume(original, journal),
                        "next": Volume(Level(.3, False), journal)}

    def default(self, role):
        return self.endpoint

    def volume(self, endpoint_id):
        return self.devices[endpoint_id]

    def level(self, endpoint_id):
        return self.devices[endpoint_id].read()


class NativeRouteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.journal = Path(temp.name) / "native-restore.json"

    def test_mutes_before_changing_scalar_and_recovers_only_original_device(self):
        original = Level(.4, False)
        win = Audio(self.journal, original)
        route = NativeRoute(win, self.journal)
        self.assertEqual(route.begin(Level(.079, False)), Level(.079, True))
        self.assertEqual(win.devices["original"].actions, [("mute", True), ("scalar", .079)])
        win.endpoint = Endpoint("next", "another output")
        with self.assertRaises(RuntimeError):
            route.check()
        self.assertTrue(recover_native(win, self.journal))
        self.assertEqual(win.devices["original"].level, original)
        self.assertEqual(win.devices["next"].actions, [])
        self.assertFalse(self.journal.exists())

    def test_external_unmute_ends_playback_without_remuting_on_restore(self):
        win = Audio(self.journal, Level(.4, True))
        route = NativeRoute(win, self.journal)
        route.begin(Level(.05, True))
        win.devices["original"].set_muted(False)
        with self.assertRaises(RuntimeError):
            route.check()
        recover_native(win, self.journal)
        self.assertEqual(win.devices["original"].level, Level(.4, False))

    def test_partial_start_can_recover_mute(self):
        win = Audio(self.journal, Level(.4, False))
        route = NativeRoute(win, self.journal)
        win.devices["original"].fail_scalar = True
        with self.assertRaises(OSError):
            route.begin(Level(.05, False))
        self.assertTrue(self.journal.exists())
        recover_native(win, self.journal)
        self.assertEqual(win.devices["original"].level, Level(.4, False))
