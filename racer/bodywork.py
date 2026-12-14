"""Original, flat-shaded GT bodywork in metres (+Y nose, Z up).

The model is built in longitudinal sections with open wheel wells. Colours
include stylised sky and ground reflections. All fixed panels and decals go
into one vertex buffer so a livery does not require a draw call per panel.
"""

from __future__ import annotations

from math import cos, sin, tau

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    NodePath,
)

RADIUS = 0.365
AXLES = (-1.34, 1.34)
TIRE_X = 0.93
BLACK = "#0c111d"
CARBON = "#1c2536"
STEEL = "#475771"
WHITE = "#fff8e3"
GLASS = "#203451"

Color = tuple[float, float, float]
Point = tuple[float, float, float]


def rgb(color: str) -> Color:
    r, g, b = bytes.fromhex(color.removeprefix("#"))
    return r / 255, g / 255, b / 255


def tint(color: Color, light: float) -> Color:
    """Darken downward-facing panels or add a sky reflection."""
    if light <= 1:
        return tuple(c * light for c in color)
    return tuple(c + (1 - c) * (light - 1) for c in color)


class Mesh:
    """Batch small convex polygons, including mirrored pieces, into one geom."""

    def __init__(self) -> None:
        self.vertices = GeomVertexData("GT", GeomVertexFormat.getV3c4(), Geom.UHStatic)
        self.positions = GeomVertexWriter(self.vertices, "vertex")
        self.colors = GeomVertexWriter(self.vertices, "color")
        self.triangles = GeomTriangles(Geom.UHStatic)

    def face(self, color: str | Color, *points: Point) -> None:
        first = self.positions.getWriteRow()
        col = rgb(color) if isinstance(color, str) else color
        for p in points:
            self.positions.addData3f(*p)
            self.colors.addData4f(*col, 1)
        for i in range(2, len(points)):
            self.triangles.addVertices(first, first + i - 1, first + i)

    def box(self, color, center: Point, size: Point) -> None:
        col = rgb(color) if isinstance(color, str) else color
        x, y, z = center
        w, d, h = (v * 0.5 for v in size)
        bottom = [(x + a * w, y + b * d, z - h) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        top = [(px, py, z + h) for px, py, _ in bottom]
        self.face(tint(col, 0.52), *bottom)
        self.face(col, *top)
        for i, strength in enumerate((0.88, 0.78, 0.85, 0.98)):
            self.face(tint(col, strength), bottom[i - 1], bottom[i], top[i], top[i - 1])

    def node(self, parent: NodePath, name: str) -> NodePath:
        geom = Geom(self.vertices)
        geom.addPrimitive(self.triangles)
        node = GeomNode(name)
        node.addGeom(geom)
        model = parent.attachNewNode(node)
        model.setTwoSided(True)
        model.setLightOff()
        return model


def _decks(m: Mesh, paint: Color):
    # Section format: Y, half-width, sill height, shoulder height, hood height.
    sections = [(-2.17, 0.976, 0.24, 0.79, 0.885)]
    for axle in AXLES:
        for dy, z in [
            (-0.43, 0.17),
            (-0.43, 0.46),
            (-0.34, 0.635),
            (-0.19, 0.743),
            (0, 0.785),
            (0.19, 0.743),
            (0.34, 0.635),
            (0.43, 0.46),
            (0.43, 0.17),
        ]:
            shoulder = 0.872 if axle < 0 else 0.775 - 0.20 * dy
            sections.append(
                (
                    axle + dy,
                    1.08,
                    z,
                    max(z + 0.031, shoulder),
                    0.89 if axle < 0 else 0.76 - 0.18 * dy,
                )
            )
        if axle < 0:
            sections.extend([(-0.77, 1.006, 0.17, 0.735, 0.85), (0.77, 1.006, 0.17, 0.735, 0.838)])
    sections.append((2.14, 0.95, 0.205, 0.47, 0.535))
    # The inset centre stops at the wheel liners. Only the fenders extend out
    # over the tire, leaving the wheels visible up to the shoulder.
    m.box(BLACK, (0, 0, 0.361), (1.46, 4.23, 0.318))
    for sign in (-1, 1):
        previous = None
        for y, w, low, high, deck in sections:
            arch = any(abs(y - axle) <= 0.431 for axle in AXLES)
            outer = max(high + 0.055, deck - 0.025)
            edge = [
                (sign * 0.74, y, low),
                (sign * w, y, low),
                (sign * w, y, high),
                (sign * (w - 0.07), y, outer),
                (sign * 0.72, y, deck),
                (0, y, deck),
            ]
            if previous:
                for k, light in enumerate((0.45, 0.93, 1.19, 1.06, 1.0)):
                    m.face(tint(paint, light), previous[k], edge[k], edge[k + 1], previous[k + 1])
                # A dual-length stripe runs over hood and boot.
                for x1, x2, c in ((-0.285, -0.065, WHITE), (-0.033, 0.035, BLACK)):
                    if sign > 0:
                        _, y0, z0 = previous[-1]
                        m.face(
                            c,
                            (x1, y0, z0 + 0.003),
                            (x2, y0, z0 + 0.003),
                            (x2, y, deck + 0.003),
                            (x1, y, deck + 0.003),
                        )
                if arch and abs(previous[1][0]) > 1.07 and y != previous[1][1]:
                    # The dark return lip behind each arch.
                    x0, y0, z0 = previous[1]
                    m.face(
                        CARBON,
                        (x0, y0, z0),
                        (x0 * 0.8, y0, z0 - 0.025),
                        (sign * 0.86, y, low - 0.025),
                        edge[1],
                    )
            previous = edge
        m.box(CARBON, (sign * 0.925, 0.005, 0.148), (0.30, 1.84, 0.072))
        m.box(tint(paint, 1.12), (sign * 1.079, 0.025, 0.187), (0.013, 1.60, 0.023))
        # Three vent slits at the trailing edge of the rear fender.
        for dz in (0.41, 0.495, 0.58):
            m.face(
                CARBON,
                (sign * 1.060, -1.865, dz),
                (sign * 1.004, -2.075, dz - 0.04),
                (sign * 1.004, -2.075, dz + 0.014),
                (sign * 1.060, -1.865, dz + 0.042),
            )

        # Brake duct with a directional scoop.
        def panel(color, *points, depth=1.01):
            m.face(color, *((sign * depth, y, z) for y, z in points))

        panel(CARBON, (-0.765, 0.245), (-0.18, 0.252), (-0.485, 0.59), (-0.765, 0.715))
        panel(BLACK, (-0.753, 0.31), (-0.63, 0.30), (-0.58, 0.576), (-0.753, 0.655), depth=1.014)
        panel(
            tint(paint, 1.24),
            (-0.764, 0.235),
            (-0.175, 0.252),
            (-0.24, 0.29),
            (-0.764, 0.275),
            depth=1.014,
        )
        panel(WHITE, (-0.171, 0.23), (0.295, 0.23), (0.49, 0.735), (-0.17, 0.735), (-0.336, 0.45))
        panel(BLACK, (0.37, 0.23), (0.463, 0.23), (0.658, 0.737), (0.565, 0.737))
        panel(WHITE, (0.499, 0.23), (0.53, 0.23), (0.725, 0.737), (0.695, 0.737))

        # Mirrored faces, readable numbers on either side.
        def digit(x, z):
            return (sign * 1.017, 0.06 + x * sign + 0.23 * z, 0.335 + z)

        def stroke(*points):
            m.face(BLACK, *(digit(x, z) for x, z in points))

        for x in (-0.233, -0.115):
            stroke((x, 0), (x + 0.075, 0), (x + 0.075, 0.295), (x, 0.295))
        for z in (0, 0.228):
            stroke((-0.23, z), (-0.042, z), (-0.042, z + 0.067), (-0.23, z + 0.067))
        stroke((0, 0.228), (0.207, 0.228), (0.207, 0.295), (0, 0.295))
        stroke((0.002, 0), (0.092, 0), (0.207, 0.23), (0.118, 0.23))
        # Side mirror stem and housing.
        m.box(CARBON, (sign * 0.94, 0.673, 0.868), (0.258, 0.046, 0.043))
        m.box(tint(paint, 1.08), (sign * 1.076, 0.674, 0.925), (0.185, 0.133, 0.092))
        m.box(STEEL, (sign * 1.076, 0.605, 0.925), (0.143, 0.009, 0.064))


def _canopy(m: Mesh, paint: Color) -> None:
    # Lower glass rim and roof corners, ordered from the tail to the nose.
    roof = [
        (-0.784, 0.614, 1.194),
        (-0.59, 0.642, 1.236),
        (0.047, 0.632, 1.231),
        (0.175, 0.592, 1.194),
    ]
    for sign in (-1, 1):
        for (y0, w0, h0), (y1, w1, h1) in zip(roof, roof[1:]):
            m.face(
                tint(paint, 1.11),
                (0, y0, h0),
                (sign * w0, y0, h0),
                (sign * w1, y1, h1),
                (0, y1, h1),
            )
            for x1, x2, c in ((-0.285, -0.065, WHITE), (-0.033, 0.035, BLACK)):
                if sign > 0:
                    m.face(
                        c,
                        (x1, y0, h0 + 0.003),
                        (x2, y0, h0 + 0.003),
                        (x2, y1, h1 + 0.003),
                        (x1, y1, h1 + 0.003),
                    )
        tail = (sign * 0.842, -1.587, 0.876)
        rear = (sign * 0.858, -0.913, 0.837)
        base = (sign * 0.85, 1.086, 0.785)
        lower = (sign * 0.88, -0.035, 0.814)
        top = [(sign * w, y, h) for y, w, h in roof]
        m.face(tint(paint, 0.99), tail, top[0], rear)
        m.face(
            tint(paint, 1.16), tail, (sign * 0.94, -1.54, 0.87), (sign * 0.955, -0.913, 0.84), rear
        )
        m.face(GLASS, rear, top[0], top[1], top[2], top[3], base, lower)
        m.face(
            "#365978",
            top[0],
            top[1],
            top[2],
            top[3],
            (sign * 0.777, 0.521, 1.023),
            (sign * 0.79, -0.77, 0.968),
        )
        m.face(
            tint(paint, 0.81),
            rear,
            lower,
            base,
            (sign * 0.937, 0.776, 0.757),
            (sign * 0.923, -0.774, 0.771),
        )
        m.face(CARBON, top[0], (sign * 0.67, -0.681, 1.192), (sign * 0.892, -0.665, 0.862), rear)
        m.face(
            tint(paint, 1.16),
            top[3],
            base,
            (sign * 0.887, 0.939, 0.802),
            (sign * 0.677, 0.133, 1.19),
        )
        m.face(GLASS, top[2], top[3], (sign * 0.677, 0.133, 1.19))
        # Fine window trim.
        m.face(
            BLACK,
            (sign * 0.904, -0.88, 0.837),
            (sign * 0.903, 0.946, 0.8),
            (sign * 0.903, 0.939, 0.825),
            (sign * 0.904, -0.88, 0.864),
        )
    m.face(
        "#416986",
        (-0.592, 0.175, 1.194),
        (0.592, 0.175, 1.194),
        (0.85, 1.086, 0.785),
        (-0.85, 1.086, 0.785),
    )
    m.face(
        "#6c97ab",
        (-0.592, 0.178, 1.195),
        (0.592, 0.178, 1.195),
        (0.695, 0.53, 1.035),
        (-0.661, 0.392, 1.099),
    )
    m.face(
        GLASS,
        (-0.614, -0.784, 1.194),
        (0.614, -0.784, 1.194),
        (0.842, -1.587, 0.876),
        (-0.842, -1.587, 0.876),
    )
    # Rear window louvres.
    for i in range(5):
        m.box(CARBON, (0, -0.922 - i * 0.139, 1.154 - i * 0.055), (1.29 + i * 0.077, 0.076, 0.025))


def _tail(m: Mesh, paint: Color) -> None:
    # Rear bumper, valance, diffuser and twin tailpipes.
    m.box(tint(paint, 0.83), (0, -2.10, 0.555), (1.944, 0.18, 0.615))
    m.box(CARBON, (0, -2.127, 0.245), (1.92, 0.225, 0.225))
    m.box(BLACK, (0, -2.252, 0.267), (1.48, 0.065, 0.15))
    for dx in (-0.91, -0.52, -0.28, 0, 0.28, 0.52, 0.91):
        m.box(CARBON, (dx, -2.104, 0.175), (0.032, 0.48, 0.175))
    m.box(BLACK, (0, -2.201, 0.66), (1.90, 0.037, 0.278))
    m.box("#a01629", (0, -2.229, 0.71), (1.836, 0.028, 0.029))
    # Three slashes on the centre garnish.
    for dx in (-0.089, -0.022, 0.045):
        m.face(
            WHITE,
            (dx - 0.023, -2.224, 0.546),
            (dx + 0.018, -2.224, 0.546),
            (dx + 0.064, -2.224, 0.66),
            (dx + 0.023, -2.224, 0.66),
        )
    for sign in (-1, 1):
        m.box(STEEL, (sign * 0.73, -2.267, 0.269), (0.276, 0.1, 0.128))
        m.box(BLACK, (sign * 0.73, -2.322, 0.269), (0.237, 0.012, 0.093))
        m.box(tint(paint, 1.33), (sign * 0.74, -2.202, 0.434), (0.428, 0.028, 0.024))
        m.box("#fc3542", (sign * 0.572, -2.235, 0.709), (0.733, 0.038, 0.063))
        for x in (0.59, 0.708, 0.826):
            m.face(
                "#ff4258",
                (sign * x, -2.23, 0.563),
                (sign * (x + 0.07), -2.23, 0.563),
                (sign * (x + 0.124), -2.23, 0.674),
                (sign * (x + 0.054), -2.23, 0.674),
            )
        # Wing uprights and sculpted end plates.
        for x in (0.605, 0.653):
            m.face(
                CARBON,
                (sign * x, -2.019, 0.88),
                (sign * x, -1.806, 0.88),
                (sign * x, -1.894, 1.192),
                (sign * x, -2.115, 1.192),
            )
        m.box(BLACK, (sign * 0.629, -2.014, 1.016), (0.048, 0.036, 0.307))
        m.face(
            tint(paint, 1.04),
            (sign * 1.07, -2.266, 1.11),
            (sign * 1.07, -1.83, 1.11),
            (sign * 1.07, -1.83, 1.21),
            (sign * 1.07, -2.207, 1.32),
            (sign * 1.07, -2.266, 1.32),
        )
        for y in (-2.211, -2.148, -2.085):
            m.face(
                WHITE,
                (sign * 1.074, y, 1.151),
                (sign * 1.074, y + 0.036, 1.151),
                (sign * 1.074, y + 0.087, 1.259),
                (sign * 1.074, y + 0.051, 1.259),
            )
    m.box(CARBON, (0, -2.02, 1.2), (2.138, 0.341, 0.074))
    m.box(STEEL, (0, -2.2, 1.238), (2.13, 0.026, 0.025))
    for sign in (-1, 1):
        m.box(paint, (sign * 0.962, -2.02, 1.24), (0.086, 0.34, 0.008))
    m.box("#e22e3c", (0, -2.214, 0.28), (0.16, 0.163, 0.058))
    for x in (-0.138, -0.047, 0.044):
        m.face(
            WHITE,
            (x, -2.136, 1.241),
            (x + 0.052, -2.136, 1.241),
            (x + 0.137, -1.922, 1.241),
            (x + 0.085, -1.922, 1.241),
        )


def _nose(m: Mesh, paint: Color) -> None:
    m.box(tint(paint, 0.82), (0, 2.069, 0.335), (1.89, 0.157, 0.34))
    m.box(CARBON, (0, 2.09, 0.144), (1.99, 0.298, 0.064))
    m.box(BLACK, (0, 2.15, 0.288), (1.732, 0.018, 0.18))
    for sign in (-1, 1):
        m.face(
            paint,
            (sign * 0.395, 2.166, 0.176),
            (sign * 0.481, 2.166, 0.176),
            (sign * 0.567, 2.166, 0.39),
            (sign * 0.442, 2.166, 0.39),
        )
        m.box(WHITE, (sign * 0.696, 2.155, 0.451), (0.445, 0.019, 0.038))
        m.face(
            CARBON,
            (sign * 0.48, 2.146, 0.533),
            (sign * 0.911, 2.146, 0.53),
            (sign * 0.986, 1.798, 0.722),
            (sign * 0.846, 1.798, 0.719),
        )
        m.face(
            WHITE,
            (sign * 0.492, 2.149, 0.544),
            (sign * 0.861, 2.149, 0.544),
            (sign * 0.923, 1.854, 0.705),
            (sign * 0.867, 1.854, 0.705),
        )
        m.face(
            CARBON,
            (sign * 0.315, 1.102, 0.813),
            (sign * 0.617, 1.102, 0.813),
            (sign * 0.56, 1.603, 0.726),
            (sign * 0.412, 1.603, 0.726),
        )


def chassis(parent: NodePath, color: str) -> NodePath:
    paint = rgb(color)
    body = Mesh()
    _decks(body, paint)
    _canopy(body, paint)
    _tail(body, paint)
    _nose(body, paint)
    return body.node(parent, "GT 07")


def wheel(parent: NodePath) -> NodePath:
    """Wheel around local X. The outboard face is on the +X side."""
    m = Mesh()

    def ring(x, radius, angle):
        return x, radius * cos(angle), radius * sin(angle)

    profile = [
        (-0.16, 0.318),
        (-0.131, RADIUS),
        (0.131, RADIUS),
        (0.16, 0.326),
        (0.16, 0.271),
        (0.164, 0.267),
        (0.164, 0.246),
        (0.101, 0.242),
    ]
    for i in range(20):
        a, b = i * tau / 20, (i + 1) * tau / 20
        for ((x, r), (x2, r2)), color in zip(
            zip(profile, profile[1:]),
            [CARBON, BLACK, "#1b202c", "#141923", BLACK, "#93a5b6", STEEL],
        ):
            m.face(color, ring(x, r, a), ring(x2, r2, a), ring(x2, r2, b), ring(x, r, b))
        for x, r, c in (
            (-0.16, 0.318, BLACK),
            (0.101, 0.242, BLACK),
            (0.114, 0.19, STEEL),
            (0.172, 0.075, CARBON),
            (0.179, 0.034, WHITE),
        ):
            m.face(c, (x, 0, 0), ring(x, r, a), ring(x, r, b))
    m.box("#ff4829", (0.127, -0.152, 0), (0.037, 0.062, 0.195))
    for i in range(5):
        a = i * tau / 5
        for offset, c in ((0, "#bec8d1"), (0.18, "#7791a7")):
            m.face(
                c,
                ring(0.166, 0.058, a - 0.33),
                ring(0.163, 0.26, a + 0.07 + offset),
                ring(0.163, 0.26, a + 0.22 + offset),
                ring(0.166, 0.058, a + 0.43),
            )
    return m.node(parent, "alloy")
