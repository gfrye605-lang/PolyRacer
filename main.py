"""PolyRacer desktop and deterministic command-line simulation entry point."""

import argparse
import logging
import multiprocessing
import os
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from racer.session import Session
from racer.storage import data_root, clock
from racer.tracks import builtin_tracks, load_track


def train(job):
    index, custom, attempts, slot, exploration, root = job
    track = load_track(custom) if custom else builtin_tracks()[index - 1]
    session = Session(track, root, slot)
    if exploration is not None:
        session.ai.exploration = exploration
    count = 0
    while attempts == 0 or count < attempts:
        session.restart("Learning")
        start = time.perf_counter()
        while not session.over:
            session.step()
        duration = time.perf_counter() - start
        count += 1
        race = session.race
        stats = session.ai.stats
        result = clock(race.time) if race.finished else f"DNF at {race.car.s:.1f} m"
        print(
            f"{track.name} [{slot}] #{stats.attempts}: {result} | best {clock(stats.best)} | "
            f"finishes {stats.completed}/{stats.attempts} | reward {session.ai.reward:.1f} | "
            f"{race.ticks / duration:.0f} steps/s",
            flush=True,
        )
        if session.error or session.ai.save_error or not session.ai.path.exists():
            raise OSError(session.error or session.ai.save_error or "Model was not saved")


def validate():
    with tempfile.TemporaryDirectory() as tmp:
        tracks = builtin_tracks()
        if len(tracks) < 8:
            raise RuntimeError("Missing courses")
        for track in tracks:
            session = Session(track, Path(tmp))
            session.restart("Demonstration")
            session.advance(120 * 300)
            race = session.race
            if not race.finished or race.checkpoint != len(track.checkpoints):
                raise RuntimeError(f"{track.name} failed at {race.car.s:.1f} m")
            print(
                f"{track.name:20} {track.length:5.0f} m  {race.checkpoint} gates  {clock(race.time)}  {race.crashes} impacts"
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--train", action="store_true", help="Run without creating a window")
    modes.add_argument("--validate", action="store_true", help="Drive every built-in course")
    modes.add_argument(
        "--smoke", action="store_true", help="Run isolated offscreen UI and race checks"
    )
    pick = parser.add_mutually_exclusive_group()
    pick.add_argument("--track", type=int, choices=range(1, 9), default=1)
    pick.add_argument("--custom", type=Path, help="Path to a course JSON file")
    pick.add_argument("--all", action="store_true", help="Train all eight courses in parallel")
    parser.add_argument(
        "--workers", type=int, choices=range(1, 9), default=min(4, os.cpu_count() or 1)
    )
    parser.add_argument(
        "--attempts",
        type=int,
        default=0,
        help="Attempts per course (default unlimited, or 10 for --all)",
    )
    parser.add_argument("--exploration", type=float, help="Override saved setting, 0 to 1")
    parser.add_argument("--model", choices=["A", "B", "C"], default="A")
    parser.add_argument("--windowed", action="store_true", help="Recover with a 1280x720 window")
    parser.add_argument("--capture", type=Path, help="Directory for --smoke screenshots")
    args = parser.parse_args()
    if args.attempts < 0 or args.exploration is not None and not 0 <= args.exploration <= 1:
        parser.error("Invalid attempts or exploration")
    if args.validate:
        validate()
    elif args.train:
        root = data_root()
        if args.all:
            jobs = [
                (i, None, args.attempts or 10, args.model, args.exploration, root)
                for i in range(1, 9)
            ]
            with ProcessPoolExecutor(args.workers) as pool:
                list(pool.map(train, jobs))
        else:
            train((args.track, args.custom, args.attempts, args.model, args.exploration, root))
    else:
        os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
        from racer.desktop import run

        run(args)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped. Completed attempts are saved.")
