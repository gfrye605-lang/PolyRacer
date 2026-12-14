# Working on PolyRacer

Use the checkout supplied by the current task. Cloud tasks are isolated. Only
create another Git worktree at the user's request. Inspect the working tree
before editing and preserve unrelated changes. Never put credentials, logs,
model files, packaged binaries or virtual environments in a commit.

## Architecture

- `main.py` selects the desktop, CPU trainer, verification or isolated smoke run.
  Keep desktop imports lazy and the guarded entry point safe for process spawn.
- `racer/tracks.py` compiles versioned-by-geometry JSON courses in
  `data/tracks/` into distance-indexed road frames. Positive lateral displacement
  and steering mean right. Z points up in world space.
- `racer/physics.py` owns car dynamics, gates and recovery. `session.py` owns
  policy decision cadence, mode changes, records and replay capture.
- `learning.py` owns observations, reward, mutation, elite selection and JSON
  checkpoints. `ghosts.py` contains visual-only replay code. `storage.py`
  manages local data and settings.
- `desktop.py` binds Panda3D, input, sound and the simulation. `canvas.py`,
  `menus.py`, `hud.py`, `analytics.py` and `editor.py` implement the interface.
  Scene geometry and camera work belong in `geometry.py`, `landscape.py`,
  `scenery.py`, `bodywork.py`, `vehicle.py` and `camera.py`.
- `tools/freeze.py` and `.github/workflows/` own packaging and CI.

## Invariants

1. Advance all attempts in 1/120 s simulation ticks. Speed selection changes
   the number of ticks, never their duration. Use integer ticks for timing.
   Human and AI inputs both pass through Controls and Race.step.
2. Only forward, ordered gate crossings on a valid surface count. A recovery
   must not rewind time or create a personal best. A ghost never collides.
3. AI reads observations and emits controls every six ticks. No pose writes,
   course-specific command scripts or privileged collision handling. Do not
   let a failed mutation replace a valid champion. Preserve track and slot
   isolation. Never synthesize training metrics or chart points.
4. Keep project assets original or documented with appropriate licenses.
   Validate untrusted files and use JSON, never executable serialization.
   Bump compatible schema identifiers or explicitly invalidate obsolete saves
   when changing the policy format or simulation semantics.

## Development checks

Target Python 3.11–3.13. Run `./setup.sh` or `setup.bat`, activate the
resulting virtual environment and install `ruff==0.14.10`. Use type hints for
public interfaces, keep changes scoped, and add regression tests with each fix.
Run the following from the checkout root.

```sh
python -m ruff format --check .
python -m ruff check .
python -m compileall -q main.py racer tools tests
python -m unittest discover -v
python main.py --validate
python main.py --smoke
```

For driving changes compare fresh training sessions on all eight courses using
a temporary POLYRACER_HOME. Verify replay after loading, equal timing across
speeds, failures and recovery. For UI work inspect real captures, exercise
keyboard and pointer navigation, and check both 3D and simulation-only modes.
See TESTING_PLAN.md. Report measured results with the platform and limitations.
Do not publish builds, tags or releases unless the user asks.
