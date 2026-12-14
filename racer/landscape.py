"""Parallax mountain skylines and deterministic roadside biomes."""

from __future__ import annotations

from dataclasses import dataclass
from math import cos, sin, tau
from random import Random
from typing import TYPE_CHECKING

from panda3d.core import CompassEffect, NodePath, Vec3

from .geometry import Batch, X, Y, Z, mix

if TYPE_CHECKING:
    from .tracks import Track


@dataclass(frozen=True)
class Palette:
    sky: int
    mist: int
    ridge: int
    peak: int
    water: int
    land: int
    foliage: int
    biome: str


PALETTES = (
    Palette(0x268CF5, 0xC4F3FF, 0x5184AD, 0xFFFFFF, 0x25ADC8, 0x77C997, 0x17856F, "alpine"),
    Palette(0x318ED6, 0xFFF1C6, 0xCD7562, 0xFFBB7B, 0xF0B677, 0xFAC678, 0x64986B, "mesa"),
    Palette(0x5A68CC, 0xFFD1C1, 0x866DAE, 0xFFB3A3, 0x7065B2, 0x494776, 0xF58B95, "city"),
    Palette(0x44ABC6, 0xFFF5CB, 0x548C90, 0xD9E8C2, 0x57ACAE, 0xA4B969, 0xEB9350, "autumn"),
    Palette(0x2167E8, 0xCBFBFD, 0x267EAA, 0x78CB9D, 0x00AFBF, 0xFBD685, 0x26AB67, "coast"),
    Palette(0x503BA3, 0xFFA890, 0x843E80, 0xFE927A, 0x914087, 0x643875, 0xD96888, "dusk"),
    Palette(0x5273B4, 0xE6FEFF, 0x6598C8, 0xF2FEFF, 0x6FC1D6, 0xE4F1FC, 0xC2DBF5, "ice"),
    Palette(0x101933, 0x6187BD, 0x313D72, 0x567AB0, 0x163869, 0x1F3454, 0x55DBF2, "night"),
)


def _sky(batch: Batch, palette: Palette, rng: Random) -> None:
    """Paint a surrounding cylinder in far-to-near order. It never writes depth."""
    horizon, blue = palette.mist, palette.sky
    rows = (-400, 2, 32, 100, 210, 500)
    colors = [
        mix(horizon, palette.water, 0.5),
        horizon,
        mix(horizon, blue, 0.16),
        mix(horizon, blue, 0.65),
        blue,
        mix(blue, 0x152C76, 0.35),
    ]
    for i in range(48):
        a, b = tau * i / 48, tau * (i + 1) / 48
        left, right = Vec3(sin(a) * 400, cos(a) * 400, 0), Vec3(sin(b) * 400, cos(b) * 400, 0)
        for j, height in enumerate(rows[1:]):
            batch.quad(
                left + Z * rows[j],
                right + Z * rows[j],
                right + Z * height,
                left + Z * height,
                colors[j],
                colors[j + 1],
            )
        for h, col in ((rows[0], colors[0]), (rows[-1], colors[-1])):
            batch.tri(left + Z * h, right + Z * h, Z * h, col)

    # Solar disc and corona
    night = palette.biome == "night"
    if night:
        stars = Random(88)
        for _ in range(390):
            angle = stars.random() * tau
            center = Vec3(cos(angle) * 260, sin(angle) * 260, stars.uniform(22, 175))
            radius = stars.uniform(0.11, 0.46)
            axis = Vec3(-sin(angle), cos(angle), 0) * radius
            batch.tri(center - axis, center + axis, center + Z * radius * 1.8, 0xDEF7FF)
    sun = Vec3(-0.49, 0.87, 0.25).normalized()
    tangent = sun.cross(Z).normalized()
    up = tangent.cross(sun)
    for i in range(36):
        x = tau * i / 36
        y = tau * (i + 1) / 36
        a, b = tangent * cos(x) + up * sin(x), tangent * cos(y) + up * sin(y)
        p = sun * 295
        glow = mix(horizon, 0xC7F8FF if night else 0xFFF8BB, 0.42)
        batch.quad(p + a * 18, p + b * 18, p + b * 22, p + a * 22, 0xFFFFEE, glow)
        batch.tri(p + a * 18, p + b * 18, p, 0xFFFFEE)

    # Flat-bottomed cloud banks. Nested angular caps are lit from above.
    for i in range(32):
        t = tau * i / 32 + rng.uniform(-0.07, 0.07)
        front, right = Vec3(sin(t), cos(t), 0), Vec3(cos(t), -sin(t), 0)
        center = front * 240 + Z * rng.uniform(21, 101)
        w = rng.uniform(12, 43)
        dark = mix(horizon, blue, 0.08)
        light = mix(horizon, 0xFFFFFF, 0.88 if palette.biome != "night" else 0.2)
        for j in range(3):
            p = center + right * w * (j - 1) * 0.55
            h = w * (0.54 if j == 1 else rng.uniform(0.11, 0.29))
            a, b, c, d = (
                p - right * w * 0.57,
                p - right * w * 0.21 + Z * h,
                p + right * w * 0.2 + Z * h,
                p + right * w * 0.68,
            )
            batch.quad(a, b, c, d, light)
            batch.tri(a, p - right * w * 0.28 - Z * 2, d, dark)
            batch.tri(c, p + right * w * 0.28, d, mix(horizon, light, 0.55))
        batch.tri(
            center - Z * 4 - right * w, center - Z * 4 + right * w * 0.4, center - Z * 5, dark
        )

    # Broken, faceted ridges, with an irregular snow line and coloured shadow planes.
    for layer, n in enumerate((27, 16)):
        for i in range(n):
            t = tau * i / n + rng.uniform(-0.08, 0.08)
            p = Vec3(sin(t) * 220, cos(t) * 220, 0)
            r = Vec3(cos(t), -sin(t), 0)
            w = (1.18 + layer * 0.18) * tau * 220 / n
            h = rng.uniform(28, 53) if layer == 0 else rng.uniform(7, 24)
            tip = p + Z * h + r * w * rng.uniform(-0.18, 0.18)
            left, mid, right = (
                p - r * w - Z * 14,
                p + r * rng.uniform(-0.35, 0.35) * w - Z * 14,
                p + r * w - Z * 14,
            )
            stone = mix(palette.ridge, horizon, 0.45 if layer == 0 else 0.19)
            bright = mix(stone, palette.peak, 0.18)
            shade = mix(stone, blue, 0.18)
            if palette.biome == "mesa":
                ledge = tip - r * w * 0.38
                far = tip + r * w * 0.44
                batch.quad(left, ledge, tip, mid, bright)
                batch.quad(right, far, tip, mid, shade)
                batch.quad(ledge, far, far - Z * 2.6, ledge - Z * 2.6, palette.peak)
                continue
            batch.tri(left, tip, mid, bright)
            batch.tri(right, tip, mid, shade)
            batch.tri(tip, mid, mid + r * (w * 0.16), stone)
            if not layer:
                snow = palette.peak
                lip = tip + (mid - tip) * 0.39
                for base, col in ((left, snow), (right, mix(snow, stone, 0.35))):
                    edge = tip + (base - tip) * 0.29
                    batch.tri(tip, edge, lip, col)
                    batch.tri(
                        edge,
                        edge * 0.48 + lip * 0.52,
                        tip + (base * 0.73 + mid * 0.27 - tip) * 0.39,
                        col,
                    )
                    batch.tri(
                        lip,
                        edge * 0.52 + lip * 0.48,
                        tip + (base * 0.31 + mid * 0.69 - tip) * 0.44,
                        col,
                    )


def _tree(batch: Batch, p: Vec3, height: float, palette: Palette, rng: Random) -> None:
    color = mix(palette.foliage, 0xFFF3B6, rng.uniform(0, 0.25))
    if palette.biome == "mesa":
        batch.box(p + Z * height * 0.5, X * 0.55, Y * 0.55, Z * height * 0.5, color)
        batch.box(p + Z * height * 0.55, X * 2, Y * 0.42, Z * 0.42, color)
        for side in (-1.6, 1.6):
            batch.box(
                p + Z * height * 0.68 + X * side, X * 0.42, Y * 0.42, Z * height * 0.17, color
            )
    elif palette.biome == "coast":
        batch.spire(p, 0.54, height * 1.3, 0xAA6952, 5)
        for i in range(7):
            t = i * tau / 7
            direction = Vec3(cos(t), sin(t), 0)
            q = p + Z * height
            a = q + direction * height * 0.4 + Z * 1.8
            end = q + direction * height * 0.72
            side = direction.cross(Z) * height * 0.17
            batch.quad(q, a + side, end, a, color)
            batch.quad(q, a - side, end, a, mix(color, 0x173042, 0.25))
    else:
        batch.spire(p, height * 0.06, height * 0.84, 0x705567, 5)
        for level in (0, 0.3):
            batch.spire(
                p + Z * height * (0.12 + level),
                height * (0.26 - level * 0.26),
                height * 0.65,
                color,
                5,
            )
            color = mix(color, 0xE5FFFC, 0.2)


def _tower(batch: Batch, p: Vec3, height: float, palette: Palette, rng: Random) -> None:
    side = rng.uniform(3.2, 8.5)
    batch.box(p + Z * height * 0.5, X * side, Y * side, Z * height * 0.5, palette.land)
    batch.box(p + Z * (height + 2), X * side * 0.72, Y * side * 0.72, Z * 2, palette.ridge)
    if height > 76:
        batch.spire(p + Z * (height + 4), 1, 11, 0xF8D1C2)
        batch.box(p + Z * (height + 14), X * 0.44, Y * 0.44, Z * 0.52, 0xFE4148)
    for i in range(4, int(height), 8):
        if rng.random() < 0.35:
            continue
        color = mix(palette.foliage, palette.land, rng.uniform(0.08, 0.72))
        batch.box(p + Z * i, X * (side + 0.1), Y * (side + 0.1), Z * 0.65, color)


def _island(
    batch: Batch,
    center: Vec3,
    radius: float,
    floor: float,
    palette: Palette,
    rng: Random,
    quality: bool,
) -> None:
    p = center
    rim = [
        p + Vec3(cos(t * tau / 9), sin(t * tau / 9), 0) * radius * rng.uniform(0.7, 1.05)
        for t in range(9)
    ]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        sun = rng.uniform(0.02, 0.35)
        cliff = mix(palette.ridge, 0x172A44, sun)
        batch.tri(p, a, b, mix(palette.land, 0x1F5969, sun * 0.45))
        bottom = Z * (floor - p.z)
        batch.quad(
            a - Z * 0.8, b - Z * 1.2, b + bottom, a + bottom, cliff, mix(cliff, palette.water, 0.45)
        )
        batch.quad(a, b, b - Z * 1.2, a - Z * 0.8, mix(palette.land, cliff, 0.52))
    if palette.biome in ("city", "night"):
        _tower(batch, p, rng.uniform(30, 105), palette, rng)
    else:
        count = int(radius * 0.4) if quality else 3
        for i in range(count):
            direction = Vec3(cos(i * 2.4), sin(i * 2.4), 0)
            root = p + direction * rng.uniform(0.05, 0.65) * radius
            _tree(batch, root, rng.uniform(5, 15), palette, rng)
            batch.tri(
                root - X * 1.5 + Z * 0.05,
                root + X * 1.5 + Z * 0.05,
                root + X * 5 - Y * 3 + Z * 0.05,
                mix(palette.land, 0x003254, 0.4),
            )


def _turbine(batch: Batch, p: Vec3, size: float, angle: float) -> None:
    """White metering mast and a tapered three-bladed rotor."""
    hub = p + Z * size
    batch.spire(p, size * 0.034, size * 1.18, 0xF0FBFF, 8)
    batch.box(hub, X * 1.5, Y * 2.8, Z * 1.5, 0xFAF9F5)
    hub -= Y * 3
    for i in range(3):
        t = angle + tau * i / 3
        a = Vec3(cos(t), 0, sin(t))
        b = Vec3(-sin(t), 0, cos(t))
        batch.quad(
            hub - b * 0.65,
            hub + a * size * 0.55,
            hub + a * size * 0.52 + b * 1,
            hub + a * size * 0.12 + b * 2,
            0xFCFEFF,
        )
        batch.tri(hub - b * 0.65, hub + a * size * 0.55, hub + a * size * 0.12 + b * 0.5, 0xACC7DB)
    batch.box(hub, X * 0.9, Y * 1.1, Z * 0.9, 0xFF5534)


def landscape(root: NodePath, camera: NodePath, track: Track, quality: bool) -> float:
    """Build the static scenery outside the road corridor. Return water elevation."""
    rng = Random(track.theme + 128)
    palette = PALETTES[track.theme]
    batch = Batch()
    _sky(batch, palette, rng)
    sky = batch.attach(root, "horizon")
    sky.set_effect(CompassEffect.make(camera, CompassEffect.P_pos))
    sky.set_depth_write(False)
    sky.set_depth_test(False)
    sky.set_bin("background", 0)
    sky.set_fog_off()
    route = [track.frame(s).pos for s in range(0, int(track.length) + 1, 6)]
    floor = min(p.z for p in route) - 22
    sea = Batch()
    xs = range(int(min(p.x for p in route)) - 600, int(max(p.x for p in route)) + 600, 64)
    ys = range(int(min(p.y for p in route)) - 600, int(max(p.y for p in route)) + 600, 64)
    for x in xs:
        for y in ys:
            p = Vec3(x, y, floor)
            sea.quad(p, p + X * 64, p + X * 64 + Y * 64, p + Y * 64, palette.water)
            if quality:
                for _ in range(5):
                    q = p + Vec3(rng.random() * 64, rng.random() * 64, 0.05)
                    sea.tri(
                        q,
                        q + X * rng.uniform(3, 17),
                        q + Y * rng.uniform(0.2, 1.2),
                        mix(palette.water, palette.mist, rng.uniform(0.13, 0.6)),
                    )
    sea.attach(root, "ocean")
    # Keep the full width of every piece clear even on tight hairpins or custom routes.
    batch = Batch()
    used = []

    def place(center: Vec3, radius: float, landmark: bool = False) -> None:
        if center.z <= floor or any(
            (p.x - center.x) ** 2 + (p.y - center.y) ** 2
            < (radius * 1.1 + track.width * 0.5 + 4) ** 2
            for p in route
        ):
            return
        if any((p - center).length_squared() < (radius + r) ** 2 for p, r in used):
            return
        used.append((center, radius))
        _island(batch, center, radius, floor, palette, rng, quality)
        if landmark and palette.biome in ("alpine", "coast", "ice", "autumn"):
            _turbine(batch, center, rng.uniform(32, 40), rng.random() * 2)

    for center, radius in (
        (Vec3(115, 95, -12), 38),
        (Vec3(-67, 130, -12), 38),
        (Vec3(40, 21, -6), 18),
        (Vec3(-43, 36, -6), 19),
    ):
        place(center, radius, radius > 30)
    for i in range(0, len(route), 5 if quality else 9):
        for sign in (-1, 1):
            distance = rng.uniform(39, 158)
            side = track.frame(i * 6).right
            offset = Vec3(side.x, side.y, 0) * distance * sign
            center = route[i] + offset + Z * rng.uniform(-16, 6)
            place(center, min(rng.uniform(12, 49), distance * 0.44), rng.random() < 0.1)
        if len(batch.data) > 750000:
            batch.attach(root, "shore")
            batch = Batch()
    if batch.data:
        batch.attach(root, "shore")
    return floor
