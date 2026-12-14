"""Leave pygame-ce replaceable and avoid packing unused fallback art and fonts."""

import sys

from PyInstaller.utils.hooks import collect_dynamic_libs

module_collection_mode = "py"
if sys.platform == "win32":
    binaries = collect_dynamic_libs("pygame", destdir=".")
