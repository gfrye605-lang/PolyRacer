"""Build a portable application folder on the target OS with PyInstaller."""

import os
import shutil
import sys
import sysconfig
from importlib.metadata import distribution
from pathlib import Path

import panda3d
from PyInstaller.__main__ import run


def build() -> None:
    os.chdir(Path(__file__).resolve().parents[1])
    panda = Path(panda3d.__file__).parent
    windows = sys.platform == "win32"
    args = [
        "--name=PolyRacer",
        "--onedir",
        "--noupx",
        "--additional-hooks-dir=tools/hooks",
        "--add-data=assets:assets",
        "--add-data=data/tracks:data/tracks",
        f"--add-data={panda / 'etc'}:panda3d/etc",
    ]

    # Graphics pipes are discovered by name at runtime, outside the import graph.
    # Do not redistribute unused optional modules such as FMOD or FFmpeg.
    plugins = ["pandagl", "p3tinydisplay", "p3windisplay" if windows else "p3headlessgl"]
    for plugin in plugins:
        library = panda / f"lib{plugin}.{'dll' if windows else 'so'}"
        args.append(f"--add-binary={library}:panda3d")
    run([*args, "main.py"])

    output = Path("dist/PolyRacer")
    shutil.copytree("docs", output / "docs", dirs_exist_ok=True)
    for document in (
        "README.md",
        "THIRD_PARTY_NOTICES.md",
        "AGENTS.md",
        "CHANGELOG.md",
        "DEVELOPMENT.md",
        "TESTING_PLAN.md",
    ):
        shutil.copy2(document, output)
    licenses = output / "LICENSES"
    shutil.copytree("LICENSES", licenses, dirs_exist_ok=True)
    for package in ("panda3d", "psutil", "pyinstaller"):
        info = distribution(package)
        source = next(f for f in info.files if f.name in {"LICENSE", "LICENSE.txt", "COPYING.txt"})
        shutil.copy2(info.locate_file(source), licenses / f"{package}.txt")
    python = Path(sys.base_prefix if windows else sysconfig.get_path("stdlib"))
    shutil.copy2(python / "LICENSE.txt", licenses / "Python.txt")


if __name__ == "__main__":
    build()
