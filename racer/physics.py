"""Deterministic arcade dynamics on a 3D road ribbon.

Coordinates are arc length along the reference line, distance right and height
above the road. Velocities are physical m/s in that moving orthonormal basis,
not rates of change of the coordinates. Rotating *velocity* into the next
frame, on the ground and in flight, preserves world momentum through turns,
banks and vertical loops. No scene graph or wall clock is involved.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import atan2, cos, sin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .tracks import Frame, Track

DT = 1 / 120
GRAVITY = 15.0  # m/s², tuned for short arcade jumps
HALF_WIDTH = 0.95
RAIL_HEIGHT = 0.8
WRECK_SPEED = 29.0  # m/s perpendicular to a guardrail


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def max_yaw(speed: float) -> float:
    """Full-lock yaw in rad/s before tire slip and handbrake effects."""
    v = abs(speed)
    return min(0.14 * v, 1.5, 36.0 / max(1.0, v))


@dataclass(slots=True)
class Controls:
    steer: float = 0.0
    throttle: float = 0.0
    brake: float = 0.0
    drift: bool = False


@dataclass(slots=True)
class Car:
    s: float = 0
    offset: float = 0
    height: float = 0
    speed: float = 0
    lateral: float = 0
    vertical: float = 0
    heading: float = 0
    yaw_rate: float = 0
    steer: float = 0
    grip: float = 1
    grounded: bool = True
    roll: float = 0
    pitch: float = 0
    roll_rate: float = 0
    pitch_rate: float = 0
    load: float = 1
    slip: float = 0
    airtime: float = 0


def _drive(c: Car, u: Controls, road: Frame) -> None:
    """Integrate drivetrain, lateral tire forces and yaw in the vehicle frame."""
    c.steer += _clamp(_clamp(u.steer, -1, 1) - c.steer, -5 * DT, 5 * DT)
    co, si = cos(c.heading), sin(c.heading)
    v = co * c.speed + si * c.lateral
    c.slip = co * c.lateral - si * c.speed
    # Quadratic air drag acts even when the tires leave the surface.
    drag = 0.0031 * abs(v)
    drive, side = -drag * v, -drag * c.slip
    if c.grounded:
        brake = _clamp(u.brake, 0, 1)
        throttle = _clamp(u.throttle, 0, 1)
        sliding = u.drift and abs(v) > 5
        # Heavy braking pitches weight forward, unloading the driven rear
        # axle. The handbrake trades rear tire grip for turn-in.
        rear = _clamp(1.0 + 1.6 * c.pitch, 0.82, 1.0)
        drive += throttle * (28 if v < -0.2 else 13.8 * rear)
        drive -= brake * (26 if v > 0.2 else max(0.0, 9.0 + 0.52 * v))
        drive -= _clamp(v / DT, -0.35, 0.35)
        if sliding:
            drive -= _clamp(v, -4, 4)

        # Combined slip approximation. Suspension load, roll and use of the
        # friction budget for braking affect available lateral acceleration.
        load_factor = _clamp(1 + 0.22 * (c.load - 1), 0.72, 1.12)
        budget = load_factor * (1 - 0.19 * brake**2 - 0.36 * abs(c.roll))
        c.grip = budget * (0.65 if sliding else 1)
        limit = 30.0 * c.grip
        tire = _clamp(-c.slip * (5.2 if sliding else 16.0), -limit, limit)
        side += tire

        target = c.steer * max_yaw(v) * (1 if v >= 0 else -1)
        target *= 1.4 if sliding else 1
        # Tendency to align with travel at large slip angles.
        slip = c.slip * (1 if v >= 0 else -1)
        target += (0.065 if sliding else 0.15) * (slip - _clamp(slip, -2.2, 2.2))
        c.yaw_rate += (target - c.yaw_rate) * (14 * DT)

        # Two damped sprung-body modes. Angles feed back into the tire and
        # drivetrain calculations above. Positive pitch is nose-up.
        c.pitch_rate += DT * (0.58 * drive - 180 * c.pitch - 20 * c.pitch_rate)
        c.roll_rate += DT * (-0.58 * tire - 185 * c.roll - 21 * c.roll_rate)
    else:
        c.grip = 0
        c.yaw_rate *= 1 - DT * 0.5
        c.pitch_rate += DT * (-0.6 - 2.7 * c.pitch_rate)
        c.roll_rate *= 1 - DT * 2

    c.pitch = _clamp(c.pitch + c.pitch_rate * DT, -0.7, 0.7)
    c.roll = _clamp(c.roll + c.roll_rate * DT, -0.45, 0.45)
    c.heading += c.yaw_rate * DT
    c.speed += DT * (co * drive - si * side - GRAVITY * road.forward.z)
    c.lateral += DT * (si * drive + co * side - GRAVITY * road.right.z)
    c.vertical -= DT * (GRAVITY * road.up.z + (0.0018 * v * v if c.grounded else 0))


class Race:
    """One attempt. Every input source advances exactly one tick per step."""

    def __init__(self, track: Track):
        self.track = track
        self.car = Car()
        self.controls = Controls()
        self.ticks = self.checkpoint = self.crashes = self.respawns = 0
        self.finished = self.failed = False
        self.landings = 0
        self.impact = 0.0
        self._gate_speed = 0.0
        self._wall_tick = -100

    @property
    def time(self) -> float:
        return self.ticks * DT

    def respawn(self) -> None:
        """Restore a valid checkpoint crossing, never rewind the clock."""
        if self.finished:
            return
        s = self.track.checkpoints[self.checkpoint - 1] if self.checkpoint else 0
        self.car = Car(s=s, speed=self._gate_speed)
        self.controls = Controls()
        self.failed = False
        self.respawns += 1

    def step(self, controls: Controls) -> None:
        if self.finished or self.failed:
            return
        self.controls = controls
        self.ticks += 1
        c = self.car
        previous = c.s
        road = self.track.frame(previous)
        _drive(c, controls, road)

        # A tighter line covers less distance per metre of centreline. Limit
        # the Jacobian near singularities, e.g. falling inside a small loop.
        metric = 1 - (road.curve * cos(road.bank) * c.offset + road.vertical_curve * c.height)
        ds = c.speed * DT / _clamp(metric, 0.55, 1.55)
        c.s = _clamp(previous + ds, 0, self.track.length)
        surface = self.track.frame(c.s)
        self._move(road, surface)
        self._collide(surface)
        if self.failed:
            return

        gates = self.track.checkpoints
        final = self.checkpoint == len(gates)
        gate = self.track.length if final else gates[self.checkpoint]
        if c.s >= gate:
            if (
                previous >= gate
                or surface.gap
                or c.height > 8
                or abs(c.offset) > self.track.width * 0.5 - HALF_WIDTH
            ):
                self.failed = True
            elif final:
                self.finished = True
            else:
                self.checkpoint += 1
                self._gate_speed = _clamp(c.speed, 0, 40)

    def _move(self, before: Frame, after: Frame) -> None:
        c = self.car
        # Use the actual basis instead of subtracting Euler angles. It is
        # well-defined upside down, through bank transitions, and at ±pi.
        velocity = before.forward * c.speed + before.right * c.lateral + before.up * c.vertical
        old_lateral, old_vertical = c.lateral, c.vertical
        c.speed = velocity.dot(after.forward)
        c.lateral = velocity.dot(after.right)
        c.vertical = velocity.dot(after.up)
        alignment = before.forward.dot(after.forward)
        c.heading -= atan2(before.right.dot(after.forward), alignment)
        c.heading = _clamp(c.heading, -1.45, 1.45)
        c.offset += 0.5 * (old_lateral + c.lateral) * DT

        if after.gap or not c.grounded or c.vertical > 0.015:
            c.height += 0.5 * (old_vertical + c.vertical) * DT
            c.pitch = _clamp(c.pitch - atan2(before.up.dot(after.forward), alignment), -0.7, 0.7)
            c.airtime += DT
            c.grounded = False
            c.load = 0
            if after.gap or c.height > 0:
                return

        if not c.grounded:
            self.landings += 1
            self.impact = abs(c.vertical)
            if c.height < -0.4 or self.impact > 26:
                self.failed = True
                return
            # Damping on touchdown dissipates vertical energy. Hard landings
            # compress the nose and scrub some longitudinal speed.
            c.pitch_rate -= 0.065 * self.impact
            c.speed *= 1 - max(0, self.impact - 5) * 0.009
        c.load = min(6.0, max(0, -c.vertical / (GRAVITY * DT)))
        c.vertical = c.height = c.airtime = 0
        c.grounded = True

    def _collide(self, road: Frame) -> None:
        c = self.car
        if c.s <= 0 and c.speed < 0:
            c.speed = 0
        limit = self.track.width * 0.5 - HALF_WIDTH
        if (
            c.height < -1
            or c.height > 40
            or (road.up.z < -0.1 and c.height > 4.5)
            or abs(c.offset) > limit + 3
        ):
            self.failed = True
            return
        if abs(c.offset) <= limit or c.height > RAIL_HEIGHT or road.gap:
            return
        side = 1 if c.offset > 0 else -1
        c.offset = side * limit
        hit = c.lateral * side
        if hit <= 0:
            return
        if hit > WRECK_SPEED or (hit > 1 and self.ticks - self._wall_tick > 24):
            self.crashes += 1
            self._wall_tick = self.ticks
        if hit > WRECK_SPEED:
            self.failed = True
        # Normal restitution and tangential friction. Continuous wall riding
        # dissipates speed even at a shallow angle.
        c.lateral *= -0.25
        c.speed *= max(0.18, 1 - 0.024 * hit - 0.9 * DT)
        c.heading *= 0.34
        c.yaw_rate *= 0.3
        c.roll_rate += side * min(1.4, hit * 0.13)
