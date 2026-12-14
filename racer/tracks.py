"""Validated, snap-together road geometry shared by physics, AI, editor and renderer.

A course is a chain of pieces. Each exit defines the next entry's position and
tangent. Distances are arc lengths in metres, including ramps and inversions.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from hashlib import sha256
from math import cos, pi, radians, sin, tau
from pathlib import Path

from panda3d.core import Vec3

KINDS = ("straight", "right", "left", "bank_right", "bank_left", "rise", "drop", "jump", "loop")
_DEFAULT_LENGTH = {"straight": 120, "rise": 160, "drop": 160, "jump": 180, "loop": 200}
_MAX_FILE_SIZE = 64 * 1024
_TRACKS = Path(__file__).resolve().parents[1] / "data" / "tracks"


@dataclass(frozen=True, slots=True)
class Frame:
    """Road coordinates. Positive curve turns right, positive bank lowers the right edge."""

    pos: Vec3
    forward: Vec3
    right: Vec3
    up: Vec3
    curve: float
    bank: float
    pitch: float
    gap: bool
    yaw: float
    vertical_curve: float


def _number(value: object, label: str, low: int, high: int) -> float:
    if type(value) not in (float, int) or not low <= value <= high:
        raise ValueError(f"{label} must be between {low} and {high}")
    return float(value)


def _grid(value: object, label: str, low: int, high: int, step: int) -> int:
    value = _number(value, label, low, high)
    if value % step:
        raise ValueError(f"{label} must use steps of {step}")
    return int(value)


def _piece(piece: dict) -> dict:
    if not isinstance(piece, dict) or piece.get("type") not in KINDS:
        raise ValueError("Unknown piece")
    kind = piece["type"]
    bend = kind.endswith(("right", "left"))
    if set(piece) - {"type", "length", "checkpoint", "angle"}:
        raise ValueError("Unknown piece property")
    checkpoint = piece.get("checkpoint", False)
    if type(checkpoint) is not bool:
        raise ValueError("Checkpoint must be true or false")
    spec = {"type": kind, "checkpoint": checkpoint}
    if bend:
        spec["angle"] = _grid(piece.get("angle", 90), "Angle", 30, 180, 15)
    elif "angle" in piece:
        raise ValueError("Only turns have an angle")
    default = _DEFAULT_LENGTH.get(kind, 140)
    if kind in ("loop", "jump"):
        spec["length"] = _grid(piece.get("length", default), kind, default, default, 10)
    elif bend:
        spec["length"] = _grid(piece.get("length", default), "Turn length", 80, 400, 10)
    else:
        spec["length"] = _grid(piece.get("length", default), "Length", 20, 800, 10)
    return spec


def _profile(piece: dict, s: float) -> tuple[float, float, float, float, float, bool]:
    """Local yaw, pitch, bank, lateral curvature, vertical curvature, gap."""
    kind = piece["type"]
    length = piece["length"]
    u = s / length
    if "angle" in piece:
        angle = radians(piece["angle"]) * (1 if kind.endswith("right") else -1)
        # Linear curvature transitions remove the steering impulse of a circle join.
        ramp = min(18, length / 5)
        edge = min(s, length - s)
        rate = angle / (length - ramp)
        if edge < ramp:
            yaw = rate * edge**2 / (2 * ramp)
        else:
            yaw = rate * (edge - ramp / 2)
        if u > 0.5:
            yaw = angle - yaw
        bank = 0
        if kind.startswith("bank"):
            t = min(1, edge / (2 * ramp))
            bank = radians(25 if angle > 0 else -25) * t * t * (3 - 2 * t)
        return yaw, 0, bank, rate * min(1, edge / ramp), 0, False
    if kind in ("rise", "drop"):
        peak = min(radians(29), 0.0014 * length) * (1 if kind == "rise" else -1)
        return 0, peak * sin(pi * u) ** 2, 0, 0, peak * pi * sin(tau * u) / length, False
    if kind == "jump":
        if s < 60:
            return 0, radians(10) * s / 60, 0, 0, radians(10) / 60, False
        return 0, 0, 0, 0, 0, s < 84
    if kind == "loop" and 10 <= s < 190:
        # A helix with an eased side-step separates entry and exit by 26 m.
        # Rotate first about the entry right axis, then the local up axis.
        pitch = (s - 10) * tau / 180
        yaw = 0.294 * sin(pitch / 2) ** 2
        return yaw, pitch, 0, 0.294 * pi / 180 * sin(pitch), tau / 180 * cos(yaw), False
    return 0, 0, 0, 0, 0, False


def _basis(base: float, yaw: float, pitch: float, bank: float) -> tuple[Vec3, Vec3, Vec3]:
    sy, cy = sin(base), cos(base)
    ahead = Vec3(sy, cy, 0)
    right = Vec3(cy, -sy, 0)
    up = Vec3(0, 0, 1)
    if pitch:
        ahead, up = ahead * cos(pitch) + up * sin(pitch), up * cos(pitch) - ahead * sin(pitch)
    if yaw:
        ahead, right = ahead * cos(yaw) + right * sin(yaw), right * cos(yaw) - ahead * sin(yaw)
    if bank:
        right, up = right * cos(bank) - up * sin(bank), up * cos(bank) + right * sin(bank)
    return ahead, right, up


def _sample(pieces: list[dict], rotation: int) -> list[Frame]:
    """Precompute 1 m knots, integrating the unit tangent at interval midpoints."""
    frames = []
    base = radians(rotation)
    pos = Vec3(0)
    for piece in pieces:
        for i in range(piece["length"]):
            yaw, pitch, bank, curve, vertical, gap = _profile(piece, i)
            frames.append(
                Frame(
                    pos,
                    *_basis(base, yaw, pitch, bank),
                    curve,
                    bank,
                    pitch,
                    gap,
                    base + yaw,
                    vertical,
                )
            )
            mid = _profile(piece, i + 0.5)
            pos = pos + _basis(base, *mid[:3])[0]
        base += _profile(piece, piece["length"])[0]
    frames.append(Frame(pos, *_basis(base, 0, 0, 0), 0, 0, 0, False, base, 0))
    return frames


@dataclass(slots=True)
class Track:
    name: str
    key: str
    difficulty: str
    width: float
    length: float
    checkpoints: list[float]
    medals: list[float]
    theme: int
    pieces: list[dict]
    rotation: int
    ends: list[float]
    _frames: list[Frame] = field(repr=False, compare=False)

    def frame(self, s: float) -> Frame:
        if s <= 0:
            return self._frames[0]
        if s >= self.length:
            return self._frames[-1]
        i = int(s)
        t = s - i
        a = self._frames[i]
        if not t:
            return a
        b = self._frames[i + 1]
        # Do not smooth away the jump lip or interpolate backwards through an inversion.
        if b.gap and not a.gap:
            return Frame(
                a.pos * (1 - t) + b.pos * t,
                a.forward,
                a.right,
                a.up,
                a.curve,
                a.bank,
                a.pitch,
                False,
                a.yaw,
                a.vertical_curve,
            )
        k = 1 - t
        f = (a.forward * k + b.forward * t).normalized()
        # Project out interpolation error. Even a small component of the right
        # vector along the tangent would add lateral speed at every tick.
        up = (a.right * k + b.right * t).cross(f).normalized()
        r = f.cross(up)
        pitch = b.pitch + (tau if b.pitch - a.pitch < -pi else 0)
        return Frame(
            a.pos * k + b.pos * t,
            f,
            r,
            up,
            a.curve * k + b.curve * t,
            a.bank * k + b.bank * t,
            a.pitch * k + pitch * t,
            a.gap,
            a.yaw * k + b.yaw * t,
            a.vertical_curve * k + b.vertical_curve * t,
        )

    def point(self, s: float, offset: float = 0.0, height: float = 0.0) -> Vec3:
        frame = self.frame(s)
        return frame.pos + frame.right * offset + frame.up * height

    def save(self, path: Path) -> None:
        data = {
            k: getattr(self, k)
            for k in ("name", "width", "theme", "rotation", "pieces", "medals", "difficulty")
        }
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _validate(frames: list[Frame], width: float) -> None:
    """Catch self-intersections while permitting bridges and loops."""
    cells = {}
    span = width + 2
    for i in range(0, len(frames), 4):
        p = frames[i].pos
        x, y, z = (int(v // span) for v in p)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j in cells.get((x + dx, y + dy, z + dz), ()):
                        if i - j < span * 2:
                            continue
                        d = p - frames[j].pos
                        if (
                            d.length_squared() < width**2
                            and abs(d.dot(frames[j].up)) < 6
                            and abs(d.dot(frames[i].up)) < 6
                        ):
                            raise ValueError(f"Overlapping road near {i} m")
        cells.setdefault((x, y, z), []).append(i)


def make_track(
    pieces: list[dict],
    name: str = "Workshop",
    theme: int = 0,
    width: float = 18,
    rotation: int = 0,
    *,
    preview: bool = False,
    medals: list[float] | None = None,
    difficulty: str = "Custom",
) -> Track:
    if not isinstance(pieces, list) or not 1 <= len(pieces) <= 64:
        raise ValueError("Use 1 to 64 pieces")
    for label, value in [("name", name), ("difficulty", difficulty)]:
        if not isinstance(value, str) or not re.fullmatch(
            r"[A-Za-z0-9][ A-Za-z0-9.'()_-]{0,31}", value
        ):
            raise ValueError(f"Invalid track {label}")
    theme = _grid(theme, "Theme", 0, 7, 1)
    width = _number(width, "Road width", 12, 24)
    rotation = _grid(rotation, "Rotation", -3600, 3600, 15) % 360
    pieces = [_piece(p) for p in pieces]
    ends, checkpoints = [], []
    length = 0
    for piece in pieces:
        length += piece["length"]
        ends.append(length)
        if piece["checkpoint"]:
            checkpoints.append(length)
    if length > 8000:
        raise ValueError("Maximum length is 8000 m")
    if medals is None:
        medals = [round(3 + length / v, 2) for v in (49, 43, 36)]
    if not isinstance(medals, list) or len(medals) != 3:
        raise ValueError("Provide gold, silver and bronze times")
    medals = [_number(x, "Medal time", 1, 3600) for x in medals]
    if not medals[0] < medals[1] < medals[2]:
        raise ValueError("Medal times must increase")
    if not preview:
        if pieces[0]["type"] != "straight" or pieces[-1]["type"] != "straight":
            raise ValueError("Start and finish with a straight")
        if not checkpoints or checkpoints[-1] >= length:
            raise ValueError("Place checkpoints before the finish")
    frames = _sample(pieces, rotation)
    if not preview:
        _validate(frames, width)
    geometry = json.dumps([pieces, width, rotation], sort_keys=True)
    key = "track-" + sha256(geometry.encode()).hexdigest()[:20]
    return Track(
        name,
        key,
        difficulty,
        width,
        length,
        checkpoints,
        medals,
        theme,
        pieces,
        rotation,
        ends,
        frames,
    )


def load_track(path: Path) -> Track:
    with path.open("rb") as stream:
        raw = stream.read(_MAX_FILE_SIZE + 1)
    if len(raw) > _MAX_FILE_SIZE:
        raise ValueError("Track file exceeds 64 KiB")
    try:
        data = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("Too many nested objects") from exc
    if (
        not isinstance(data, dict)
        or "pieces" not in data
        or data.keys() - {"pieces", "theme", "name", "width", "rotation", "medals", "difficulty"}
    ):
        raise ValueError("Invalid track fields")
    return make_track(**data)


def builtin_tracks() -> list[Track]:
    return [load_track(path) for path in sorted(_TRACKS.glob("*.json"))]
