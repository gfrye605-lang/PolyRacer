"""Snap-chain construction with selectable geometry, course trimming and undo."""

from bisect import bisect_left
from copy import deepcopy
from pathlib import Path
import math
import os
import sys
import subprocess

import pygame as pg

from .tracks import make_track, load_track, KINDS
from .canvas import NAVY, MID, DIM, TEAL, WHITE, RED, MUTED, GOLD, route


def open_directory(path: Path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


class Editor:
    def __init__(self, root):
        self.root = root
        self.history = []
        self.files = []
        self.page = 0
        self.top = False
        self.naming = False
        self.new()

    def new(self):
        self.adopt(
            make_track(
                [
                    {"type": "straight", "length": 220, "checkpoint": True},
                    {"type": "right"},
                    {"type": "straight", "length": 180},
                ],
                "My Circuit",
            )
        )
        self.index = 1

    def adopt(self, t):
        self.history.clear()
        self.track = t
        self.index = 0
        self.naming = False
        self.page = 0
        self.refresh()

    def refresh(self):
        self.points, self.at = route(self.track, (100, 180, 627, 324), not self.top)

    def validate(self):
        t = self.track
        return make_track(
            t.pieces, t.name, t.theme, t.width, t.rotation, medals=t.medals, difficulty=t.difficulty
        )

    def change(self, action, direction=1):
        t = self.track
        pieces = deepcopy(t.pieces)
        i = self.index
        p = pieces[i]
        angle = t.rotation
        width = t.width
        name = t.name
        theme = t.theme
        if action in KINDS:
            i += 1
            pieces.insert(i, {"type": action})
        elif action == "undo":
            if self.history:
                self.track, self.index = self.history.pop()
                self.refresh()
            return
        elif action == "remove":
            pieces.pop(i)
            i = max(i - 1, 0)
        elif action == "cp":
            p["checkpoint"] = not p["checkpoint"]
        elif action in ("up", "down"):
            j = min(max(0, i + (-1 if action == "up" else 1)), len(pieces) - 1)
            pieces[i], pieces[j] = pieces[j], pieces[i]
            i = j
        elif action in ("prev", "next"):
            self.index = (i + (-1 if action == "prev" else 1)) % len(pieces)
            return
        elif action == "start":
            pieces = pieces[i:]
            i = 0
        elif action == "finish":
            pieces = pieces[: i + 1]
        elif action == "view":
            self.top = not self.top
            self.refresh()
            return
        elif action == "angle":
            p["angle"] += 15 * direction
        elif action == "length":
            p["length"] += 10 * direction
        elif action == "turn":
            angle += 15 * direction
        elif action == "width":
            width += direction
        elif action == "theme":
            theme = (theme + direction) % 8
        elif action == "rename":
            name = self.draft.strip()
        else:
            raise ValueError("Unknown edit")
        track = make_track(pieces, name, theme, width, angle, preview=True)
        self.history.append((self.track, self.index))
        del self.history[:-24]
        self.index = i
        self.track = track
        self.refresh()

    def select(self, pos):
        s = min(range(0, int(self.track.length) + 1, 5), key=lambda i: math.dist(self.at(i), pos))
        self.index = bisect_left(self.track.ends, s)

    def browse(self, exchange=False):
        self.folder = self.root / ("exchange" if exchange else "tracks")
        self.files = sorted(self.folder.glob("*.json"))
        self.page = 0

    def action(self, key, app, d=1):
        if key == "map":
            self.select(app.c.mouse)
        elif key == "name":
            self.draft = self.track.name
            self.naming = True
        elif key == "new":
            if app.confirm("new", "Replace this design with a new layout?"):
                self.new()
        elif key in ("load", "import"):
            self.browse(key == "import")
            app.show("files")
        elif key == "folder":
            open_directory(self.folder)
        elif key == "browse":
            self.page = (self.page + d) % max(1, math.ceil(len(self.files) / 8))
        elif key.startswith("file"):
            self.adopt(load_track(self.files[int(key[4:])]))
            app.show("editor")
        elif key in ("save", "export"):
            t = self.validate()
            folder = self.root / ("exchange" if key == "export" else "tracks")
            path = folder / f"{t.key}.json"
            t.save(path)
            app.notify(f"{'Exported' if key == 'export' else 'Saved'}   /   {path}")
        elif key in ("test", "train"):
            track = self.validate()
            app.testing = True
            app.choose(track)
            app.start("Manual" if key == "test" else "Learning")
        else:
            self.change(key, d)

    def draw_files(self, c):
        c.text("COURSE FILES", 70, 82, 52, WHITE, 3)
        c.text(str(self.folder), 70, 139, 20, TEAL, 0, limit=1120)
        if not self.files:
            c.text("No JSON files here. Add a course and reopen this list.", 70, 240, 22)
        for i, f in enumerate(self.files[self.page * 8 :][:8]):
            c.button(70, 174 + i * 51, 1140, 45, f.name, "ed:file" + str(self.page * 8 + i))
        c.button(70, 620, 155, 46, "Back", "back")
        c.button(240, 620, 250, 46, "Open folder", "ed:folder")
        if len(self.files) > 8:
            c.button(1010, 620, 200, 46, f"Page {self.page + 1}   >", "ed:browse")

    def draw(self, c):
        t = self.track

        def button(x, y, w, h, label, key, active=False):
            c.button(x, y, w, h, label, "ed:" + key, primary=active, size=16)

        c.text("TRACK EDITOR", 46, 54, 42, WHITE, 3)
        button(
            292, 33, 270, 44, self.draft + "|" if self.naming else t.name + "    /   Rename", "name"
        )
        for i, label in enumerate(("New", "Load", "Save", "Import", "Export", "Undo")):
            button(580 + i * 95, 33, 90, 44, label, label.lower())
        c.button(1150, 33, 84, 44, "Exit", "back")
        c.box(46, 100, 731, 455, MID)
        for x in range(66, 777, 24):
            for y in range(120, 550, 24):
                c.box(x, y, 2, 2, DIM)
        c.hit((46, 155, 731, 400), "ed:map")
        c.text(
            f"{t.length:.0f} M     /     {len(t.checkpoints)} GATE{'S' if len(t.checkpoints) != 1 else ''}     /     {len(t.pieces)} PIECES",
            66,
            132,
            17,
            MUTED,
            1,
        )
        button(596, 113, 164, 36, "Top view" if not self.top else "3D projection", "view")
        pg.draw.lines(c.s, NAVY, False, self.points, 16)
        pg.draw.lines(c.s, WHITE, False, self.points, 8)
        a = int(t.ends[self.index - 1] if self.index else 0) // 5
        b = int(t.ends[self.index]) // 5
        pg.draw.lines(c.s, RED, False, self.points[a : b + 1], 10)
        for pos in t.ends:
            pg.draw.circle(c.s, GOLD if pos in t.checkpoints else DIM, self.at(pos), 6)
        for v, label, color in [
            (self.points[0], "START", TEAL),
            (self.points[-1], "FINISH", WHITE),
        ]:
            pg.draw.circle(c.s, color, v, 9)
            c.box(v[0] - 29, v[1] - 31, 58, 20, NAVY)
            c.text(label, v[0], v[1] - 21, 15, color, 1, "center")
        x = 798
        p = t.pieces[self.index]
        button(x, 100, 62, 40, "<", "prev")
        button(1170, 100, 62, 40, ">", "next")
        c.text(
            f"{self.index + 1:02}    {p['type'].replace('_', ' ').upper()}",
            1016,
            118,
            25,
            WHITE,
            2,
            "center",
        )
        y = 153
        for label, key, val in [
            ("Length", "length", f"{p['length']} m"),
            ("Bend", "angle", f"{p.get('angle', 0)} deg"),
            ("Road width", "width", f"{t.width:g} m"),
            ("Rotation", "turn", f"{t.rotation} deg"),
            ("Landscape", "theme", str(t.theme + 1)),
        ]:
            locked = (key == "angle" and "angle" not in p) or (
                key == "length" and p["type"] in ("loop", "jump")
            )
            c.text(label, x + 6, y + 17, 18, MUTED)
            if not locked:
                button(x + 215, y, 47, 35, "-", "-" + key)
                button(x + 385, y, 47, 35, "+", key)
            c.text(
                val if not locked or key == "length" else "—",
                x + 323,
                y + 17,
                17,
                WHITE,
                1,
                "center",
            )
            y += 42
        button(x, 370, 213, 39, "Move earlier", "up")
        button(x + 220, 370, 213, 39, "Move later", "down")
        button(x, 416, 213, 39, "Set start here", "start")
        button(x + 220, 416, 213, 39, "Set finish here", "finish")
        button(x, 462, 213, 39, "Checkpoint: " + ("ON" if p["checkpoint"] else "OFF"), "cp")
        button(x + 220, 462, 213, 39, "Remove piece", "remove")
        c.text("Trim at a straight to set the start or finish.", x, 531, 16, MUTED)
        c.text("INSERT AFTER SELECTION", 46, 583, 17, MUTED, 1)
        for i, key in enumerate(KINDS):
            button(46 + i % 5 * 147, 604 + i // 5 * 41, 142, 36, key.replace("_", " ").title(), key)
        button(x, 604, 211, 77, "Train AI", "train")
        button(x + 219, 604, 213, 77, "Test drive", "test", True)
