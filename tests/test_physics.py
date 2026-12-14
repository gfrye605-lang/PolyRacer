"""Headless vehicle and gate regressions. Distances in metres, times in seconds."""

import unittest

from racer.physics import DT, GRAVITY, HALF_WIDTH, Controls, Race
from racer.tracks import make_track


def course(middle: str = "straight"):
    return make_track(
        [
            {"type": "straight", "length": 230, "checkpoint": True},
            {"type": middle},
            {"type": "straight", "length": 120},
        ]
    )


def drive(race, controls, ticks):
    for _ in range(ticks):
        race.step(controls)


class Dynamics(unittest.TestCase):
    def setUp(self):
        self.race = Race(course())

    def test_speed_coasting_braking_reverse_and_weight_transfer(self):
        c = self.race.car
        drive(self.race, Controls(throttle=1), 360)
        self.assertGreater(c.pitch, 0)
        initial = c.speed
        drive(self.race, Controls(), 60)
        self.assertTrue(0.85 * initial < c.speed < initial)
        drive(self.race, Controls(brake=1), 60)
        self.assertLess(c.pitch, 0)
        self.assertTrue(0 < c.speed < initial - 12)
        drive(self.race, Controls(brake=1), 180)
        s = c.s
        drive(self.race, Controls(brake=1), 60)
        self.assertLess(c.speed, 0)
        self.assertLess(c.s, s)

    def test_drift_reduces_rear_grip_and_increases_slip(self):
        sliding = Race(self.race.track)
        for race in (self.race, sliding):
            race.car.speed = 35
            drive(race, Controls(steer=0.3, throttle=1, drift=race is sliding), 120)
            self.assertLess(race.car.roll, 0)
            self.assertGreater(race.car.offset, 0)
            self.assertEqual(race.crashes, 0)
        self.assertLess(sliding.car.grip, self.race.car.grip)
        self.assertGreater(abs(sliding.car.slip), 2 * abs(self.race.car.slip))
        self.assertGreater(sliding.car.heading, self.race.car.heading)

    def test_banked_corner_changes_load_and_lateral_motion(self):
        flat, bank = Race(course("right")), Race(course("bank_right"))
        for race in (flat, bank):
            race.car.s = 229
            race.car.speed = 35
            drive(race, Controls(steer=0.3, throttle=1), 120)
            self.assertTrue(race.car.grounded)
        self.assertGreater(bank.car.load, flat.car.load)
        self.assertGreater(bank.car.offset, flat.car.offset)

    def test_jump_ballistic_flight_and_landing(self):
        race = Race(course("jump"))
        c = race.car
        for _ in range(1200):
            race.step(Controls(throttle=1))
            if not c.grounded:
                break
        self.assertFalse(c.grounded)
        self.assertGreater(c.vertical, 5)
        v, speed = c.vertical, c.speed
        drive(race, Controls(throttle=1, steer=1), 45)
        self.assertGreater(c.height, 1)
        self.assertEqual(c.grip, 0)
        self.assertAlmostEqual(c.vertical, v - GRAVITY * DT * 45, places=3)
        self.assertAlmostEqual(c.heading, 0, places=3)
        self.assertLess(c.speed, speed)
        drive(race, Controls(throttle=1), 1000)
        self.assertTrue(c.grounded)
        self.assertTrue(race.finished)
        self.assertEqual(race.landings, 1)
        self.assertGreater(race.impact, 5)

    def test_missing_jump_requires_respawn_without_clock_rewind(self):
        race = Race(course("jump"))
        race.car.s = 229
        race.car.speed = 25
        drive(race, Controls(), 600)
        self.assertTrue(race.failed)
        elapsed = race.time
        race.step(Controls(throttle=1))
        self.assertEqual(race.time, elapsed)
        race.respawn()
        self.assertEqual(race.time, elapsed)
        self.assertFalse(race.failed)
        self.assertEqual(race.respawns, 1)
        self.assertEqual(race.car.s, race.track.checkpoints[0])
        self.assertTrue(0 < race.car.speed <= 25)
        drive(race, Controls(throttle=1), 1200)
        self.assertTrue(race.finished)

    def test_loop_needs_contact_force_to_hold_inversion(self):
        race = Race(course("loop"))
        inverted = False
        for _ in range(2400):
            race.step(Controls(throttle=1))
            if race.track.frame(race.car.s).up.z < -0.95:
                inverted = True
                self.assertTrue(race.car.grounded)
                self.assertGreater(race.car.load, 0)
            if race.finished:
                break
        self.assertTrue(inverted and race.finished)
        coasting = Race(race.track)
        coasting.car.s = 229
        coasting.car.speed = 50
        drive(coasting, Controls(), 700)
        self.assertFalse(coasting.car.grounded)
        self.assertTrue(coasting.failed)

    def test_barrier_normal_restitution_friction_and_wrecks(self):
        for incoming in (10.0, 34.0):
            race = Race(self.race.track)
            c = race.car
            edge = race.track.width / 2 - HALF_WIDTH
            c.offset = edge
            c.speed = 30
            c.lateral = incoming
            race.step(Controls())
            self.assertEqual(c.offset, edge)
            self.assertTrue(-incoming < c.lateral < 0)
            self.assertLess(c.speed, 29)
            self.assertEqual(race.crashes, 1)
            self.assertEqual(race.failed, incoming > 30)


class Gates(unittest.TestCase):
    def setUp(self):
        self.race = Race(
            make_track(
                [
                    {"type": "straight", "length": 20, "checkpoint": True},
                    {"type": "straight", "length": 40, "checkpoint": True},
                    {"type": "straight", "length": 60},
                ]
            )
        )

    def test_ordered_gates_and_exact_finish_tick(self):
        seen = []
        for i in range(1200):
            self.race.step(Controls(throttle=1))
            if not seen or self.race.checkpoint != seen[-1]:
                seen.append(self.race.checkpoint)
            if self.race.finished:
                break
        self.assertEqual(seen, [0, 1, 2])
        self.assertTrue(self.race.finished)
        self.assertEqual(self.race.time, (i + 1) * DT)
        self.race.step(Controls())
        self.race.respawn()
        self.assertEqual(self.race.ticks, i + 1)
        self.assertEqual(self.race.car.s, self.race.track.length)

    def test_out_of_order_finish_is_invalid(self):
        self.race.car.s = self.race.track.length - 0.01
        self.race.car.speed = 40
        self.race.step(Controls())
        self.assertFalse(self.race.finished)
        self.assertTrue(self.race.failed)

    def test_reverse_crossing_cannot_earn_extra_checkpoints(self):
        c = self.race.car
        c.s = 19.9
        c.speed = 20
        self.race.step(Controls())
        self.assertEqual(self.race.checkpoint, 1)
        c.speed = -20
        self.race.step(Controls())
        self.assertLess(c.s, 20)
        c.speed = 20
        self.race.step(Controls())
        self.assertGreater(c.s, 20)
        self.assertEqual(self.race.checkpoint, 1)
