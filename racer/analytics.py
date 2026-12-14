"""Interactive attempt history and live telemetry for a single driver slot."""

from __future__ import annotations

from collections import deque

import pygame as pg

from .canvas import DIM, GOLD, MID, MUTED, NAVY, RED, TEAL, WHITE, Canvas
from .learning import Stats
from .storage import clock

CHARTS = ("Time", "Reward", "Success", "Best", "Average")
TITLES = ("Finish time", "Reward", "Success / 10 runs", "Personal best", "Mean / 10 runs")
LEFT, RIGHT = 760, 1230


def series(history: list[dict], chart: int) -> list[float | None]:
    """Keep missing finishes as gaps, including windows with no finishes."""
    if chart in (0, 1, 3):
        key = {0: "time", 1: "reward", 3: "best"}[chart]
        return [row[key] for row in history]
    recent = deque(maxlen=10)
    values = []
    for row in history:
        recent.append(row["time"])
        times = [t for t in recent if t is not None]
        if chart == 2:
            values.append(100 * len(times) / len(recent))
        else:
            values.append(sum(times) / len(times) if times else None)
    return values


def _value(chart: int, value: float | None) -> str:
    if value is None:
        return "DNF" if chart == 0 else "--"
    if chart == 1:
        return f"{value:+,.1f}"
    if chart == 2:
        return f"{value:.0f}%"
    return f"{value:.3f} s"


def _chart(c: Canvas, stats: Stats, chart: int) -> None:
    for i, name in enumerate(CHARTS):
        c.button(LEFT + i * 95, 250, 90, 32, name, f"chart:{i}", chosen=i == chart, size=16)

    x0, y0, w, h = 830, 334, 395, 107
    values = series(stats.history, chart)
    n = len(values)
    first = stats.attempts - n + 1
    c.text(TITLES[chart].upper(), LEFT, 305, 16, MUTED, 1)
    usable = [v for v in values if v is not None]
    if not usable:
        c.box(LEFT, 326, 470, 145, MID)
        msg = (
            "No finishes in this history" if n else "Complete a learning attempt to start the graph"
        )
        c.text(msg, 995, 398, 18, MUTED, align="center")
        return

    low, high = min(usable), max(usable)
    if chart == 2:
        low, high = 0, 100
    elif high == low:
        low, high = low - 1, high + 1
    for frac in (0, 0.5, 1):
        y = y0 + round(h * frac)
        c.line((x0, y), (x0 + w, y), DIM, 1)
        tick = high - (high - low) * frac
        value = f"{tick:.0f}%" if chart == 2 else f"{tick:.{3 if high - low < 0.1 else 1}f}"
        c.text(value, x0 - 9, y, 15, MUTED, 0, "right", 61)

    def x_at(i):
        return x0 + round(i / (n - 1) * w) if n > 1 else x0 + w // 2

    def y_at(v):
        return y0 + round((high - v) / (high - low) * h)

    mx, my = c.mouse
    hover = x0 <= mx <= x0 + w and y0 - 8 <= my <= y0 + h + 8
    selected = round((mx - x0) / w * (n - 1)) if hover else n - 1
    value = values[selected]
    c.text(
        f"#{first + selected}   /   {_value(chart, value)}", RIGHT, 305, 18, TEAL, 1, "right", 255
    )
    if hover:
        c.line((x_at(selected), y0), (x_at(selected), y0 + h), MUTED, 1)
    last = None
    for i, v in enumerate(values):
        x = x_at(i)
        if v is None:
            if chart == 0:
                c.box(x - 2, y0 + h - 3, 4, 6, RED)
            last = None
            continue
        point = x, y_at(v)
        if last is not None:
            if chart == 3:
                c.line(last, (x, last[1]), TEAL)
                last = (x, last[1])
            c.line(last, point, TEAL)
        if n < 32 or last is None:
            pg.draw.circle(c.s, TEAL, point, 3)
        last = point
    if value is not None:
        pg.draw.circle(c.s, WHITE, (x_at(selected), y_at(value)), 5)
    if n > 1:
        c.text(f"#{first}", x0, 462, 14, MUTED)
        c.text(f"#{stats.attempts}", x0 + w, 462, 14, MUTED, align="right")
    c.text("ATTEMPTS", x0 + w // 2, 462, 14, MUTED, 1, "center")


def _controls(c: Canvas, inputs) -> None:
    for i, (name, val, color) in enumerate(
        (
            ("Steer", inputs.steer, WHITE),
            ("Throttle", inputs.throttle, TEAL),
            ("Brake", inputs.brake, RED),
        )
    ):
        x = LEFT + 160 * i
        c.text(name, x, 631, 16, MUTED)
        percent = f"{val:+.0%}" if not i else f"{val:.0%}"
        c.text(percent, x + 150, 631, 16, WHITE, 1, "right")
        c.box(x, 651, 150, 8, DIM)
        if i:
            c.box(x, 651, round(150 * val), 8, color)
        else:
            center = x + 75
            distance = round(75 * val)
            c.box(center + min(0, distance), 651, abs(distance), 8, color)
            c.box(center - 1, 648, 2, 14, MUTED)


def draw(app) -> None:
    c, session = app.c, app.session
    ai, race = session.ai, session.race
    stats = ai.stats
    c.box(740, 28, 510, 662, NAVY)
    c.box(740, 28, 510, 4, RED)
    c.text("ANALYTICS", LEFT, 64, 34, WHITE, 3)
    c.button(1037, 47, 105, 35, "Controls", "panel", size=17)
    c.button(1150, 47, 80, 35, "Close", "closepanel", size=17)

    active = session.mode == "Learning"
    attempts = stats.attempts + int(active and not session.over)
    c.text(f"MODEL {ai.model}   /   {session.mode.upper()}", LEFT, 104, 16, TEAL, 1)
    c.text(
        f"{'ATTEMPT' if active else 'ATTEMPTS'}  {attempts:,}",
        RIGHT,
        104,
        16,
        WHITE,
        1,
        "right",
        204,
    )
    c.line((LEFT, 123), (RIGHT, 123), DIM, 1)
    rate = f"{stats.completed / stats.attempts:.1%}" if stats.attempts else "--"
    for i, (title, value, detail) in enumerate(
        (
            ("CURRENT", race.time, f"{stats.completed:,} finished"),
            ("BEST", stats.best, f"{stats.failed:,} failed"),
            ("AVERAGE", stats.average, f"{rate} success"),
        )
    ):
        x = LEFT + i * 160
        c.text(title, x, 146, 15, MUTED, 1)
        c.text(clock(value), x, 178, 33, GOLD if i == 1 and stats.best else WHITE, 2, limit=150)
        c.text(detail, x, 214, 17, MUTED, 0, limit=150)
    _chart(c, stats, app.chart)
    c.line((LEFT, 482), (RIGHT, 482), DIM, 1)

    hours, remainder = divmod(int(stats.duration), 3600)
    duration = f"{hours:02}:{remainder // 60:02}:{remainder % 60:02}"
    reward = f"{ai.reward:+,.1f}" if session.automatic else "--"
    for i, (name, value) in enumerate(
        (
            ("SPEED", f"{race.car.speed * 3.6:.0f} km/h"),
            ("CHECKPOINT", f"{race.checkpoint} / {len(session.track.checkpoints)}"),
            ("REWARD", reward),
            ("TRAINING TIME", duration),
            ("STEPS / SEC", f"{app.sps:,.0f}"),
            ("EXPLORATION", f"{ai.exploration:.0%}" if active else "Off"),
        )
    ):
        x, y = LEFT + i % 3 * 160, 505 + i // 3 * 55
        c.text(name, x, y, 15, MUTED, 1)
        c.text(value, x, y + 24, 21, WHITE, 1, limit=150)
    c.line((LEFT, 609), (RIGHT, 609), DIM, 1)
    _controls(c, race.controls)
