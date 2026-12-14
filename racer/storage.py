"""Local-only user data. The installation and its bundled tracks stay read-only."""

import json
import logging
import math
import os
import tempfile
from pathlib import Path

COLORS = (
    "#ff4625",
    "#ffd138",
    "#1ac297",
    "#32bfff",
    "#265dff",
    "#ae6cff",
    "#ff609b",
    "#f2f3e9",
    "#303541",
)
RESOLUTIONS = ((960, 540), (1280, 720), (1600, 900), (1920, 1080), (2560, 1440))
DEFAULTS = {
    "paint": 0,
    "camera": 0,
    "fov": 82,
    "shake": True,
    "quality": True,
    "fullscreen": False,
    "resolution": 1,
    "scale": 100,
    "metrics": False,
    "ghost": True,
    "sensors": False,
    "engine": 45,
    "tires": 55,
    "impacts": 65,
    "race": 70,
    "interface": 45,
}


def data_root() -> Path:
    explicit = os.getenv("POLYRACER_HOME")
    path = Path(explicit).expanduser().resolve() if explicit else Path.home() / ".polyracer"
    try:
        path.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError:
        if explicit:
            raise
        path = Path.cwd() / ".polyracer"
        logging.warning("Home is read-only, using %s", path)
        path.mkdir(parents=True, exist_ok=True)
    for folder in ("models", "records", "tracks", "exchange"):
        (path / folder).mkdir(exist_ok=True)
    return path


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf8") as stream:
        tmp = Path(stream.name)
        try:
            json.dump(value, stream, allow_nan=False, separators=(",", ":"))
            stream.close()
            tmp.replace(path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


def read_settings(root: Path) -> dict:
    out = DEFAULTS.copy()
    try:
        raw = json.loads((root / "settings.json").read_text(encoding="utf8"))
        limits = {
            "paint": (0, len(COLORS) - 1),
            "camera": (0, 3),
            "fov": (55, 110),
            "resolution": (0, len(RESOLUTIONS) - 1),
            "scale": (80, 100),
        }
        if isinstance(raw, dict):
            for key, value in out.items():
                n = raw.get(key)
                low, high = limits.get(key, (0, 100))
                if type(n) is type(value) and low <= n <= high:
                    out[key] = n
    except (OSError, ValueError, RecursionError):
        pass
    return out


def clock(seconds: float | None) -> str:
    if seconds is None or not math.isfinite(seconds):
        return "--:--.---"
    minutes, rem = divmod(round(seconds * 1000), 60000)
    return f"{minutes:02}:{rem // 1000:02}.{rem % 1000:03}"
