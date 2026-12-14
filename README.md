# PolyRacer

A Python 3D time-trial racer with eight courses, a track workshop and a driving
agent that improves by racing. Drive the GT 07 yourself, watch it train or try
to beat its fastest recorded ghost. All tracks, models and records stay local.

![PolyRacer main menu with the GT 07 at Training Grounds](docs/menu.png)

## Install and play

Use **64-bit CPython 3.11–3.13** and an OpenGL-capable desktop. Python 3.12
is a good starting point. Setup creates a local virtual environment and installs
the pinned binary wheels in `requirements.txt`. No accounts, API keys, CUDA or
pretrained weights are required.

**Windows** — install Python from python.org with the Python launcher. In
Command Prompt run the following, or download and extract the source and
double-click `setup.bat`, then `launch.bat`.

```bat
git clone https://github.com/gfrye605-lang/PolyRacer.git
cd PolyRacer
setup.bat
launch.bat
```

PowerShell users can run `.\setup.ps1` and `.\launch.bat`. If a Windows
portable archive is available under GitHub Releases or Actions, extract the
whole ZIP and run `PolyRacer.exe` next to its `_internal` folder. That build
does not require a separate Python installation.

**Linux** — install Python with venv support, working OpenGL drivers and a
desktop session. Debian-based machines may need `python3-venv`, `libegl1`
and `libgl1-mesa-dri`. Run these commands in a terminal.

```sh
git clone https://github.com/gfrye605-lang/PolyRacer.git
cd PolyRacer
./setup.sh
./launch.sh
```

On a pull request checkout, use the checked-out branch directly and skip the
clone. On a server without a desktop, use the trainer, validation or offscreen
commands below. To recover from an unsupported display mode, launch with
`--windowed` and apply a compatible resolution in Settings.

Panda3D uses the active graphics driver automatically. The CPU trainer runs
with no GPU. For optional NVIDIA device 0 utilization readings in the source
version, install `nvidia-ml-py==13.580.82` in the game environment. The
performance overlay shows FPS, process CPU, resident memory, steps per second
and achieved simulation rate. CPU percentage can exceed 100 on multiple cores.

## Drive

Choose **Time Trial** and select a course. Start with Training Grounds.
Hold the throttle during the countdown, brake before tight bends, then power
through the exit. Keep the car straight and carry speed into jumps and loops.
The finish counts after every gate has been crossed in order. Medal targets
appear in course selection. A recovery keeps elapsed time and turns the run
into practice. Restart for another record attempt.

| Action | Keyboard | Gamepad |
| --- | --- | --- |
| Accelerate | W or Up | Right trigger |
| Brake, then reverse | S or Down | Left trigger |
| Steer | A / D or Left / Right | Left stick |
| Drift | Space | A |
| Restart immediately | R | Y |
| Recover at the last gate | F | X |
| Pause or back | Esc | Start or B |
| Navigate and confirm | Arrows and Enter, or click | D-pad and A |
| Cycle chase, close, hood and overhead views | C | Settings menu |
| AI controls / analytics / freeze simulation | T / G / P | Pause menu for AI Lab |
| Toggle fullscreen | F11 | Settings menu |

Use **Garage** to change paint. **Settings** includes field of view, camera
shake, ghost visibility, scene detail, display mode, race interface scale,
performance counters and five separate audio levels. Menu arrows control
the open panel. WASD remains available for driving.

## AI Lab

Choose **AI Lab** to train on the current course. Use **Courses** in the
panel to choose another layout. Open the same panel with T during a race.
Switching driver or model starts a fresh attempt. Pause with P, or use the
panel's Pause and Resume buttons while the AI drives.

| Mode | Behavior |
| --- | --- |
| Manual | Drive against your personal best ghost if enabled. |
| Learning | Race, score, save, mutate and repeat until paused or stopped. |
| Demonstration | Drive once with the best policy, without exploration or training. |
| Competition | Drive against the selected AI slot's fastest ghost. Train it to a valid finish first. |

Slots A, B and C are independent per layout. Click values or use left and
right to adjust them. Exploration sets the next trial's mutation size. Zero
repeats the champion. **Reset** requires a second selection and removes that
slot's policy, history and ghost. Save and load operate on the chosen slot.
Completed learning attempts save automatically. Avoid training the same slot
in two processes at once.

Select 0.25×, 0.5×, 1×, 2×, 5×, 10×, 25×, 50× or Max. All modes tick at
120 Hz of simulation time with AI decisions at 20 Hz. The speed selector
changes the number of ticks run per frame. Slow hardware may achieve less
than the requested rate. Turn off **Render 3D** to keep the panel and a
live route map, or use the CLI for maximum throughput.

**Analytics** shows live inputs, progress, reward, simulated training time,
attempt counts, completions, failures and timing. Select a graph and hover over
attempts to inspect finish times, reward, rolling success, best time or moving
average. The last 512 attempts are retained for plotting. Rolling graphs use
up to ten attempts. Missing finishes are excluded from time averages.

### Headless commands

Run `train.bat` instead of `./train.sh` on Windows. The same flags work with
`python main.py --train` or `PolyRacer.exe --train`.

```sh
./train.sh --track 4 --attempts 128 --model A --exploration 0.4
./train.sh --all --workers 4 --attempts 16
./train.sh --custom path/to/course.json --model B --attempts 20
./launch.sh --validate
./launch.sh --smoke --capture screenshots
```

A single course trains indefinitely if attempts are omitted. Stop with
Ctrl+C. Parallel training assigns an independent course to each job and
defaults to ten attempts per course. The launcher accepts `--track 1`
through `--track 8`, `--custom FILE` and `--model A|B|C` to select the
initial course and model. Validation and smoke tests use temporary saves.

## Build a course

1. Open **Track Editor** and click a segment on the map or cycle pieces
   with the arrow buttons. The selection is red. Click the name to rename
   it, then press Enter.
2. Insert a piece after the selection. Each piece snaps to the previous
   endpoint and direction. Adjust length, bend, width, departure rotation
   and landscape with the step buttons. Move earlier or later to reorder.
   Switch projections to inspect slopes. Use Undo to reverse an edit.
3. Use **Set start here** or **Set finish here** to trim the path at a
   straight. Both ends must be straight. Enable a checkpoint on at least
   one non-final piece. Give jumps and loops enough approach distance.
4. **Test drive** and **Train AI** launch directly. Choose **Return to
   editor** from Pause or Results. Save adds the layout to course selection.
   Export writes JSON to the exchange folder. Open Import and use **Open
   folder** to find it. Put other JSON files there and reopen Import.
   Load selects saved local courses.

Data lives in `~/.polyracer` (Windows `%USERPROFILE%\.polyracer`). If home
is read-only, the default falls back to the working directory. Set
`POLYRACER_HOME` to override the location. Back up `models/`, `records/`,
`tracks/`, `exchange/` and `settings.json` together. Editing road geometry
creates a new layout identity. Renaming or repainting a course retains it.

## Measured driving results

Fresh slot A, exploration 0.4, Linux CPython 3.12.14, four parallel workers,
16 attempts per course. All **128 attempts finished**. Reloaded policies
matched each best time and recorded ghost sample for sample. Times below
are simulated seconds. The first attempt uses a conservative feedback driver.

| ID | Course | Difficulty | Metres | First | Best | Mean |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Training Grounds | Beginner | 1320 | 27.100 | 23.575 | 24.307 |
| 2 | Velocity | Easy | 2260 | 44.775 | 37.950 | 39.337 |
| 3 | Skyline | Medium | 2040 | 42.208 | 36.975 | 38.419 |
| 4 | Switchback | Medium | 1210 | 34.575 | 29.117 | 31.001 |
| 5 | Overdrive | Medium | 1820 | 39.408 | 34.192 | 36.170 |
| 6 | Inversion | Hard | 2040 | 43.083 | 36.117 | 38.854 |
| 7 | Freefall | Hard | 2440 | 50.350 | 42.208 | 44.511 |
| 8 | Apex | Expert | 2940 | 65.833 | 56.275 | 59.109 |

A separate 128-attempt Switchback run reached 28.625 s. Keeping its learned
global pace but resetting the local sector choices yielded 29.367 s. This
shows a 0.742 s contribution from those local choices on that run.

## Architecture and limits

The same road-frame dynamics, race clock and gate logic serve every mode.
The agent recomputes inputs from road preview and vehicle state. An
evolutionary search tunes sector lines, speed, braking and drift choices.
This controller starts with driving heuristics. It does not learn steering
from raw pixels. Training may plateau or fail on unfamiliar layouts.

- Physics favors tight arcade control. It models traction, suspension load,
  roll, pitch and airborne momentum on a road ribbon. It does not simulate
  independent wheel joints or open-world collisions. Ghosts are visual only.
- The editor uses ordered snap-connected segments. It rejects invalid joins
  and detected overlaps, but a structurally valid course can still be too
  difficult or physically impossible. The camera checks the local road,
  rails and arches. Unusual custom crossings can still obscure it.
- Cloud tests passed 54 automated checks and the eight built-in drives.
  Software rendering averaged about 27 FPS at 1280×720 in a short Linux
  offscreen benchmark. The 60 FPS hardware target, native controller feel
  and real speakers still need hardware testing. Windows packaging is
  automated. GitHub Actions also passed the Python 3.12 Windows test suite,
  eight drives and offscreen smoke test. Native desktop feel remains untested.

See [Development](DEVELOPMENT.md) for design decisions and the track format,
[Testing](TESTING_PLAN.md) for reproduction steps, [Changelog](CHANGELOG.md)
for version history and [Notices](THIRD_PARTY_NOTICES.md) for third-party terms.
