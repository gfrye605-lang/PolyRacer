"""Compact race telemetry and the in-race model switchboard."""

from math import ceil
from .canvas import NAVY, DIM, WHITE, TEAL, MUTED, RED, GOLD, draw_map
from .session import MODES, SPEEDS
from .storage import clock
from .menus import label


def speed_text(speed):
    return "MAX" if speed is None else f"{speed:g}x"


def panel(app):
    c = app.c
    s = app.session
    ai = s.ai
    c.box(808, 28, 442, 662, NAVY)
    c.box(808, 28, 442, 4, RED)
    c.text("AI LAB", 832, 73, 38, WHITE, 3)
    c.button(937, 52, 108, 38, "Courses", "traincourses", size=15)
    c.button(1050, 52, 111, 38, "Analytics", "graph", size=15)
    c.button(1166, 52, 60, 38, "X", "closepanel")
    c.text("DRIVER", 832, 118, 15, MUTED, 1)
    for i, mode in enumerate(MODES):
        c.button(
            832 + 200 * (i % 2),
            140 + 47 * (i // 2),
            194,
            41,
            mode,
            "mode:" + mode,
            primary=s.mode == mode,
        )
    c.row(832, 250, 394, 42, "model", "Policy slot", "Model " + ai.model)
    c.row(832, 297, 394, 42, "explore", "Exploration", f"{ai.exploration:.0%}")
    c.row(832, 344, 394, 42, "speed", "AI speed", speed_text(SPEEDS[app.speed]))
    for i, (key, name) in enumerate(
        [("sensors", "Sensor rays"), ("ghost", "Best ghost"), ("render", "Render 3D")]
    ):
        value = label(app, key) if key != "render" else ("On" if app.rendering else "Off")
        c.row(832, 391 + i * 47, 394, 42, "set:" + key, name, value)
    for i, (key, title) in enumerate([("save", "Save"), ("load", "Load"), ("reset", "Reset")]):
        c.button(832 + i * 133, 543, 128, 38, title, key)
    c.button(832, 594, 194, 44, "Restart", "retry")
    caption = "Start training" if not s.automatic else "Resume" if app.paused else "Pause"
    c.button(1032, 594, 194, 44, caption, "toggle", primary=True)
    c.text("Left / right to adjust    ·    Switches restart the run", 832, 661, 15, MUTED)


def draw(app):
    c = app.c
    s = app.session
    r = s.race
    t = s.track
    automatic = s.automatic
    if not app.rendering and automatic:
        c.box(0, 0, 1280, 720, NAVY)
        c.text("SIMULATION ONLY", 50, 195, 33, WHITE, 3)
        draw_map(c, t, (94, 254, 510, 242), r.car.s)
    c.slash(18, 22, 299, 80, NAVY, 17)
    c.slash(18, 22, 6, 80, RED, 17)
    c.text(t.name.upper(), 56, 47, 24, WHITE, 3, limit=250)
    c.text(f"{s.mode}   /   Gate {r.checkpoint} of {len(t.checkpoints)}", 53, 79, 16, MUTED, 1)
    c.slash(348, 22, 263, 80, NAVY, 17)
    c.text(clock(r.time), 387, 47, 31, WHITE, 2)
    c.text("BEST   " + clock(s.ghost.time), 382, 79, 16, TEAL, 1)
    c.box(38, 111, 565, 4, DIM)
    c.box(38, 111, 565 * r.car.s / t.length, 4, RED)
    for gate in t.checkpoints:
        c.box(37 + 565 * gate / t.length, 108, 4, 10, GOLD)
    if automatic:
        c.box(38, 133, 367, 41, NAVY)
        ai = s.ai
        caption = "PAUSED" if app.paused else speed_text(SPEEDS[app.speed])
        c.text(
            f"MODEL {ai.model}    /    #{ai.stats.attempts + int(s.mode == 'Learning')}    /    {caption}    /    {app.sps:.0f} STEPS/S",
            52,
            153,
            16,
            TEAL,
            1,
            limit=338,
        )
    if app.countdown > 0:
        c.slash(578, 218, 106, 99, NAVY, 20)
        c.text(str(ceil(app.countdown)), 640, 262, 76, WHITE, 3, "center")
    elif r.time < 0.7 and not automatic:
        c.text("GO!", 640, 240, 71, WHITE, 3, "center")
    c.slash(18, 593, 194, 98, NAVY, 20)
    c.text(f"{round(abs(r.car.speed) * 3.6):03}", 44, 637, 73, WHITE, 3)
    c.text("KM/H", 158, 650, 17, MUTED, 1)
    c.slash(18, 684, 194, 7, DIM, 2)
    c.slash(18, 684, 194 * min(1, abs(r.car.speed) / 66), 7, RED, 2)
    c.slash(222, 651, 461, 40, NAVY, 9)
    c.text(
        "R   Restart       F   Recover       C   Camera       T   AI Lab       ESC   Pause",
        242,
        670,
        15,
        WHITE,
        1,
        limit=427,
    )
    if not app.panel:
        c.box(1082, 24, 168, 152, (*NAVY, 214))
        draw_map(c, t, (1104, 41, 124, 117), r.car.s, True)
        c.button(1090, 646, 160, 44, "T   /   AI Lab", "panel", size=16)
        if not automatic and r.time < 4:
            c.box(432, 364, 416, 44, NAVY)
            c.text(
                "WASD  or  Arrows    /    Drive         SPACE    /    Drift",
                640,
                386,
                17,
                WHITE,
                1,
                "center",
            )
    if s.over and not automatic and not r.finished:
        c.box(390, 264, 500, 118, NAVY)
        c.text("OFF COURSE", 640, 301, 38, RED, 3, "center")
        c.text("F    Checkpoint       /       R    Restart", 640, 349, 21, WHITE, 1, "center")
    if app.panel == "lab":
        panel(app)
    if app.panel == "graph":
        from .analytics import draw as graph

        graph(app)
