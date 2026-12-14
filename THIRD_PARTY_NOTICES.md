# Third-party notices

PolyRacer uses original track data and procedural vehicle models, scenery and
sound effects. The following third-party components remain under their own terms.

## Fonts

[Barlow and Barlow Condensed](https://github.com/jpt/barlow) are copyright
2017 The Barlow Project Authors. The included Barlow Bold, Barlow SemiBold,
Barlow Condensed Bold and Barlow Condensed ExtraBold Italic files are distributed
under the [SIL Open Font License 1.1](assets/fonts/OFL.txt). In a portable
build the font files and license are in `_internal/assets/fonts/`.

## Runtime

| Component | Use | Terms |
| --- | --- | --- |
| [CPython](https://www.python.org/) | Python interpreter and standard library | [Python Software Foundation and included license terms](https://docs.python.org/3/license.html) |
| [Panda3D 1.10.16](https://pypi.org/project/Panda3D/1.10.16/) | Scene graph, graphics, windowing, math and input | BSD 3-Clause, copyright 2008 Carnegie Mellon University |
| [pygame-ce 2.5.6](https://pypi.org/project/pygame-ce/2.5.6/) | Interface surfaces, fonts and audio | [GNU LGPL 2.1](LICENSES/pygame-ce-LGPL-2.1.txt), pygame and pygame-ce contributors |
| [psutil 7.1.3](https://pypi.org/project/psutil/7.1.3/) | Process performance counters | BSD 3-Clause, copyright 2009 Jay Loden, Dave Daeschler and Giampaolo Rodola |

The portable distribution includes license texts in `LICENSES/`. It uses
unmodified pygame-ce as a separate library. Python modules and native extensions
are in `_internal/pygame/`, with supporting dynamic libraries under `_internal/`.
You may replace these with compatible builds. See the
[corresponding pygame-ce source and build instructions](https://github.com/pygame-community/pygame-ce/tree/2.5.6)
and [source archive](https://pypi.org/project/pygame-ce/2.5.6/#files).
The LGPL permits modification and reverse engineering for debugging modifications
to the library.

The exact native dependencies vary by platform. They include [SDL 2 and its
image, mixer and font extensions](https://libsdl.org/license.php) (zlib),
[FreeType](https://freetype.org/license.html), and image and audio codecs
supplied with the pygame-ce wheels. Panda3D uses the NVIDIA Cg runtime
(copyright NVIDIA Corporation) under [NVIDIA's proprietary
terms](https://developer.download.nvidia.com/cg/Cg_2.2/license.pdf).
Keep its binaries and copyright notices intact. See [Panda3D's third-party library
information](https://docs.panda3d.org/1.10/python/distribution/thirdparty-licenses).
Verify the licenses of the libraries present in each target build before
redistribution.

## Development and distribution

- [Ruff 0.14.10](https://github.com/astral-sh/ruff/tree/0.14.10) is used for
  formatting and linting under the MIT license.
- [PyInstaller 6.18.0](https://pyinstaller.org/) packages the portable build.
  Its [GPL v2 or later terms](https://pyinstaller.org/en/stable/license.html)
  include the bootloader exception. Its runtime hooks use Apache 2.0. The
  build copies PyInstaller's licensing terms to `LICENSES/pyinstaller.txt`.

## Optional developer telemetry

The optional [nvidia-ml-py 13.580.82](https://pypi.org/project/nvidia-ml-py/13.580.82/)
bindings query NVIDIA's driver for GPU utilization. They are not required for
graphics or training and are not installed by the standard build workflow.
