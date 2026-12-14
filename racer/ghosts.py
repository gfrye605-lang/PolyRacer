"""A ghost is visual telemetry. It never enters the collision system."""

import logging
import json
import math
from pathlib import Path

from .physics import Car, Race, DT
from .storage import write_json

FIELDS = (
    "s",
    "offset",
    "height",
    "heading",
    "pitch",
    "roll",
    "steer",
    "speed",
    "lateral",
    "vertical",
)
STRIDE = 6


def record_path(root: Path, key: str, slot: str) -> Path:
    return root / "records" / f"{key}-{slot}.json"


class Replay:
    def __init__(self):
        self.samples = []
        self.time = None

    def capture(self, race: Race) -> None:
        if race.ticks % STRIDE == 0 or race.finished:
            self.samples.append([round(getattr(race.car, f), 5) for f in FIELDS])
        if race.finished:
            self.time = race.time

    def at(self, ticks: int) -> Car | None:
        if not self.samples or ticks < 0 or self.time is None or ticks * DT > self.time + DT:
            return None
        i, part = divmod(ticks, STRIDE)
        i = min(i, len(self.samples) - 1)
        left = self.samples[i]
        right = self.samples[min(i + 1, len(self.samples) - 1)]
        blend = min(1.0, part / max(1, min(STRIDE, round(self.time / DT) - i * STRIDE)))
        car = Car()
        for key, a, b in zip(FIELDS, left, right):
            setattr(car, key, a + (b - a) * blend)
        car.grounded = car.height < 0.1
        return car

    def save(self, path: Path) -> None:
        if self.time is None:
            raise ValueError("Cannot save unfinished attempt")
        write_json(path, {"time": self.time, "samples": self.samples})

    @classmethod
    def load(cls, path: Path):
        result = cls()
        try:
            if path.stat().st_size > 32_000_000:
                raise ValueError
            raw = json.loads(path.read_text(encoding="utf8"))
            t = raw["time"]
            samples = raw["samples"]
            if (
                type(t) not in (int, float)
                or not 0 < t <= 86400
                or not isinstance(samples, list)
                or len(samples) < 2
                or len(samples) != 1 + math.ceil(round(t / DT) / STRIDE)
            ):
                raise ValueError
            if any(
                not isinstance(p, list)
                or len(p) != len(FIELDS)
                or any(not math.isfinite(n) or abs(n) > 100000 for n in p)
                for p in samples
            ):
                raise ValueError
            result.time = t
            result.samples = samples
        except FileNotFoundError:
            pass
        except (OSError, TypeError, ValueError, OverflowError, KeyError, RecursionError):
            logging.warning("Ignoring invalid replay %s", path)
        return result
