"""Checks use real physics and private, disposable model directories."""

import json
import math
import tempfile
import unittest
from pathlib import Path

from racer.learning import Learner, RANGE, observe
from racer.physics import Controls, Race
from racer.tracks import builtin_tracks, make_track


def drive(agent: Learner, training: bool) -> Race:
    race = Race(agent.track)
    agent.begin(training)
    while not agent.done:
        if race.ticks % 6 == 0:
            controls = agent.act(race)
        race.step(controls)
        agent.update(race)
    agent.end(race)
    return race


class LearningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = builtin_tracks()[0]
        cls.straight = make_track(
            [
                {"type": "straight", "checkpoint": True, "length": 200},
                {"type": "straight"},
            ]
        )

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.agent = Learner(self.track, self.root)

    def test_lane_sensor_and_feedback(self):
        race = Race(self.straight)
        race.car.offset = 2
        race.car.speed = 30
        obs = observe(race)
        self.assertAlmostEqual(obs.rays[-1], obs.right * math.sqrt(2))
        self.assertAlmostEqual(obs.rays[0], obs.left * math.sqrt(2))
        self.assertEqual(obs.rays[2], RANGE)
        self.assertEqual(obs.checkpoint_distance, 200)
        self.assertAlmostEqual(obs.checkpoint_direction.length(), 1, places=6)
        self.assertLess(self.agent.act(race).steer, 0)
        race.step(Controls(steer=0.1, throttle=0.8))
        self.assertEqual(observe(race).previous, race.controls)
        race.car.offset = -2
        self.assertGreater(self.agent.act(race).steer, 0)

    def test_approaching_finish_has_finite_steering(self):
        race = Race(self.track)
        race.car.s = self.track.length - 0.1
        race.car.speed = 65
        self.assertTrue(math.isfinite(self.agent.act(race).steer))

    def test_no_reward_farming(self):
        race = Race(self.straight)
        ai = Learner(self.straight, self.root)
        race.car.s = 210
        race.checkpoint = 1
        ai.update(race)
        high = ai.reward
        self.assertGreater(high, 240)
        race.car.s = 190
        ai.update(race)
        race.car.s = 210
        ai.update(race)
        self.assertLess(ai.reward, high)
        race.crashes += 1
        ai.update(race)
        self.assertLess(ai.reward, high - 30)

    def test_stalling_records_one_failure(self):
        race = Race(self.track)
        self.agent.begin(True)
        for _ in range(600):
            race.step(Controls())
            self.agent.update(race)
            if self.agent.done:
                break
        self.assertTrue(self.agent.done)
        self.assertLess(self.agent.reward, 0)
        self.assertFalse(self.agent.end(race))
        self.assertFalse(self.agent.end(race))
        stats = Learner(self.track, self.root).stats
        self.assertEqual(stats.failed, 1)
        self.assertIsNone(stats.best)
        self.assertIsNone(stats.average)
        self.assertEqual(stats.duration, race.time)

    def test_finish_reward_above_all_incomplete_attempts(self):
        # Simulate many impacts to stress the lower bound for valid finishes.
        race = Race(self.straight)
        ai = Learner(self.straight, self.root)
        race.crashes = 200
        while not ai.done:
            race.step(Controls(throttle=1))
            ai.update(race)
        self.assertTrue(race.finished)
        self.assertGreater(ai.reward, race.track.length + 40 * len(race.track.checkpoints) + 100)

    def test_evolution_improves_and_replays_best_after_reload(self):
        initial = drive(self.agent, True)
        self.assertTrue(initial.finished)
        self.agent.begin(True)
        self.assertNotEqual(self.agent.policy, self.agent.elite)
        faster = drive(self.agent, True)
        self.assertTrue(faster.finished)
        self.assertLess(faster.time, initial.time)
        resumed = Learner(self.track, self.root)
        self.assertEqual(self.agent.stats, resumed.stats)
        self.assertAlmostEqual(resumed.stats.average, (initial.time + faster.time) / 2)
        self.assertEqual(len(resumed.stats.history), 2)
        self.assertTrue(resumed.stats.history[-1]["success"])
        self.assertEqual(resumed.stats.best, faster.time)
        replay = drive(resumed, False)
        self.assertTrue(replay.finished)
        self.assertEqual(replay.ticks, faster.ticks)
        self.assertEqual(self.agent.stats, resumed.stats)
        self.agent.begin(True)
        resumed.begin(True)
        self.assertEqual(self.agent.policy, resumed.policy)
        self.assertIsNot(resumed.policy, resumed.elite)
        champion = resumed.elite
        failed = Race(self.track)
        failed.failed = True
        resumed.update(failed)
        resumed.end(failed)
        self.assertEqual(Learner(self.track, self.root).elite, champion)

    def test_slot_separation_reset_and_exploration(self):
        self.agent.exploration = 0
        self.agent.save()
        self.agent.model = "B"
        self.assertFalse(self.agent.load())
        self.assertGreater(self.agent.exploration, 0)
        self.agent.reset()
        self.agent.model = "A"
        self.assertTrue(self.agent.load())
        self.assertEqual(self.agent.exploration, 0)
        self.agent.stats.attempts = 1
        self.agent.begin(True)
        self.assertEqual(self.agent.elite, self.agent.policy)
        self.assertGreater(Learner(self.straight, self.root).exploration, 0)

    def test_corrupt_telemetry_rejected(self):
        self.agent.save()
        data = json.loads(self.agent.path.read_text())
        data["stats"]["history"] = [{"reward": "bad"}]
        data["stats"].update(attempts=1, failed=1)
        self.agent.path.write_text(json.dumps(data))
        with self.assertLogs("racer.learning", level="WARNING"):
            self.assertFalse(self.agent.load())
        self.assertEqual(self.agent.stats.attempts, 0)
