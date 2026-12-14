"""An online (1 + 1) evolutionary strategy wrapped around a preview controller.

A policy stores *preferences* for each sector, never poses or recorded inputs.
Steering, throttle and braking are recomputed from observations every decision.
A conservative initial policy gives the search a useful starting distribution
even on a previously unseen course. One real episode evaluates one mutation.
"""

from __future__ import annotations

import json
import logging
import math
import random
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from panda3d.core import Vec3

from .physics import DT, Controls, Race, max_yaw
from .storage import write_json
from .tracks import Track

LOG = logging.getLogger(__name__)
RAY_ANGLES = (-45, -20, 0, 20, 45)
RANGE = 65.0
PREVIEW = (0, 4, 8, 12, 17, 23, 31, 42, 55, 70, 90, 115, 145, 180)
SECTOR = 80
SCHEMA = 1
HISTORY = 512


def clamp(x: float, low: float, high: float) -> float:
    return min(high, max(low, x))


def ray_distances(race: Race) -> tuple[float, ...]:
    """Intersect five rays with the ribbon edges, unfolded through vertical loops.

    In this local plane +x is right, +y is forward. Integrating the sampled
    curvature keeps bridges, the underside of a loop and scenery out of the
    lane sensor. Edges are virtual across a gap, signalled separately in preview.
    """
    track, car = race.track, race.car
    angles = [car.heading + math.radians(a) for a in RAY_ANGLES]
    rays = [(math.sin(a), math.cos(a)) for a in angles]
    depth = [RANGE] * len(angles)
    radius = track.width * 0.5
    x, y, yaw = -car.offset, 0.0, 0.0
    previous = [(x - radius, y), (x + radius, y)]
    for ds in range(0, 80, 5):
        if car.s + ds >= track.length:
            break
        step = min(5, track.length - car.s - ds)
        # Use the nearest cached metre knot for the 5 m sensor mesh.
        bend = track.frame(round(car.s + ds + 0.5 * step)).curve * step
        x += math.sin(yaw + 0.5 * bend) * step
        y += math.cos(yaw + 0.5 * bend) * step
        yaw += bend
        dx, dy = radius * math.cos(yaw), -radius * math.sin(yaw)
        for side, (bx, by) in enumerate(((x - dx, y - dy), (x + dx, y + dy))):
            ax, ay = previous[side]
            previous[side] = bx, by
            sx, sy = bx - ax, by - ay
            cross = ax * sy - ay * sx
            for i, (rx, ry) in enumerate(rays):
                det = rx * sy - ry * sx
                if abs(det) < 1e-8:
                    continue
                distance = cross / det
                if 0 <= distance < depth[i] and 0 <= (ax * ry - ay * rx) / det <= 1:
                    depth[i] = distance
    return tuple(depth)


@dataclass(slots=True, frozen=True)
class Probe:
    distance: float
    curve: float
    bank: float
    pitch: float
    vertical_curve: float
    gap: bool


@dataclass(slots=True, frozen=True)
class Observation:
    position: Vec3
    forward: Vec3
    up: Vec3
    heading: float
    pitch: float
    roll: float
    speed: float
    lateral: float
    vertical: float
    yaw_rate: float
    pitch_rate: float
    roll_rate: float
    steering: float
    grip: float
    grounded: bool
    offset: float
    left: float
    right: float
    s: float
    progress: float
    checkpoint_distance: float
    checkpoint_direction: Vec3
    preview: tuple[Probe, ...]
    rays: tuple[float, ...]
    previous: Controls


def observe(race: Race) -> Observation:
    track, car = race.track, race.car
    here = track.frame(car.s)
    pos = here.pos + here.right * car.offset + here.up * car.height
    next_gate = (
        track.checkpoints[race.checkpoint]
        if race.checkpoint < len(track.checkpoints)
        else track.length
    )
    direction = track.frame(next_gate).pos - pos
    direction.normalize()
    ahead = []
    for d in PREVIEW:
        if d and car.s + d > track.length:
            break
        f = track.frame(round(car.s + d)) if d else here
        ahead.append(Probe(d, f.curve, f.bank, f.pitch, f.vertical_curve, f.gap))
    return Observation(
        pos,
        here.forward,
        here.up,
        car.heading,
        car.pitch,
        car.roll,
        car.speed,
        car.lateral,
        car.vertical,
        car.yaw_rate,
        car.pitch_rate,
        car.roll_rate,
        car.steer,
        car.grip,
        car.grounded,
        car.offset,
        track.width / 2 + car.offset,
        track.width / 2 - car.offset,
        car.s,
        car.s / track.length,
        next_gate - car.s,
        direction,
        tuple(ahead),
        ray_distances(race),
        race.controls,
    )


@dataclass(slots=True)
class Preference:
    pace: float = 1.0  # normalized lateral acceleration & top speed preference
    line: float = 0.0  # desired fraction of available half-width
    braking: float = 1.0  # how late to brake before an upcoming restriction
    drift: float = 0.0  # brake-drift willingness


@dataclass(slots=True)
class Policy:
    sectors: list[Preference]
    pace: float = 1.0

    def drive(self, obs: Observation) -> Controls:
        """Compute a new command in the local road frame, including recovery."""
        v = max(obs.speed, 5)
        i = int(max(0.0, obs.s) / SECTOR)
        local = self.sectors[i]
        # Estimate maximum entry speed from v² <= v_corner² + 2*a*distance.
        # The corner forecast is read at control time, never precomputed by track.
        target = 54.0 * local.pace * self.pace
        launch = False
        look = min(0.17 * v, obs.preview[-1].distance)
        bend = 0.0
        weight = 0.0
        for p in obs.preview:
            if p.distance <= 65 and (p.gap or p.vertical_curve > 0.024):
                launch = True
            w = max(0.0, 7.0 - abs(p.distance - look))
            bend += w * p.curve
            weight += w
            if abs(p.curve) < 0.002:
                continue
            future = self.sectors[int(max(0, obs.s + p.distance) / SECTOR)]
            accel = 18 * (future.pace * self.pace) ** 2 + math.copysign(1, p.curve) * 10 * math.sin(
                p.bank
            )
            braking = 19 * local.braking
            margin = max(0.0, p.distance - 0.15 * v)
            target = min(target, math.sqrt(max(4, accel) / abs(p.curve) + 2 * braking * margin))
        bend /= weight
        if launch:
            target = max(target, 53.0)

        # The feedback term damps both heading error and sideslip. Ramp the
        # reference across sector boundaries so small mutations are driveable.
        blend = max(0, obs.s) / SECTOR - i
        line = local.line + (self.sectors[i + 1].line - local.line) * blend
        aim = max(0.0, 0.5 * (obs.left + obs.right) - 2.0) * line
        yaw = bend * v + 2.0 * (aim - obs.offset) / v
        yaw -= 2.2 * obs.heading + 0.86 * obs.lateral / v
        if obs.rays[0] < 3.5:
            yaw += 0.3
        if obs.rays[-1] < 3.5:
            yaw -= 0.3
        steer = clamp(yaw / max(0.2, max_yaw(v)), -1.0, 1.0)
        if abs(obs.heading) > 0.65 or min(obs.left, obs.right) < 1.5:
            target = min(target, 20)

        delta = target - obs.speed
        drift = (
            obs.grounded
            and local.drift > 0.0
            and abs(steer) > 0.80 - 0.5 * local.drift
            and v > 24
            and abs(obs.heading) < 0.24
        )
        return Controls(steer, clamp(delta * 0.9, 0, 1), clamp(-delta * 0.52, 0, 1), drift)

    def mutate(
        self, rng: random.Random, exploration: float, losses: list[float], attempt: int
    ) -> Policy:
        """Alternate broad pace probes and localized, cost-biased searches."""
        result = Policy([replace(p) for p in self.sectors], self.pace)
        if not exploration:
            return result
        step = 0.02 + 0.19 * exploration
        if attempt % 4 == 1:
            # Probe a higher global limit; a bad probe cannot overwrite the elite.
            result.pace = clamp(self.pace + step * rng.uniform(0.35, 1.25), 0.8, 1.35)
            if result.pace != self.pace:
                return result

        index = rng.choices(range(len(losses)), weights=losses)[0]
        focus = rng.choice(("pace", "pace", "line", "braking", "drift"))
        change = rng.uniform(-1, 1) * step
        if losses[index] > 8:  # Previous best still struggled or failed near here.
            focus = rng.choice(("pace", "line", "braking"))
            if focus != "line":
                change = -abs(change)
        for i in range(max(index - 1, 0), min(index + 2, len(losses))):
            g = result.sectors[i]
            amount = change if i == index else change * 0.5
            if focus == "pace":
                g.pace = clamp(g.pace + amount, 0.6, 1.45)
            elif focus == "line":
                g.line = clamp(g.line + 3 * amount, -0.75, 0.75)
            elif focus == "braking":
                g.braking = clamp(g.braking + 2 * amount, 0.45, 1.6)
            else:
                g.drift = clamp(g.drift + (amount if g.drift else abs(amount)) * 6, 0, 1)
        return result


@dataclass(slots=True)
class Stats:
    attempts: int = 0
    completed: int = 0
    failed: int = 0
    duration: float = 0.0
    best: float | None = None
    average: float | None = None
    history: list[dict] = field(default_factory=list)

    def validate(self) -> None:
        """Reject inconsistent local telemetry before it reaches the HUD."""
        counts = self.attempts, self.completed, self.failed
        if (
            any(type(n) is not int or n < 0 for n in counts)
            or self.attempts != self.completed + self.failed
            or not 0 <= self.duration < math.inf
            or not isinstance(self.history, list)
            or len(self.history) != min(HISTORY, self.attempts)
        ):
            raise ValueError("Invalid training totals")
        if self.completed:
            if not (0 < self.best < math.inf and 0 < self.average < math.inf):
                raise ValueError("Invalid race times")
        elif self.best is not None or self.average is not None:
            raise ValueError("Unexpected completion times")
        for row in self.history:
            if (
                not isinstance(row, dict)
                or not math.isfinite(row["reward"])
                or row["success"] is not (row["time"] is not None)
                or (row["time"] is not None and not 0 < row["time"] < math.inf)
                or (row["best"] is not None and not 0 < row["best"] < math.inf)
            ):
                raise ValueError("Invalid training history")

    def record(self, race: Race, reward: float) -> None:
        self.attempts += 1
        self.duration += race.time
        if race.finished:
            self.average = ((self.average or 0.0) * self.completed + race.time) / (
                self.completed + 1
            )
            self.completed += 1
            self.best = min(self.best or math.inf, race.time)
        else:
            self.failed += 1
        self.history.append(
            dict(
                time=race.time if race.finished else None,
                reward=reward,
                best=self.best,
                success=race.finished,
            )
        )
        del self.history[:-HISTORY]


class Learner:
    """Own one isolated track/slot. Call update after each fixed physics tick."""

    models = ["A", "B", "C"]

    def __init__(self, track: Track, directory: Path):
        self.track = track
        self.directory = Path(directory)
        self.model = self.models[0]
        self.count = int(track.length / SECTOR) + 2
        self.load()

    @property
    def path(self) -> Path:
        if self.model not in self.models:
            raise ValueError("Unknown AI model slot")
        return self.directory / f"{self.track.key}-{self.model}.json"

    def _fresh(self) -> None:
        self.save_error = ""
        self.stats = Stats()
        self.exploration = 0.4
        self.elite = Policy([Preference() for _ in range(self.count)])
        self.losses = [1.0] * (self.count - 1)
        self.score = None
        self.begin(False)

    def begin(self, training: bool) -> None:
        self.training = training
        self.done = self._ended = False
        self.reward = self._frontier = self._stuck = 0.0
        self._checkpoints = self._crashes = 0
        self._in_air = False
        self._costs = [1.0] * len(self.losses)
        self.policy = self.elite
        if training and self.stats.attempts:
            # Indexing the RNG by attempt makes reloading deterministic.
            rng = random.Random(f"{self.track.key}:{self.model}:{self.stats.attempts}")
            self.policy = self.elite.mutate(rng, self.exploration, self.losses, self.stats.attempts)

    def act(self, race: Race) -> Controls:
        return self.policy.drive(observe(race))

    def update(self, race: Race) -> None:
        if self.done:
            return
        car = race.car
        index = int(clamp(car.s, 0, self.track.length) / SECTOR)
        progress = max(0.0, car.s - self._frontier)
        self._frontier += progress
        self._stuck = 0.0 if progress > DT else self._stuck + DT
        collisions = max(0, race.crashes - self._crashes)
        self._costs[index] += DT * (1 + abs(car.lateral) * 0.1) + 4 * collisions
        self.reward += progress - DT * (6 + abs(car.lateral) * 0.15) - 32 * collisions
        if car.speed < 1:
            self.reward -= (5 - min(car.speed, 0)) * DT
        if race.checkpoint > self._checkpoints:
            self.reward += 40 * (race.checkpoint - self._checkpoints)
            self._checkpoints = race.checkpoint
        if self._in_air and car.grounded and not collisions:
            # Scale by *new* progress; bouncing at a fixed point earns nothing.
            self.reward += clamp(14 - race.impact, -6, 6) * progress
        self._in_air = not car.grounded
        self._crashes = race.crashes
        # Reserve a disjoint reward range for valid finishes, even on custom
        # tracks with frequent landings or unusually costly recoveries.
        ceiling = self.track.length + 40 * len(self.track.checkpoints) + 100
        if race.finished:
            self.reward += 1_000 + 5 * self.track.length / max(race.time, DT)
            self.reward = max(ceiling + 1, self.reward)
            self.done = True
            return
        self.reward = min(ceiling, self.reward)
        if race.failed or self._stuck > 4 or race.time > 20 + self.track.length / 8:
            self.reward -= 150
            self._costs[index] += 25
            self.done = True

    def end(self, race: Race) -> bool:
        """Select by completion first, then elapsed time; shape incomplete runs by reward."""
        if not self.done or not self.training or self._ended:
            return False
        self._ended = True
        new_best = race.finished and (self.stats.best is None or race.time < self.stats.best)
        if new_best or (
            self.stats.best is None and (self.score is None or self.reward > self.score)
        ):
            self.elite, self.score, self.losses = self.policy, self.reward, self._costs
        self.stats.record(race, self.reward)
        self.save()
        return new_best

    def reset(self) -> None:
        self._fresh()
        self.save()

    def save(self) -> bool:
        """Replace atomically so an interrupted write preserves the previous champion."""
        data = dict(
            schema=SCHEMA,
            key=self.track.key,
            stats=asdict(self.stats),
            policy=asdict(self.elite),
            score=self.score,
            losses=self.losses,
            exploration=self.exploration,
        )
        try:
            write_json(self.path, data)
            self.save_error = ""
            return True
        except OSError as exc:
            self.save_error = str(exc)
            LOG.exception("Cannot save driving policy %s", self.path)
            return False

    def load(self) -> bool:
        self._fresh()
        if not self.path.is_file():
            return False
        try:
            if self.path.stat().st_size > 512 * 1024:
                raise ValueError("Oversized AI model")
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if data["schema"] != SCHEMA or data["key"] != self.track.key:
                raise ValueError("Incompatible track or schema")
            policy = data["policy"]
            genes = [Preference(**row) for row in policy["sectors"]]
            stats = Stats(**data["stats"])
            stats.validate()
            if (
                len(genes) != self.count
                or len(data["losses"]) != self.count - 1
                or any(not 1 <= loss <= 1e9 for loss in data["losses"])
                or not 0 <= data["exploration"] <= 1
                or not 0.8 <= policy["pace"] <= 1.35
                or any(
                    not (
                        0.6 <= g.pace <= 1.45
                        and -0.75 <= g.line <= 0.75
                        and 0.45 <= g.braking <= 1.6
                        and 0 <= g.drift <= 1
                    )
                    for g in genes
                )
                or (data["score"] is not None and not math.isfinite(data["score"]))
            ):
                raise ValueError("Invalid policy")
            self.stats = stats
            self.elite = Policy(genes, policy["pace"])
            self.losses = data["losses"]
            self.score = data["score"]
            self.exploration = data["exploration"]
            self.begin(False)
            return True
        except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
            LOG.warning("Cannot read AI slot %s; starting fresh", self.path, exc_info=True)
            return False
