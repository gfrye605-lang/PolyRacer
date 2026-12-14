"""Check the real input, physics, replay and policy hand-off points."""

import json
import tempfile
import unittest
from pathlib import Path

from racer.ghosts import FIELDS, STRIDE, Replay
from racer.physics import DT, Controls
from racer.session import SPEEDS, Session, StepClock
from racer.tracks import make_track


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.track = make_track(
            [
                {"type": "straight", "length": 80, "checkpoint": True},
                {"type": "straight", "length": 80},
            ]
        )
        self.session = Session(self.track, self.root)

    def test_small_frame_budgets_preserve_fractional_ticks(self):
        for speed in SPEEDS:
            clock = StepClock()
            if speed is None:
                self.assertGreater(clock.budget(0, None), 1000)
            else:
                count = sum(clock.budget(1 / 144, speed) for _ in range(144))
                self.assertEqual(count, round(speed / DT))
        clock = StepClock()
        self.assertEqual(clock.budget(DT, 0.25), 0)
        self.assertEqual(clock.budget(DT, 0.5), 0)
        self.assertEqual(clock.budget(DT, 0.25), 1)

    def test_speed_changes_preserve_every_demo_sample_through_bank(self):
        bend = make_track(
            [
                {"type": "straight", "length": 80, "checkpoint": True},
                {"type": "bank_right", "angle": 60, "length": 120},
                {"type": "straight", "length": 80},
            ]
        )
        session = Session(bend, self.root)

        def simulate(speed):
            session.restart("Demonstration")
            clock = StepClock()
            for _ in range(5000):
                session.advance(clock.budget(1 / 60, speed))
                if session.over:
                    break
            self.assertTrue(session.race.finished)
            self.assertGreater(session.race.ticks, 500)
            return session.race.ticks, session.recording.samples, session.ai.reward

        normal = simulate(1)
        for speed in SPEEDS:
            with self.subTest(speed=speed):
                self.assertEqual(simulate(speed), normal)

    def test_deadline_does_not_consume_simulation_time(self):
        s = self.session
        s.restart("Learning")
        self.assertEqual(s.advance(10**6, deadline=-1), 0)
        self.assertEqual(s.race.ticks, 0)
        self.assertEqual(s.ai.stats.attempts, 0)

    def test_modes_restart_and_separate_rival_from_personal_best(self):
        s = self.session
        s.step()
        self.assertEqual(s.mode, "Manual")
        self.assertEqual(s.race.car.s, 0)
        s.restart("Learning")
        s.advance(1500)
        self.assertGreaterEqual(s.ai.stats.completed, 2)
        self.assertIsNotNone(s.rival.time)
        self.assertEqual(s.rival.time, s.ai.stats.best)
        attempts = s.ai.stats.attempts
        s.restart("Demonstration")
        self.assertEqual(s.race.time, 0)
        s.advance(2000, Controls(brake=1))
        self.assertTrue(s.race.finished)
        self.assertEqual(s.race.time, s.ai.stats.best)
        self.assertEqual(s.ai.stats.attempts, attempts)
        self.assertIsNone(s.personal.time)

        restored = Session(self.track, self.root)
        restored.restart("Competition")
        self.assertFalse(restored.automatic)
        self.assertEqual(restored.ghost.samples, s.rival.samples)
        restored.advance(120)
        self.assertEqual(restored.race.car.s, 0)
        self.assertGreater(restored.ghost.at(120).s, 0)
        restored.advance(2000, Controls(throttle=1))
        self.assertTrue(restored.race.finished)
        self.assertEqual(restored.personal.time, restored.race.time)
        self.assertIs(restored.ghost, restored.rival)
        restored.restart("Manual")
        self.assertIs(restored.ghost, restored.personal)
        with self.assertRaises(ValueError):
            restored.restart("unknown")

    def test_model_switch_and_reset_preserve_unrelated_ghosts(self):
        s = self.session
        s.advance(1200, Controls(throttle=1))
        s.restart("Learning")
        s.advance(800)
        self.assertIsNotNone(s.rival.time)
        self.assertFalse(s.select_model("B"))
        self.assertIsNone(s.rival.time)
        self.assertTrue(s.select_model("A"))
        self.assertIsNotNone(s.rival.time)
        s.reset_model()
        restored = Session(self.track, self.root)
        self.assertIsNone(restored.rival.time)
        self.assertEqual(restored.ai.stats.attempts, 0)
        self.assertIsNotNone(restored.personal.time)
        with self.assertRaises(ValueError):
            s.select_model("../outside")

    def test_respawn_excluded_and_slower_run_does_not_replace_record(self):
        s = self.session
        full = Controls(throttle=1)
        s.advance(480, full)
        self.assertEqual(s.race.checkpoint, 1)
        s.recover()
        s.advance(1200, full)
        self.assertTrue(s.race.finished)
        self.assertFalse(s.improved)
        self.assertFalse(s.path("player").exists())
        s.restart()
        s.advance(1200, full)
        self.assertTrue(s.improved)
        best = s.race.time
        s.restart()
        s.advance(1200, Controls(throttle=0.5))
        self.assertTrue(s.race.finished)
        self.assertGreater(s.race.time, best)
        self.assertFalse(s.improved)
        self.assertEqual(Session(self.track, self.root).personal.time, best)

    def test_replay_interpolation_and_final_partial_stride(self):
        s = self.session
        s.advance(1200, Controls(throttle=1))
        ghost = Replay.load(s.path("player"))
        self.assertEqual(ghost.samples, s.recording.samples)
        self.assertIsNone(ghost.at(-1))
        self.assertEqual(ghost.at(0).s, 0)
        self.assertAlmostEqual(ghost.at(3).s, (ghost.at(0).s + ghost.at(6).s) / 2, places=6)
        end = s.race.ticks
        self.assertEqual(ghost.at(end).s, self.track.length)
        if end % STRIDE > 1:
            self.assertLess(ghost.at(end - 1).s, self.track.length)
            self.assertGreater(ghost.at(end - 1).s, ghost.at(end - end % STRIDE).s)
        self.assertIsNone(ghost.at(end + 2))

    def test_reject_incomplete_or_malformed_replays(self):
        path = self.root / "ghost.json"
        with self.assertRaises(ValueError):
            Replay().save(path)
        sample = [0.0] * len(FIELDS)
        for data in (
            "{",
            json.dumps({"time": -1, "samples": [sample, sample]}),
            json.dumps({"time": 0.05, "samples": [sample, []]}),
            json.dumps({"time": 0.05, "samples": [sample, [float("nan")] * len(FIELDS)]}),
        ):
            path.write_text(data, encoding="utf8")
            with self.assertLogs(level="WARNING"):
                invalid = Replay.load(path)
            self.assertIsNone(invalid.time)
            self.assertIsNone(invalid.at(0))
