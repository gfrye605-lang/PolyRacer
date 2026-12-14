"""One race at a time, with the same fixed step in the window and on the CLI."""

import logging
import time
from pathlib import Path

from .ghosts import Replay, record_path
from .learning import Learner
from .physics import DT, Controls, Race
from .tracks import Track

MODES = ("Manual", "Learning", "Demonstration", "Competition")
SPEEDS = (0.25, 0.5, 1, 2, 5, 10, 25, 50, None)


class StepClock:
    """Bound work by wall time, never enlarge a simulation tick to catch up."""

    def __init__(self):
        self.remainder = 0.0

    def budget(self, seconds: float, speed: float | None) -> int:
        if speed is None:
            self.remainder = 0
            return 1_000_000
        count = self.remainder + seconds * speed / DT
        whole = int(count + 1e-9)
        self.remainder = count - whole
        return whole


class Session:
    def __init__(self, track: Track, root: Path, slot: str = "A"):
        self.track = track
        self.root = root
        self.mode = "Manual"
        self.ai = Learner(track, root / "models")
        if slot != self.ai.model:
            self.ai.model = slot
            self.ai.load()
        self.personal = Replay.load(self.path("player"))
        self.rival = Replay.load(self.path(self.ai.model))
        self.error = ""
        self.restart()

    def path(self, slot: str) -> Path:
        return record_path(self.root, self.track.key, slot)

    @property
    def automatic(self) -> bool:
        return self.mode in ("Learning", "Demonstration")

    @property
    def ghost(self):
        return self.personal if self.mode == "Manual" else self.rival

    def select_model(self, slot: str) -> bool:
        if slot not in self.ai.models:
            raise ValueError("Unknown model")
        self.ai.model = slot
        loaded = self.ai.load()
        self.rival = Replay.load(self.path(slot))
        self.restart()
        return loaded

    def reset_model(self):
        self.ai.reset()
        self.path(self.ai.model).unlink(missing_ok=True)
        self.rival = Replay()
        self.restart()

    def restart(self, mode: str | None = None):
        if mode is not None:
            if mode not in MODES:
                raise ValueError("Unknown driving mode")
            self.mode = mode
        self.race = Race(self.track)
        self.controls = Controls()
        self.ai.begin(self.mode == "Learning")
        self.recording = Replay()
        self.recording.capture(self.race)
        self.over = False
        self.improved = False
        self.previous = self.ghost.time
        self.start_time = time.monotonic()

    def step(self, inputs: Controls | None = None):
        if self.over:
            return
        race = self.race
        if self.automatic:
            if race.ticks % 6 == 0:
                self.controls = self.ai.act(race)
        else:
            self.controls = inputs or Controls()
        race.step(self.controls)
        self.recording.capture(race)
        if self.automatic:
            self.ai.update(race)
        self.over = race.finished or race.failed or (self.automatic and self.ai.done)
        if not self.over:
            return
        if self.mode == "Learning":
            self.improved = self.ai.end(race)
            if self.improved and race.finished:
                self.rival = self.recording
                self._store(self.ai.model)
        elif not self.automatic and race.finished and not race.respawns:
            if self.personal.time is None or race.time < self.personal.time:
                self.improved = True
                self.personal = self.recording
                self._store("player")

    def _store(self, slot):
        try:
            self.recording.save(self.path(slot))
        except OSError as exc:
            logging.exception("Cannot write best replay")
            self.error = str(exc)

    def recover(self):
        if not self.automatic and not self.race.finished:
            self.race.respawn()
            self.over = False

    def advance(self, n: int, inputs: Controls | None = None, deadline: float | None = None) -> int:
        for i in range(n):
            if self.over:
                if self.mode != "Learning":
                    return i
                self.restart()
            if deadline and i % 24 == 0 and time.perf_counter() >= deadline:
                return i
            self.step(inputs)
        return n
