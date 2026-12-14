"""Menu and race layouts. Events and transitions live in desktop.py."""

import math
import pygame as pg
from .canvas import NAVY, MID, DIM, MUTED, WHITE, RED, GOLD, TEAL, draw_map
from .storage import COLORS, RESOLUTIONS, clock

CAMERAS = ("Chase", "Close", "Hood", "Overhead")
MEDALS = ("Gold", "Silver", "Bronze")
METALS = (GOLD, (211, 227, 241), (224, 148, 95))


def medal(track, t):
    if t is not None:
        for i, limit in enumerate(track.medals):
            if t <= limit:
                return MEDALS[i], METALS[i]
    return "—", MUTED


def wedge(c):
    pg.draw.polygon(c.s, NAVY, [(0, 0), (551, 0), (382, 720), (0, 720)])
    c.slash(382, 0, 7, 720, RED, 169)
    c.slash(394, 0, 3, 720, WHITE, 169)


def home(app):
    c = app.c
    wedge(c)
    c.logo(63, 89, 21)
    c.text("TIME TRIAL   /   MOTORSPORT", 112, 88, 16, MUTED, 1)
    x = c.text("POLY", 57, 165, 104, WHITE, 3)
    c.text("RACER", x - 10, 165, 104, RED, 3)
    for i, (name, key) in enumerate(
        [
            ("Time Trial", "tracks"),
            ("AI Lab", "lab"),
            ("Garage", "garage"),
            ("Track Editor", "editor"),
            ("Records", "records"),
            ("Settings", "settings"),
            ("Quit", "quit"),
        ]
    ):
        y = 264 + i * 53
        x = 62
        active = c.hit((x - 12, y - 23, 342, 47), key)
        if active:
            c.slash(x - 15, y - 23, 339, 47, RED, 11)
            c.slash(x + 329, y - 23, 5, 47, WHITE, 11)
            c.line((x + 293, y - 7), (x + 300, y), WHITE, 3)
            c.line((x + 300, y), (x + 293, y + 7), WHITE, 3)
        c.icon(key, x + 18, y, WHITE if active else MUTED)
        c.text(name.upper(), x + 51, y - 1, 27, WHITE, 2)
    c.text("V 0.1.0", 62, 672, 16, MUTED, 1)
    c.text("ENTER    Select      /      ESC    Back", 160, 672, 15, MUTED, 0)
    c.slash(926, 620, 354, 63, NAVY, 15)
    c.slash(926, 620, 6, 63, RED, 15)
    c.text("ON TRACK", 966, 637, 14, MUTED, 1)
    c.text(app.session.track.name.upper(), 964, 662, 25, WHITE, 3, limit=225)
    draw_map(c, app.session.track, (1192, 636, 54, 32), small=True)


def header(c, title, subtitle):
    c.logo(56, 65, 25)
    c.text(title, 116, 61, 49, WHITE, 3)
    c.text(subtitle, 58, 115, 18, MUTED, 0)


def records(app):
    c = app.c
    header(
        c, "PERSONAL RECORDS", f"Fastest clean finishes      /      AI slot {app.session.ai.model}"
    )
    for x, label in [(71, "COURSE"), (535, "MEDAL"), (734, "PERSONAL BEST"), (980, "AI BEST")]:
        c.text(label, x, 163, 16, MUTED, 1)
    for i, (track, t, rival) in enumerate(app.library[app.page * 8 :][:8]):
        y = 185 + i * 51
        c.box(56, y, 1168, 46, MID)
        c.text(track.name, 71, y + 22, 21, WHITE, 1, limit=430)
        title, color = medal(track, t)
        c.text(title, 535, y + 22, 19, color, 1)
        c.text(clock(t), 734, y + 22, 21)
        c.text(clock(rival), 980, y + 22, 21, TEAL)
    footer(app)


def footer(app):
    c = app.c
    c.button(56, 630, 146, 46, "Back", "back")
    if len(app.library) > 8:
        c.button(
            946,
            630,
            278,
            46,
            f"Courses    {app.page + 1} / {math.ceil(len(app.library) / 8)}    >",
            "page",
        )


def tracks(app):
    c = app.c
    header(
        c,
        "TRAIN ON A COURSE" if app.course_mode == "Learning" else "SELECT COURSE",
        "Select a course to start learning in the current model slot."
        if app.course_mode == "Learning"
        else "Choose a time trial. Beat the target times for gold, silver and bronze.",
    )
    rows = app.library[app.page * 8 :][:8]
    for i, (t, _, _) in enumerate(rows):
        y = 154 + i * 55
        active = c.hit((56, y, 524, 50), f"course:{i}")
        bg = RED if active else MID
        c.box(56, y, 524, 50, bg)
        c.text(f"{app.page * 8 + i + 1:02}", 77, y + 24, 22, WHITE if active else MUTED, 2)
        c.text(t.name, 133, y + 24, 21, WHITE, 1, limit=274)
        c.text(t.difficulty, 558, y + 24, 17, WHITE if active else MUTED, 0, "right", 128)
        if active:
            app.highlight = i
    t, best, _ = rows[min(app.highlight, len(rows) - 1)]
    c.box(611, 154, 613, 435, MID)
    c.text(
        f"{t.length / 1000:.2f} KM     /     {len(t.checkpoints)} CHECKPOINTS",
        643,
        188,
        17,
        MUTED,
        1,
    )
    draw_map(c, t, (687, 235, 460, 186))
    for i, m in enumerate(t.medals):
        x = 644 + i * 191
        c.text(MEDALS[i].upper(), x, 478, 16, METALS[i], 1)
        c.text(clock(m), x, 507, 27, WHITE, 2)
    c.line((643, 534), (1192, 534), DIM)
    c.text("Personal best", 643, 561, 18, MUTED)
    c.text(clock(best), 1192, 561, 22, WHITE, 1, "right")
    footer(app)
    c.text("Select a course to start", 263, 653, 18, MUTED)


def garage(app):
    c = app.c
    wedge(c)
    header(c, "GARAGE", "GT 07    /    Body paint")
    for i, color in enumerate(COLORS):
        x, y = 59 + i % 3 * 109, 195 + i // 3 * 100
        active = c.hit((x, y, 97, 84), f"paint:{i}")
        if active:
            c.box(x - 4, y - 4, 105, 92, WHITE)
        c.box(x, y, 97, 84, pg.Color(color))
        if i == app.settings["paint"]:
            c.box(x, y + 62, 97, 22, NAVY)
            c.text("APPLIED", x + 48, y + 73, 14, WHITE, 1, "center")
    c.button(59, 547, 312, 47, "Back", "back")


def label(app, key):
    val = app.settings[key]
    if key == "resolution":
        w, h = RESOLUTIONS[val]
        return f"{w} x {h}"
    if key == "camera":
        return CAMERAS[val]
    if key == "quality":
        return "High" if val else "Low"
    if isinstance(val, bool):
        return "On" if val else "Off"
    return str(val) + ("°" if key == "fov" else "%")


def settings(app):
    c = app.c
    header(
        c,
        "SETTINGS",
        "Click or use left / right to adjust. Display mode and resolution apply on confirmation.",
    )
    columns = [
        [
            ("camera", "View"),
            ("fov", "Field of view"),
            ("shake", "Camera shake"),
            ("ghost", "Best ghost"),
            ("metrics", "Performance"),
        ],
        [
            ("quality", "Scenery"),
            ("scale", "Interface scale"),
            ("resolution", "Resolution"),
            ("fullscreen", "Fullscreen"),
        ],
        [
            ("engine", "Engine"),
            ("tires", "Tire friction"),
            ("impacts", "Impacts"),
            ("race", "Race cues"),
            ("interface", "Interface"),
        ],
    ]
    for col, items in enumerate(columns):
        x = 56 + col * 394
        c.text(("DRIVING", "DISPLAY", "SOUND")[col], x, 179, 19, MUTED, 1)
        for i, (key, name) in enumerate(items):
            c.row(x, 208 + i * 59, 374, 52, "set:" + key, name, label(app, key))
        if col == 1:
            c.button(x, 444, 374, 52, "Apply display", "display", primary=True)
    c.text(
        "WASD / ARROWS    Drive       SPACE    Drift       C    Camera       R    Restart       F    Recover       T    AI Lab       G    Analytics",
        56,
        553,
        18,
        WHITE,
        1,
    )
    c.text(
        "Controller    /    Left stick to steer, triggers for throttle and brake, A to drift, Y to restart, X to recover, Start to pause.",
        56,
        585,
        17,
        MUTED,
    )
    c.button(56, 630, 146, 46, "Back", "back")


def pause(app):
    c = app.c
    title = "PAUSED" if app.screen == "pause" else "RESULTS"
    c.box(0, 0, 1280, 720, (8, 17, 31, 163))
    c.box(390, 51, 500, 618, NAVY)
    c.box(390, 51, 500, 6, RED)
    s = app.session
    c.text(title, 640, 111, 51, WHITE, 3, "center")
    c.text(f"{s.track.name}   /   {s.mode}", 640, 161, 18, MUTED, 1, "center", 450)
    race = s.race
    if app.screen == "results":
        c.text(clock(race.time) if race.finished else "DNF", 640, 229, 61, WHITE, 2, "center")
        award, color = medal(s.track, race.time) if race.finished else ("Attempt ended", RED)
        if race.respawns:
            award, color = "Practice  /  Respawn used", MUTED
        elif s.improved:
            award = "Personal best   /   " + award
        c.text(award, 640, 286, 22, color, 1, "center")
        target = s.previous
        comparison = "AI ghost" if s.mode == "Competition" else "Previous best"
        delta = (
            f"  ({race.time - target:+.3f} s)"
            if target and race.finished and not race.respawns
            else ""
        )
        c.text(f"{comparison}   {clock(target)}{delta}", 640, 326, 18, MUTED, 0, "center")
        items = [
            ("Race again", "restart"),
            ("AI Lab", "panel"),
            ("Change course", "tracks"),
            ("Main menu", "home"),
        ]
        y = 373
    else:
        items = [
            ("Resume", "resume"),
            ("Restart", "restart"),
            ("AI Lab", "panel"),
            ("Settings", "settings"),
            ("Change course", "tracks"),
            ("Main menu", "home"),
        ]
        y = 229
    if app.testing:
        items[-2] = ("Return to editor", "editor")
    for i, (title, action) in enumerate(items):
        c.button(438, y + 64 * i, 404, 54, title, action, primary=i == 0)
