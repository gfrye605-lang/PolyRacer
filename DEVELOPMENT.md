# Development guide

Start with [installation and controls](README.md) and [engineering rules](AGENTS.md).
The development checkout is the application root. Resource paths are relative to
the installed source, even when the working directory changes. A standalone
wheel is not the distribution format.

## Why these components

The [reference game's public description](https://www.kodub.com/apps/polytrack)
highlights time trials, high speeds, jumps and loops. PolyRacer uses an original
GT coupe, handmade layouts, Alpine and other procedural landscapes, a separate
interface and a local learning lab. No game code, artwork or level data was copied.

[Panda3D](https://docs.panda3d.org/1.10/python/) provides direct scene graph,
geometry, graphics pipe, gamepad and camera control. Using those APIs directly
keeps window lifecycle and batched road construction explicit compared with a
higher-level layer such as [Ursina](https://www.ursinaengine.org/). pygame-ce
draws the interface into one transparent texture and synthesizes short PCM
sounds. There is no separate SDL video window. Rendering and audio are excluded
from the training loop. Panda3D vector math is still required on headless hosts.

A dynamic road-frame model makes a 120 Hz tick cheap and deterministic within
one build. Each metre of centreline stores a basis and curvature. The car
integrates drive, braking, drag, gravity, lateral slip forces and yaw. Damped
pitch and roll affect traction. The road basis rotates under the velocity and a
curvature correction accounts for the shorter inside line. At a jump the car
keeps its velocity, falls under gravity and loses speed on hard touchdown.
Rails dissipate momentum and severe impacts terminate an attempt. This model
does not simulate free exploration outside the road or independent wheel joints.
The scene is visual. Only the simulation changes race state.

## Policy search

[Policy-gradient PPO](https://stable-baselines3.readthedocs.io/en/master/modules/ppo.html)
would introduce a neural framework and a sample collection pipeline. Here a
small controller has a useful starting policy and the objective is a full run
time. A population of two (one parent and one trial) fits the desktop loop and
can keep the faster policy after each attempt. See also the background on
[black-box evolutionary search](https://arxiv.org/abs/1703.03864). This is a
small custom hill climber, not an implementation of the distributed paper.

The learner sees speed, road-relative attitude and velocities, traction, input
history, progress, gate vectors, five boundary rays and a variable-length
preview of curvature, gap and banking up to 180 m ahead. It estimates braking
distance from speed and future corner limits, looks into the bend and damps
heading and lateral error. Each 80 m sector stores speed, braking, lateral
target and drift preferences. Trials alternate global pace probes with local
mutations biased toward costly sectors. Trial randomness derives from the
layout hash, slot and completed attempt count.

Progress only pays above the previous maximum distance. Gate credit is
monotonic. Time, lateral motion, inactivity, reverse travel and collisions
carry costs. Touchdown adjustment scales with new progress. Stalled, crashed
and timed-out attempts end. A valid completion has a separate higher reward
range. Until a first finish the learner ranks incomplete trials by reward.
After that only a faster valid finish can replace the elite. The demonstration
mode evaluates that elite without training. A new model starts with feedback
driving knowledge and no recorded trajectory. This does not guarantee global
optimality or success on arbitrary user layouts.

## Adding content

Copy a JSON file from `data/tracks/` to the local exchange directory for
experiments. Each piece accepts a type and optional length and checkpoint at
its exit. A bend accepts an unsigned angle. Available types are straight,
left, right, bank_left, bank_right, rise, drop, jump and loop. The first and
last pieces must be straights. Place a gate before the end. Use 10 m length
steps and 15 degree angle steps. Jumps and loops have fixed lengths. Width is
12–24 m and theme is 0–7. The loader limits layouts to 64 pieces, 8 km and
64 KiB. The hash includes the normalized pieces, width and departure heading.
Theme, title and medal adjustments can share records.

Save and test using the editor or run `python main.py --train --custom path.json
--attempts 10`. Verify heights and clearance visually. For a permanent new
built-in, add numbered JSON and update the CLI selection range, parallel job
list and tests if the roster size changes. The road compiler needs no change.

## Packaging

Use a clean supported Windows x64 environment. Run setup, install
`pyinstaller==6.18.0` in that environment and run `python tools/freeze.py`.
Keep the complete `dist/PolyRacer` directory together. From another directory
launch the executable with `--validate`, `--smoke` and
`--train --all --workers 2 --attempts 1`. Then test a normal game window.
The workflow file `.github/workflows/windows.yml` provides manual builds,
checks pull requests that touch packaging or runtime requirements, and can
publish a versioned release. The Windows-x64 artifact contains a second ZIP
with the portable folder. For an approved release, the tag must
match the project version with a leading v, initially `v0.1.0`. CI and the
package checks must pass before the workflow creates the release. Review
[third-party notices](THIRD_PARTY_NOTICES.md) before distributing.
