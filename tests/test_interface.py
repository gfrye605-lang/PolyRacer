"""Navigation and audio tests that don't open a window."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import pygame
from racer.storage import DEFAULTS, read_settings, write_json, clock
from racer.audio import Audio
from racer.controls import Input
from racer.physics import Controls


class InterfaceTests(unittest.TestCase):
    def test_saved_settings_do_not_trust_invalid_indexes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            write_json(path, {"paint": 3, "resolution": 9000, "camera": -1, "shake": "true"})
            settings = read_settings(path.parent)
            self.assertEqual(settings, dict(DEFAULTS, paint=3))
            path.write_text("{invalid", encoding="utf8")
            self.assertEqual(read_settings(path.parent), DEFAULTS)

    def test_rounding_clock_at_minute_boundary(self):
        self.assertEqual(clock(59.99999), "01:00.000")
        self.assertEqual(clock(None), "--:--.---")

    def test_menu_bindings_do_not_trigger_drift_or_acceleration(self):
        base = Mock(buttonThrowers=[])
        base.devices.getDevices.return_value = []
        app = SimpleNamespace(
            base=base, screen="race", panel="lab", key=Mock(), click=Mock(), type_char=Mock()
        )
        controls = Input(app)
        controls.down("pad-face_a")
        app.key.assert_called_with("enter")
        controls.down("arrow_up")
        self.assertEqual(controls.read(), Controls())
        app.panel = ""
        controls.down("arrow_up")
        controls.down("pad-face_a")
        self.assertEqual(controls.read(), Controls(throttle=1, drift=True))

    @patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"})
    def test_mixer_loops_and_muting(self):
        settings = DEFAULTS.copy()
        audio = Audio(settings)
        self.addCleanup(audio.stop)
        self.assertTrue(audio.enabled)
        race = SimpleNamespace(
            car=SimpleNamespace(speed=50, slip=6, grounded=True), controls=Controls(throttle=1)
        )
        for name, sound in audio.sounds.items():
            audio.play(name)
            self.assertGreater(sound[1].get_length(), 0)
        audio.update(race, True)
        self.assertTrue(any(ch.get_volume() > 0 for ch in audio.channels[:-2]))
        self.assertGreater(audio.channels[-1].get_volume(), 0)
        settings["engine"] = 0
        audio.update(race, True)
        self.assertFalse(any(ch.get_volume() > 0 for ch in audio.channels[:-2]))
        audio.update(race, False)
        self.assertEqual(sum(ch.get_volume() for ch in audio.channels), 0)
        self.assertTrue(pygame.mixer.get_busy())
