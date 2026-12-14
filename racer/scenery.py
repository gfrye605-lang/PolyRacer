"""Static circuit meshes, wayfinding and start grid for the Panda3D scene."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from panda3d.core import Filename, Fog, NodePath, TextNode, Vec3

from .geometry import Batch, Z, mix, rgb
from .landscape import PALETTES, landscape

if TYPE_CHECKING:
    from direct.showbase.ShowBase import ShowBase
    from .tracks import Frame, Track

NAVY = 0x15223A
VERMILION = 0xFF4625
WHITE = 0xF8FAF9
AQUA = 0x10EDCC
STEEL = 0x53617A
_FONT = Path(__file__).resolve().parents[1] / "assets/fonts/BarlowCondensed-ExtraBoldItalic.ttf"


def gate_positions(track: Track) -> dict[int, tuple[str, int]]:
    """World gantries keyed by distance for mesh generation and camera clearance."""
    gates = {}
    if track.ends[0] >= 60:
        gates[38] = ("POLYRACER", VERMILION)
    for i, distance in enumerate(track.checkpoints, 1):
        gates[int(distance)] = (f"CP   {i:02}", AQUA)
    gates[int(track.length)] = ("FINISH", VERMILION)
    return gates


def _slashes(mesh: Batch, p: Vec3, x: Vec3, z: Vec3, color: int) -> None:
    for i in (-1, 0, 1):
        a = p + x * (i * 0.48 - 0.4) - z * 0.5
        b = a + x * 0.32
        mesh.quad(a, b, b + z + x * 0.46, a + z + x * 0.46, color)


def _gate(
    mesh: Batch, parent: NodePath, font, frame: Frame, width: float, label: str, color: int
) -> None:
    p, r, f, u = frame.pos, frame.right, frame.forward, frame.up
    board = p + u * 7
    mesh.box(board, r * (width + 1.2), f * 0.62, u * 1.24, NAVY)
    mesh.box(board - u * 1.17, r * (width + 1.24), f * 0.65, u * 0.09, color)
    for side in (-1, 1):
        x = r * side
        leg = p + x * (width + 0.5)
        mesh.box(leg + u * 3.5, x * 0.48, f * 0.55, u * 3.5, NAVY)
        mesh.box(leg + u * 3.1, x * 0.52, f * 0.63, u * 1.65, color)
        mesh.box(leg + u * 6.97, x * 0.66, f * 0.75, u * 1.34, color)
        _slashes(mesh, board + x * (width - 2.22) - f * 0.66, r * 1.05, u * 1.27, color)
        for i in range(2):
            q = leg - x * (i * 0.46 + 0.58) + u * 7.99 - f * 0.65
            mesh.quad(q, q - x * 0.32, q - x * 0.21 - u * 2.06, q + x * 0.11 - u * 2.06, WHITE)
    text = TextNode(label)
    text.set_align(TextNode.A_center)
    text.set_font(font)
    text.set_text(label)
    text.set_text_color(*rgb(WHITE), 1)
    node = parent.attach_new_node(text)
    node.set_pos(board - u * 0.68 - f * 0.71)
    node.look_at(node.get_pos() + f, u)
    node.set_scale(min(1.95, (width * 2 - 6.8) / text.get_width()))

    if label == "POLYRACER":
        # Narrow shade cast across the launch straight, clear of the rails.
        a = p - r * (width - 4) - f * 3 + u * 0.028
        b = p + r * (width - 1.3) - f * 3 + u * 0.028
        mesh.quad(a, b, b - f * 2.25, a - f * 2.25, 0x596781)
        mesh.quad(a, b, b + f * 0.14, a + f * 0.14, 0x596781, 0x6D7F98)
        mesh.quad(
            a, a - f * 2.25, a - f * 2.25 - r * 1.4 - f * 1.16, a - r * 1.4 - f * 0.64, 0x596781
        )

    if label == "FINISH":
        n = int(width) * 2
        for i in range(n):
            for j in range(2):
                a = p + r * (i - n / 2) - f * j + u * 0.025
                mesh.quad(a, a + r, a + r - f, a - f, WHITE if (i + j) % 2 else NAVY)
    else:
        for i, c in enumerate((WHITE, color, WHITE)):
            a = p - r * width + f * (i * 0.31) + u * 0.028
            mesh.quad(a, a + f * 0.3, a + f * 0.3 + r * width * 2, a + r * width * 2, c)


def _flag(mesh: Batch, frame: Frame, edge: float, color: int) -> None:
    p, r, f, u = frame.pos, frame.right, frame.forward, frame.up
    x = r if edge > 0 else -r
    p = p + r * edge
    mesh.box(p + u * 3.35, r * 0.07, f * 0.065, u * 3.45, STEEL)
    a = p + u * 1.6
    end = a + x * 1.58 + f * 0.82
    tip = p + u * 6.8
    mesh.quad(a, end + u * 0.58, tip + x * 1.58 + f * 0.82, tip, color)
    _slashes(
        mesh,
        a + x * 0.78 + u * 4.19 + f * 0.35,
        r * 0.74 + f * (0.37 if edge > 0 else -0.37),
        u * 0.93,
        WHITE,
    )


def _arrow(mesh: Batch, frame: Frame, edge: float) -> None:
    """High contrast warning boards on the outside of bends."""
    p, r, f, u = frame.pos, frame.right, frame.forward, frame.up
    p = p + r * edge
    mesh.box(p + u * 1.95, r * 0.14, f * 0.11, u * 1.4, STEEL)
    x = (r if edge < 0 else -r) * 0.85 + f * 0.58
    y = x.cross(u).normalized()
    if y.dot(f) > 0:
        y = -y
    mesh.box(p + u * 2.37, x * 2.2, y * 0.1, u * 1.28, NAVY)
    for i in (-1, 1):
        a = p + u * 2.37 + y * 0.13 + x * (0.02 + 0.91 * i)
        for z in (-1, 1):
            b = a - x * 0.8 + u * 1.02 * z
            mesh.quad(a, b, b + x * 0.78, a + x * 0.78, 0xFFD449)


def _ramp_marker(mesh: Batch, frame: Frame, edge: float) -> None:
    """Draw three large chevrons at the end of each takeoff."""
    p = frame.pos + frame.up * 0.061
    for sign in (-1, 1):
        side = p + frame.right * (edge - 1.6) * sign - frame.forward * 2.3
        depth = frame.forward * 1.65
        mesh.quad(p, side, side - depth, p - depth, 0xFFCF3C)


def _span(mesh: Batch, a: Frame, b: Frame, edge: float, s: int, surface: int) -> None:
    """Join adjacent knots, matching the simulation's bank, pitch and wall height."""

    def strip(x: float, y: float, col: int, z: float = 0, h: float = 0, end: int | None = None):
        mesh.quad(
            a.pos + a.right * x + a.up * z,
            b.pos + b.right * x + b.up * z,
            b.pos + b.right * y + b.up * h,
            a.pos + a.right * y + a.up * h,
            col,
            end,
        )

    lane = edge * 0.32
    strip(-lane, lane, surface)
    for side in (-1, 1):
        x = side * edge
        v = side * lane
        dash = s % 14 < 4 and s > 22
        strip(v, v + side * 0.14, 0xC6D0DF if dash else surface)
        strip(v + side * 0.14, x - side * 1.35, surface, end=mix(surface, NAVY, 0.30))
        strip(x - side * 1.35, x - side * 1.12, WHITE)
        strip(x - side * 1.12, x - side * 0.78, STEEL)
        strip(x - side * 0.78, x, WHITE if s % 8 < 4 else VERMILION)
        strip(x, x, 0x2B3952, 0, 0.77, 0x4D617B)
        if s % 10 == 0:
            strip(x - side * 0.02, x - side * 0.02, WHITE, 0.40, 0.56)
        strip(x, x + side * 0.43, 0xFFE289 if s % 16 < 2 else WHITE, 0.77, 0.77)
        strip(x + side * 0.43, x + side * 0.43, STEEL, 0.77, -0.8, NAVY)
    strip(-edge - 0.43, edge + 0.43, NAVY, -0.8, -0.8)


def _grid(mesh: Batch, track: Track) -> None:
    a = track.frame(0)
    p, r, f, u = a.pos, a.right, a.forward, a.up
    for i in range(-2, 3):
        if abs(i) * 4.3 + 1.8 > track.width / 2 - 1.5:
            continue
        q = p + r * i * 4.3 + f * (2.72 - abs(i) * 2.7) + u * 0.016
        for sign in (-1, 1):
            x = r * sign
            corner = q + x * 1.66
            mesh.quad(q, corner, corner - f * 0.16, q - f * 0.16, WHITE)
            mesh.quad(
                corner, corner - x * 0.14, corner - x * 0.14 - f * 2.1, corner - f * 2.1, WHITE
            )
            end = corner - f * 5.6
            mesh.quad(end, end - x * 0.14, end - x * 0.14 + f * 0.82, end + f * 0.82, WHITE)
        mesh.quad(
            q - r * 0.92 + f * 0.06,
            q + r * 0.92 + f * 0.06,
            q + r * 0.92 + f * 0.38,
            q - r * 0.92 + f * 0.38,
            VERMILION,
        )


class Scenery:
    def __init__(self, base: ShowBase, track: Track, quality: bool) -> None:
        self.root = base.render.attach_new_node("circuit")
        palette = PALETTES[track.theme]
        fog = Fog("sea mist")
        fog.set_color(*rgb(palette.mist))
        fog.set_linear_range(28, 490 if quality else 335)
        self.root.set_fog(fog)
        self.root.set_light_off()
        floor = landscape(self.root, base.camera, track, quality)
        font = base.loader.load_font(str(Filename.from_os_specific(str(_FONT))))
        self._road(track, floor, quality, font)

    def _road(self, track: Track, floor: float, quality: bool, font) -> None:
        mesh = Batch()
        edge = track.width / 2
        gates = gate_positions(track)
        asphalt = mix(0x717F98, PALETTES[track.theme].ridge, 0.1)
        _grid(mesh, track)
        route = [track.frame(i).pos for i in range(0, int(track.length) + 1, 6)]
        jumps = set()
        for piece, end in zip(track.pieces, track.ends):
            if piece["type"] == "jump":
                lip = end - piece["length"] + 60
                jumps.update(lip - d for d in (6, 14, 22))

        def sample(s: int) -> Frame:
            frame = track.frame(s)
            if 0 <= s <= track.length:
                return frame
            extension = s if s < 0 else s - track.length
            return replace(frame, pos=frame.pos + frame.forward * extension)

        a = sample(-22)
        s = -22
        while s < track.length + 22:
            step = 1 if (quality and (a.bank or a.vertical_curve or s % 2)) else 2
            b = sample(s + step)
            if not a.gap:
                _span(mesh, a, b, edge, s, asphalt)
                if s in jumps:
                    _ramp_marker(mesh, a, edge)
                if s in gates:
                    _gate(mesh, self.root, font, a, edge, *gates[s])
                if s % 40 == 0 and not a.pitch and not a.bank:
                    drop = (a.pos.z - floor) / 2
                    # A bridge support must never hang through another road below.
                    if not any(
                        p.z < a.pos.z - 2
                        and (a.pos.x - p.x) ** 2 + (a.pos.y - p.y) ** 2 < (edge + 4) ** 2
                        for p in route
                    ):
                        mesh.box(
                            a.pos - Z * (drop + 0.2),
                            a.right * 1.8,
                            a.forward * 1.6,
                            Z * (drop - 0.2),
                            STEEL,
                        )
                if a.curve and not a.pitch and s % 32 == 0:
                    _arrow(mesh, a, (edge + 1.5) * (-1 if a.curve > 0 else 1))
                if (
                    s in (10, 18, 26, 44, 58)
                    or 0 < s < track.length
                    and (s % 120 == 0 and not a.pitch)
                ):
                    for side in (-1, 1):
                        _flag(mesh, a, side * (edge + 0.5), NAVY if s % 16 == 2 else VERMILION)
                if s % 128 == 0:
                    mesh.attach(self.root, "road")
                    mesh = Batch()
            a = b
            s += step
        if mesh.data:
            mesh.attach(self.root, "road")

    def destroy(self) -> None:
        self.root.remove_node()
