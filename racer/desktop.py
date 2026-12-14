"""Panda3D window, race state transitions and bounded real-time simulation."""

import logging
import math
import sys
import tempfile
import time
from pathlib import Path

import pygame as pg
import psutil
from direct.showbase.DirectObject import DirectObject
from panda3d.core import (
    AntialiasAttrib,
    CardMaker,
    Texture,
    TransparencyAttrib,
    WindowProperties,
    loadPrcFileData,
)

from . import hud, menus
from .audio import Audio
from .canvas import Canvas, NAVY, TEAL, WHITE, RED
from .controls import Input
from .editor import Editor
from .ghosts import Replay, record_path
from .learning import ray_distances
from .metrics import gpu_usage
from .physics import Car
from .scenery import Scenery
from .session import Session, StepClock, SPEEDS
from .storage import COLORS, RESOLUTIONS, read_settings, write_json, data_root
from .tracks import builtin_tracks, load_track
from .vehicle import Fleet


class Game(DirectObject):
    def __init__(self, base, root: Path, args, settings):
        self.base = base
        self.root = root
        self.settings = settings
        self.smoke = args.smoke
        base.disableMouse()
        base.camLens.setNearFar(0.05, 3000)
        base.render.setAntialias(AntialiasAttrib.MAuto)
        self.c = Canvas()
        self.tex = Texture("UI")
        size = (2048, 1024) if args.smoke and sys.platform == "win32" else (1280, 720)
        self.tex.setup2dTexture(*size, Texture.T_unsigned_byte, Texture.F_rgba8)
        self.tex.setMinfilter(Texture.FT_linear)
        cm = CardMaker("instruments")
        cm.setFrameFullscreenQuad()
        self.padding = None
        if size != (1280, 720):
            # The Windows software renderer only supports power-of-two textures.
            cm.setUvRange((0, 0), (1280 / 2048, 720 / 1024))
            self.padding = pg.Surface(size, pg.SRCALPHA)
        self.overlay = base.render2d.attachNewNode(cm.generate())
        self.overlay.setTexture(self.tex)
        self.overlay.setTransparency(TransparencyAttrib.MAlpha)
        self.overlay.setDepthTest(False)
        self.overlay.setDepthWrite(False)
        self.audio = Audio(self.settings, not args.smoke)
        self.editor = Editor(root)
        self.tracks = builtin_tracks()
        self.fleet = None
        self.screen = "home"
        self.panel = ""
        self.testing = False
        self.course_mode = "Manual"
        self.paused = False
        self.speed = 2
        self.rendering = True
        self.chart = 0
        self.timer = StepClock()
        self.notice = ""
        self.expire = 0
        self.confirmation = None
        self.last_pos = None
        self.settings_back = "home"
        self.countdown = 0
        self.sps = self.fps = 0
        self.total = self.frames = self.steps = 0
        self.metrics = ""
        self.process = psutil.Process()
        self.process.cpu_percent()
        self.inputs = Input(self)
        self.choose(
            load_track(args.custom) if args.custom else self.tracks[args.track - 1], args.model
        )
        self.last = time.perf_counter()
        self.sync = True
        self.accept("window-event", self.window_event)

    def window_event(self, window):
        if (
            window == self.base.win
            and hasattr(window, "getProperties")
            and not window.getProperties().getForeground()
        ):
            self.inputs.keys.clear()
            if self.screen == "race" and self.session.mode != "Learning":
                self.show("pause")

    def choose(self, track, slot=None):
        if self.fleet is not None:
            slot = slot or self.session.ai.model
        self.session = Session(track, self.root, slot or "A")
        self.rebuild()

    def rebuild(self):
        if self.fleet is not None:
            self.fleet.destroy()
            self.scene.destroy()
        t = self.session.track
        self.scene = Scenery(self.base, t, self.settings["quality"])
        self.fleet = Fleet(self.base, t, COLORS[self.settings["paint"]])
        self.sync = True

    def notify(self, msg):
        self.notice = msg
        self.expire = time.monotonic() + 3.5

    def confirm(self, request, message):
        if self.confirmation == request and time.monotonic() < self.expire:
            self.confirmation = None
            self.notice = ""
            return True
        self.confirmation = request
        self.notify(message + "   Select again to confirm.")
        return False

    def show(self, name):
        if name == "settings":
            self.settings_back = self.screen
        if name in ("tracks", "records"):
            self.course_mode = "Manual"
            self.library = []
            self.page = self.highlight = 0
            courses = self.tracks.copy()
            for path in sorted((self.root / "tracks").glob("*.json")):
                try:
                    courses.append(load_track(path))
                except (OSError, ValueError) as exc:
                    logging.warning("Skipping %s: %s", path, exc)
            for t in courses:
                times = [
                    Replay.load(record_path(self.root, t.key, s)).time
                    for s in ("player", self.session.ai.model)
                ]
                self.library.append((t, *times))
        if name == "home":
            self.testing = False
            self.session.restart("Manual")
            self.paused = False
        self.screen = name
        self.c.focus = 0
        self.c.buttons = []
        self.panel = ""
        self.sync = True

    def start(self, mode, countdown=True):
        self.session.restart(mode)
        self.timer = StepClock()
        self.show("race")
        self.paused = False
        self.countdown = 3.0 if countdown and not self.session.automatic else 0
        if self.countdown:
            self.audio.play("tick")
        if mode == "Learning":
            self.open_panel("lab")

    def open_panel(self, which):
        self.inputs.keys.difference_update(
            ("arrow_up", "arrow_down", "arrow_left", "arrow_right", "pad-face_a")
        )
        self.panel = which
        self.c.focus = 0
        self.c.buttons = []

    def back(self):
        if self.screen == "race":
            if self.panel:
                self.open_panel("")
            else:
                self.show("pause")
        elif self.screen == "pause":
            self.show("race")
        elif self.screen == "settings":
            self.show(self.settings_back)
        elif self.screen == "files" or self.testing and self.screen == "results":
            self.show("editor")
        elif self.screen == "home":
            self.c.focus = 6
        else:
            self.show("home")

    def type_char(self, char):
        if (
            self.screen == "editor"
            and self.editor.naming
            and char.isascii()
            and char.isprintable()
            and len(self.editor.draft) < 32
        ):
            self.editor.draft += char

    def key(self, k):
        if self.screen == "editor" and self.editor.naming:
            if k == "backspace":
                self.editor.draft = self.editor.draft[:-1]
            elif k == "enter":
                self.action("ed:rename")
                self.editor.naming = False
            elif k == "escape":
                self.editor.naming = False
            return
        if k == "escape":
            self.back()
            return
        if k == "f11":
            self.settings["fullscreen"] = not self.settings["fullscreen"]
            self.action("display")
            return
        if self.screen == "race":
            if k in ("t", "g"):
                what = "graph" if k == "g" else "lab"
                self.open_panel("" if self.panel == what else what)
                return
            if k == "r":
                self.action("retry")
            if k == "f" and not self.session.automatic:
                self.session.recover()
                self.notify("Recovered   /   Practice run")
            if k == "c":
                self.action("set:camera")
            if k == "p":
                self.paused = not self.paused
                self.notify("Paused" if self.paused else "Resumed")
            if not self.panel:
                return
        if k == "enter":
            self.action(self.c.choice())
        elif k in ("arrow_up", "arrow_down", "tab"):
            self.c.move(-1 if k == "arrow_up" else 1)
        elif k in ("arrow_left", "arrow_right"):
            d = -1 if k == "arrow_left" else 1
            key = self.c.choice() or ""
            if key.startswith("set:") or key in ("explore", "model", "speed", "page"):
                self.action(key, d)
            elif self.screen == "editor":
                self.action("ed:prev" if d < 0 else "ed:next")
            else:
                self.c.move(d)
        elif self.screen == "editor" and k == "delete":
            self.action("ed:remove")

    def pointer(self):
        m = self.base.mouseWatcherNode
        if m and m.hasMouse():
            p = m.getMouse()
            pos = (
                int((1 + p.x / self.overlay.getSx()) * 640),
                int((1 - p.y / self.overlay.getSz()) * 360),
            )
            if pos != self.last_pos:
                self.c.pointer(pos)
                self.last_pos = pos

    def click(self):
        if self.screen == "editor" and self.editor.naming:
            self.key("enter")
            return
        self.pointer()
        self.c.pointer(self.c.mouse)
        self.action(self.c.hover)

    def change_setting(self, key, d):
        if key == "render":
            if not self.session.automatic:
                self.notify("Rendering can be disabled while AI drives.")
                return
            self.rendering = not self.rendering
            return
        value = self.settings[key]
        if isinstance(value, bool):
            value = not value
        elif key == "camera":
            value = (value + d) % 4
        elif key == "resolution":
            value = (value + d) % len(RESOLUTIONS)
        else:
            lo, hi, step = {"fov": (55, 110, 5), "scale": (80, 100, 5)}.get(key, (0, 100, 5))
            value += step * d
            value = lo if value > hi else hi if value < lo else value
        self.settings[key] = value
        if key == "quality":
            self.rebuild()
        if key not in ("resolution", "fullscreen"):
            self.save_settings()

    def save_settings(self):
        write_json(self.root / "settings.json", self.settings)

    def action(self, key, d=1):
        if not key:
            return
        self.audio.play("click")
        try:
            self.dispatch(key, d)
        except (ValueError, OSError) as exc:
            self.notify(str(exc))

    def dispatch(self, key, d):
        s = self.session
        ai = s.ai
        if key != "reset" and key != "ed:new":
            self.confirmation = None
        if key in ("home", "garage", "editor", "settings", "tracks", "records"):
            self.show(key)
        elif key == "page":
            self.page = (self.page + d) % math.ceil(len(self.library) / 8)
            self.highlight = self.c.focus = 0
        elif key.startswith("course:"):
            self.testing = False
            self.choose(self.library[self.page * 8 + int(key[7:])][0])
            self.start(self.course_mode)
        elif key == "traincourses":
            self.show("tracks")
            self.course_mode = "Learning"
        elif key == "lab":
            self.start("Learning")
        elif key in ("panel", "graph"):
            if self.screen == "results":
                self.start("Manual", False)
                self.paused = True
            elif self.screen != "race":
                self.show("race")
                self.paused = True
            self.open_panel("lab" if key == "panel" else "graph")
        elif key == "closepanel":
            self.open_panel("")
        elif key.startswith("chart:"):
            self.chart = int(key[6:])
        elif key.startswith("mode:"):
            mode = key[5:]
            if mode == "Competition" and s.rival.time is None:
                self.notify("Complete a learning run in this model slot to unlock its ghost.")
                return
            self.start(mode)
        elif key == "toggle":
            if not s.automatic:
                self.start("Learning")
            else:
                self.paused = not self.paused
        elif key in ("retry", "restart"):
            panel = self.panel
            self.start(s.mode, False)
            self.open_panel(panel)
        elif key == "resume":
            self.paused = False
            self.show("race")
        elif key == "back":
            self.back()
        elif key == "speed":
            self.speed = (self.speed + d) % len(SPEEDS)
        elif key == "explore":
            ai.exploration = (round(10 * ai.exploration) + d) % 11 / 10
            if not ai.save():
                raise OSError("Unable to save exploration setting")
            self.notify("Exploration applies from next training attempt")
        elif key == "save":
            self.notify("Model saved" if ai.save() else "Could not save this model")
        elif key in ("load", "model", "reset"):
            if key == "reset":
                if not self.confirm("reset", f"Erase model {ai.model}, its history and AI ghost?"):
                    return
                s.reset_model()
                self.notify("Model reset")
            else:
                slot = (
                    ai.model
                    if key == "load"
                    else ai.models[(ai.models.index(ai.model) + d) % len(ai.models)]
                )
                loaded = s.select_model(slot)
                self.notify(f"Loaded model {slot}" if loaded else f"Starting fresh in slot {slot}")
            if s.mode == "Competition" and not s.rival.time:
                s.restart("Manual")
        elif key.startswith("paint:"):
            self.settings["paint"] = int(key[6:])
            self.fleet.paint(COLORS[self.settings["paint"]])
            self.save_settings()
        elif key.startswith("set:"):
            self.change_setting(key[4:], d)
        elif key == "display":
            props = WindowProperties()
            props.setSize(*RESOLUTIONS[self.settings["resolution"]])
            props.setFullscreen(self.settings["fullscreen"])
            if not self.smoke:
                self.base.win.requestProperties(props)
            self.save_settings()
        elif key.startswith("ed:"):
            part = key[3:]
            self.editor.action(part.lstrip("-"), self, -1 if part.startswith("-") else d)
        elif key == "quit":
            self.base.userExit()

    def simulate(self, dt):
        s = self.session
        if self.screen != "race" or self.paused:
            return
        if self.countdown > 0:
            previous = math.ceil(self.countdown)
            self.countdown = max(0, self.countdown - dt)
            if previous != math.ceil(self.countdown):
                self.audio.play("go" if not self.countdown else "tick")
            return
        r = s.race
        gate, crashes = r.checkpoint, r.crashes
        mult = SPEEDS[self.speed] if s.automatic else 1
        n = self.timer.budget(dt, mult)
        deadline = (
            time.perf_counter() + (0.012 if self.rendering else 0.028) if s.automatic else None
        )
        self.steps += s.advance(n, self.inputs.read(), deadline)
        if r.checkpoint > gate:
            self.audio.play("checkpoint")
        if r.crashes > crashes:
            self.audio.play("crash")
        if s.over and s.mode != "Learning" and (s.automatic or s.race.finished):
            if s.race.finished:
                self.audio.play("finish")
            self.show("results")
        if s.error or s.ai.save_error:
            self.notify("Could not save   /   " + (s.error or s.ai.save_error))

    def draw(self, dt):
        self.c.begin()
        c = self.c
        s = self.session
        r = s.race
        screen = self.screen
        racing = screen == "race"
        showroom = screen in ("home", "garage")
        hidden = not self.rendering and s.automatic
        show3d = showroom or screen in ("pause", "results") or (racing and not hidden)
        if show3d:
            self.base.render.show()
            ghost = (
                s.ghost.at(r.ticks) if self.settings["ghost"] or s.mode == "Competition" else None
            )
            rays = ray_distances(r) if self.settings["sensors"] and racing else None
            self.fleet.update(
                Car() if showroom else r.car,
                ghost,
                dt if racing else 0,
                4 if showroom else self.settings["camera"],
                self.settings["fov"],
                self.settings["shake"],
                rays,
                r.controls,
                r.crashes,
            )
        else:
            self.base.render.hide()
        self.audio.update(r, racing and not self.paused and not s.over and not hidden)
        if racing:
            hud.draw(self)
        elif screen in ("pause", "results"):
            menus.pause(self)
        else:
            if not showroom:
                c.s.fill(NAVY)
            if screen == "editor":
                self.editor.draw(c)
            elif screen == "files":
                self.editor.draw_files(c)
            else:
                getattr(menus, screen)(self)
        if self.paused and racing and (not self.panel or not s.automatic):
            c.box(360, 312, 334, 74, NAVY)
            c.text("PAUSED   /   P TO RESUME", 527, 349, 24, WHITE, 2, "center")
        if self.settings["metrics"]:
            c.box(38, 697, 745, 23, NAVY)
            c.text(self.metrics, 49, 708, 15, TEAL, 1)
        if self.notice and time.monotonic() < self.expire:
            c.box(172, 7, 936, 43, NAVY)
            c.box(172, 7, 5, 43, RED)
            c.text(self.notice, 640, 28, 18, WHITE, 1, "center", 896)
        aspect = self.base.getAspectRatio() / (16 / 9)
        scale = self.settings["scale"] / 100 if racing else 1
        self.overlay.setScale(scale * min(1, 1 / aspect), 1, scale * min(1, aspect))
        surface = c.s
        if self.padding is not None:
            self.padding.fill((0, 0, 0, 0))
            self.padding.blit(surface, (0, 304))
            surface = self.padding
        self.tex.setRamImage(pg.image.tobytes(surface, "BGRA", True))

    def frame(self, task):
        now = time.perf_counter()
        elapsed = now - self.last
        self.last = now
        dt = 0 if self.sync else min(elapsed, 0.15)
        self.sync = False
        self.pointer()
        self.simulate(dt)
        self.draw(dt)
        self.frames += 1
        self.total += elapsed
        if self.total >= 0.5:
            self.sps = self.steps / self.total
            self.fps = self.frames / self.total
            cpu = self.process.cpu_percent()
            ram = self.process.memory_info().rss // 1048576
            gpu = gpu_usage() if self.settings["metrics"] else ""
            self.metrics = (
                f"{self.fps:.0f} FPS      CPU {cpu:.0f}%      {gpu}RAM {ram} MB      "
                f"{self.sps:.0f} STEPS/S      {self.sps / 120:.2f}x SIM"
            )
            self.total = self.frames = self.steps = 0
        return task.cont

    def smoke_test(self, capture):
        from panda3d.core import Filename, PNMImage

        def shot(name):
            self.draw(1 / 60)
            for _ in range(2):
                self.base.graphicsEngine.renderFrame()
            image = PNMImage()
            if not self.base.win.getScreenshot(image):
                raise RuntimeError("Missing frame")
            if image.getXSize() < 640 or image.getYSize() < 360:
                raise RuntimeError("Invalid render size")
            colors = {
                tuple(round(v * 255) for v in image.getXel(x, y))
                for x in range(0, image.getXSize(), 11)
                for y in range(0, image.getYSize(), 11)
            }
            if len(colors) < 8:
                raise RuntimeError(f"Empty frame: {name}")
            if capture:
                capture.mkdir(exist_ok=True, parents=True)
                if not image.write(Filename.fromOsSpecific(str(capture.resolve() / f"{name}.png"))):
                    raise OSError("Screenshot failed")

        shot("menu")
        self.key("enter")
        shot("tracks")
        self.key("enter")
        shot("grid")
        self.key("r")
        self.inputs.down("w")
        self.simulate(0.1)
        if self.session.race.car.speed <= 0:
            raise RuntimeError("No drive input")
        self.inputs.keys.discard("w")
        self.key("escape")
        shot("pause")
        self.action("settings")
        shot("settings")
        self.key("escape")
        self.action("resume")
        self.key("t")
        self.action("mode:Learning")
        self.session.advance(800)
        shot("lab")
        self.action("toggle")
        ticks = self.session.race.ticks
        self.simulate(0.1)
        if self.session.race.ticks != ticks:
            raise RuntimeError("Pause failed")
        self.action("toggle")
        self.action("set:render")
        shot("simulation")
        self.action("set:render")
        self.session.advance(8000)
        if self.session.ai.stats.completed < 1:
            raise RuntimeError("No learning result")
        self.key("g")
        shot("analytics")
        self.action("mode:Competition")
        if self.session.mode != "Competition" or self.session.ghost.time is None:
            raise RuntimeError("Competition ghost missing")
        self.action("mode:Demonstration")
        self.simulate(0.1)
        self.session.advance(1020)
        shot("race")
        self.session.advance(30000)
        self.simulate(0.01)
        if self.screen != "results":
            raise RuntimeError("Missing results")
        shot("results")
        self.action("home")
        for key in ("garage", "records", "editor"):
            self.action(key)
            shot(key)
            self.key("escape")
        print("Offscreen check passed on", self.base.win.getGsg().getDriverRenderer())


def launch(root, args):
    settings = read_settings(root)
    if args.windowed:
        settings.update(resolution=1, fullscreen=False)
    w, h = RESOLUTIONS[settings["resolution"]]
    opts = f"""window-title PolyRacer
win-size {w} {h}
fullscreen {int(settings["fullscreen"])}
audio-library-name null
sync-video true
textures-power-2 {"up" if args.smoke and sys.platform == "win32" else "none"}
show-frame-rate-meter false
framebuffer-multisample 1
multisamples 4
"""
    if args.smoke:
        opts += (
            "window-type offscreen\nframebuffer-multisample 0\nmultisamples 0\nload-display "
            + ("p3tinydisplay" if sys.platform == "win32" else "p3headlessgl")
        )
    loadPrcFileData("", opts)
    from direct.showbase.ShowBase import ShowBase

    base = ShowBase()
    game = Game(base, root, args, settings)
    try:
        if args.smoke:
            game.smoke_test(args.capture)
        else:
            base.taskMgr.add(game.frame, "drive")
            base.run()
    finally:
        game.ignoreAll()
        game.audio.stop()
        base.destroy()


def run(args):
    if args.smoke:
        with tempfile.TemporaryDirectory() as tmp:
            launch(Path(tmp), args)
    else:
        launch(data_root(), args)
