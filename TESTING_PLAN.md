# Test plan and observed results

Use the environment from the setup script. Install Ruff 0.14.10 into the same
environment. Keep test data isolated from personal records.

## Repeatable checks

| Command | Failure conditions |
| --- | --- |
| `python -m pip check` | Missing or incompatible runtime dependencies |
| `python -m compileall -q main.py racer tests tools` | Python syntax error |
| `python -m ruff format --check .` and `python -m ruff check .` | Style or lint regression |
| `python -m unittest discover -v` | Any failed test, error or unexpectedly missing suite |
| `python main.py --validate` | Any built-in fails a fresh demonstration or misses a checkpoint |
| `python main.py --smoke --capture screenshots` | Blank output, broken transition, disabled driving, training, competition or pause |
| `python main.py --train --all --workers 4 --attempts 16` | Exceptions, unwritten state or failure to complete on a stock course |

For the last command set POLYRACER_HOME to a fresh writable directory.
Reopen the same directory and use each model in Demonstration. A replay must
match the saved best time. Restart learning and verify the attempt count
continues. Set exploration to zero to test the elite without mutation.
For graphical checks on Linux use Mesa EGL or a hardware GL driver. Windows
smoke tests use Panda3D TinyDisplay with a padded UI texture. A real window
uses the normal graphics backend. A dummy SDL audio driver is sufficient for
the automated mixer test.

The tests cover traction, load transfer, airborne motion, collisions,
reversing, timing, rail and gate constraints, invalid finishes, respawn,
editor undo and trimming, import limits and serialization, all speed budgets,
mode isolation, policy observations, rewards, persistence and corruption,
chart data, replay capture, camera and model behavior, settings and mixer
muting. The speed test compares every sample, reward and tick count from the
same banked run at all nine speed choices.

## Manual acceptance

1. Boot into the garage scene. Move with mouse, keyboard and controller.
   Confirm that a held navigation button does not also drift. Repaint the
   coupe, resize the window, toggle fullscreen and test all four cameras.
2. Hold W on the grid, steer, brake, reverse and drift. Check engine pitch,
   tire sound, countdown, gate and impact cues. Disable each channel in turn.
3. Finish a time trial. Repeat with and without the ghost. Recover after a
   missed jump and verify the clock continues and the record is protected.
4. Drive Inversion at speed. Check the horizon through both loops. On
   Freefall, watch the suspension and landing. Check the course map and
   camera clearance in a banked turn.
5. Train on each course, pause, resume, switch slots, inspect the five
   graphs and hover a data point. Turn off 3D, use Max, restore 3D and
   compare actual steps/s. Race the saved ghost in Competition. Confirm a
   reset only affects the selected model.
6. Build and name a course. Exercise placement, deletion, rotation, move,
   undo, checkpoint toggle and trimming. Reject missing gates and overlaps.
   Export and import the JSON, save locally and test with both drivers.
7. Run the Windows portable build from outside the source directory on a
   machine without Python. Confirm all assets, fonts and data persist.

## Local evidence

- Cloud Linux x86-64, CPython 3.12.14. The 54-test suite, Ruff, bytecode
  compilation, dependency verification and eight baseline drives were
  exercised. The [README](README.md) reports the 128-run training comparison.
- An Xorg dummy display with synthetic X11 keyboard and mouse events and
  dummy SDL audio exercised launch, time trial, throttle, in-race AI switch,
  speed change, graph, pause, return and exit. The 2× run showed 240 steps/s.
- Mesa llvmpipe rendered 60 timed offscreen frames after five warmup frames
  at 1280×720 on Training Grounds at about 27 FPS. This CPU-only check is
  not a hardware-GPU benchmark. Performance varies with course and load.
- Local PyInstaller checks used Linux. TinyDisplay was also exercised on
  Linux. These checks do not substitute for native Windows, physical
  controller and audio-device testing. Hosted CI results are separate.
