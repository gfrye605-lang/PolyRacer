"""Mouse and keyboard immediate-mode racing UI in a 1280 x 720 design space."""

from functools import lru_cache
from pathlib import Path
import math
import pygame as pg

NAVY = (12, 22, 39)
MID = (26, 41, 62)
DIM = (45, 62, 82)
MUTED = (164, 185, 203)
WHITE = (248, 250, 249)
RED = (248, 67, 36)
GOLD = (255, 200, 78)
TEAL = (88, 235, 198)
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


@lru_cache(maxsize=80)
def font(size, style):
    face = (
        "Barlow-SemiBold",
        "Barlow-Bold",
        "BarlowCondensed-Bold",
        "BarlowCondensed-ExtraBoldItalic",
    )[style]
    return pg.font.Font(str(FONTS / (face + ".ttf")), size)


class Canvas:
    def __init__(self):
        pg.font.init()
        self.s = pg.Surface((1280, 720), pg.SRCALPHA)
        self.buttons = []
        self.focus = 0
        self.mouse = (-1, -1)
        self.hover = None

    def begin(self):
        self.s.fill((0, 0, 0, 0))
        self.buttons = []

    def move(self, step):
        self.hover = None
        self.focus = (self.focus + step) % max(1, len(self.buttons))

    def pointer(self, pos):
        self.mouse = pos
        self.hover = None
        for i, (box, action) in enumerate(self.buttons):
            if box.collidepoint(pos):
                self.hover = action
                self.focus = i
                break

    def choice(self):
        if self.buttons:
            return self.buttons[self.focus % len(self.buttons)][1]

    def hit(self, box, key):
        active = self.focus == len(self.buttons)
        self.buttons.append((pg.Rect(box), key))
        return active

    def text(self, msg, x, y, size=20, color=WHITE, style=0, align="left", limit=None):
        face = font(size, style)
        image = face.render(str(msg), True, color)
        if limit and image.get_width() > limit:
            image = pg.transform.smoothscale(image, (int(limit), image.get_height()))
        rect = image.get_rect()
        setattr(rect, "mid" + align if align != "center" else "center", (int(x), int(y)))
        self.s.blit(image, rect)
        return rect.right

    def box(self, x, y, w, h, color):
        pg.draw.rect(self.s, color, (x, y, w, h))

    def slash(self, x, y, w, h, color, skew=10):
        pg.draw.polygon(
            self.s, color, [(x + skew, y), (x + w + skew, y), (x + w, y + h), (x, y + h)]
        )

    def line(self, p, q, color=WHITE, width=2):
        pg.draw.line(self.s, color, p, q, width)

    def logo(self, x, y, size):
        for i in range(3):
            self.slash(x + i * size * 0.49, y - size * 0.5, size * 0.34, size, RED, size * 0.32)

    def button(self, x, y, w, h, label, key, *, primary=False, chosen=False, size=18):
        focus = self.hit((x, y, w, h), key)
        bg = RED if primary else WHITE if focus else DIM if chosen else MID
        self.box(x, y, w, h, bg)
        if focus and primary:
            self.box(x, y, 5, h, WHITE)
        if chosen and not focus:
            self.box(x, y, 4, h, TEAL)
        self.text(
            label, x + w / 2, y + h / 2, size, NAVY if bg == WHITE else WHITE, 1, "center", w - 15
        )

    def row(self, x, y, w, h, key, label, value):
        focus = self.hit((x, y, w, h), key)
        self.box(x, y, w, h, WHITE if focus else MID)
        self.text(label, x + 14, y + h / 2, 18, NAVY if focus else WHITE, 0, limit=w * 0.57)
        self.text(
            str(value), x + w - 14, y + h / 2, 18, RED if focus else TEAL, 1, "right", w * 0.38
        )

    def icon(self, name, x, y, color):
        def lines(points, closed=False):
            pg.draw.lines(self.s, color, closed, [(x + a, y + b) for a, b in points], 2)

        def dot(a, b, r=2, width=0):
            pg.draw.circle(self.s, color, (x + a, y + b), r, width)

        if name == "tracks":
            lines([(-9, 11), (-9, -10), (9, -10), (9, 2), (-9, 2)])
            for i in range(4):
                for j in range(3):
                    if (i + j) % 2 == 0:
                        self.box(x - 8 + 4 * i, y - 10 + 4 * j, 5, 4, color)
        elif name == "lab":
            self.box(x - 8, y - 8, 17, 17, color)
            self.box(x - 6, y - 6, 13, 13, NAVY if color == WHITE else WHITE)
            self.box(x - 3, y - 3, 7, 7, color)
            for a in (-5, 0, 5):
                for b in (-1, 1):
                    lines([(a, 8 * b), (a, 12 * b)])
                    lines([(8 * b, a), (12 * b, a)])
        elif name == "garage":
            lines([(-10, 6), (-10, 0), (-6, -8), (6, -8), (10, 0), (10, 6)], True)
            lines([(-9, -2), (9, -2)])
            for i in (-1, 1):
                dot(i * 6, 2)
                lines([(i * 8, 6), (i * 8, 9)])
        elif name == "editor":
            lines([(-10, 6), (3, -7), (8, -2), (-5, 11), (-11, 12)], True)
            lines([(4, -8), (7, -11), (12, -6), (9, -3)])
            lines([(-8, 5), (-4, 9)])
        elif name == "records":
            lines([(-7, -9), (7, -9), (6, 0), (0, 5), (-6, 0)], True)
            lines([(0, 5), (0, 10)])
            lines([(-5, 10), (5, 10)])
            for i in (-1, 1):
                lines([(7 * i, -6), (11 * i, -6), (10 * i, -1), (6 * i, 1)])
        elif name == "settings":
            for i in (-7, 0, 7):
                lines([(-10, i), (10, i)])
                dot(4 if i else -4, i, 3)
        elif name == "quit":
            pg.draw.arc(self.s, color, (x - 10, y - 9, 21, 21), math.pi * 0.71, math.pi * 2.29, 2)
            lines([(0, -11), (0, 0)])


def route(track, rect, oblique=False):
    """Fit an orthographic map into rect with optional elevation projection."""
    x, y, w, h = rect

    def project(s):
        p = track.point(s)
        return (p.x + 0.48 * p.y, -0.67 * p.y - p.z + 0.21 * p.x) if oblique else (p.x, -p.y)

    points = [project(i) for i in range(0, int(track.length) + 1, 5)]
    xs, ys = zip(*points)
    scale = min(w / max(max(xs) - min(xs), 1), h / max(max(ys) - min(ys), 1))
    ox = x + w / 2 - (min(xs) + max(xs)) / 2 * scale
    oy = y + h / 2 - (min(ys) + max(ys)) / 2 * scale

    def at(s):
        a, b = project(s)
        return int(ox + a * scale), int(oy + b * scale)

    return [(int(ox + a * scale), int(oy + b * scale)) for a, b in points], at


def draw_map(c, track, rect, player=None, small=False):
    pts, at = route(track, rect)
    pg.draw.lines(c.s, DIM, False, pts, 6 if small else 12)
    pg.draw.lines(c.s, WHITE, False, pts, 2 if small else 5)
    for s in track.checkpoints:
        pg.draw.circle(c.s, GOLD, at(s), 3 if small else 6)
    pg.draw.circle(c.s, TEAL, pts[0], 4 if small else 8)
    pg.draw.circle(c.s, RED, pts[-1], 4 if small else 8)
    if player is not None:
        pg.draw.circle(c.s, NAVY, at(player), 7)
        pg.draw.circle(c.s, TEAL, at(player), 5)
