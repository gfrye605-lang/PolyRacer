"""Low-poly batch builder. Positions are metres, colours are 24-bit sRGB integers."""

from __future__ import annotations

from math import cos, sin, tau
from struct import Struct

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexData,
    GeomVertexFormat,
    NodePath,
    Vec3,
)

X, Y, Z = Vec3.unit_x(), Vec3.unit_y(), Vec3.unit_z()
_vertex = Struct("=fffBBBB")


def mix(a: int, b: int, blend: float) -> int:
    """Mix display colours (including the authored shadow tint)."""
    return sum(
        round(((a >> n) & 255) * (1 - blend) + ((b >> n) & 255) * blend) << n for n in (0, 8, 16)
    )


def rgb(c: int) -> tuple[float, float, float]:
    return (c >> 16) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255


class Batch:
    """Pack unlit triangles once on course load, with baked shading and no per-face nodes."""

    def __init__(self) -> None:
        self.data = bytearray()

    def vertex(self, p: Vec3, c: int) -> None:
        self.data += _vertex.pack(p.x, p.y, p.z, c >> 16, c >> 8 & 255, c & 255, 255)

    def tri(self, a: Vec3, b: Vec3, c: Vec3, color: int) -> None:
        self.vertex(a, color)
        self.vertex(b, color)
        self.vertex(c, color)

    def quad(self, a: Vec3, b: Vec3, c: Vec3, d: Vec3, color: int, end: int | None = None) -> None:
        # Optional interpolation between parallel edges AB and CD.
        far = color if end is None else end
        self.vertex(a, color)
        self.vertex(b, color)
        self.vertex(c, far)
        self.vertex(a, color)
        self.vertex(c, far)
        self.vertex(d, far)

    def box(self, p: Vec3, x: Vec3, y: Vec3, z: Vec3, color: int) -> None:
        """An oriented box centred on p with half-axes x, y, z."""
        a, b, c, d = p - x - y, p + x - y, p + x + y, p - x + y
        shade = mix(color, 0x14243E, 0.27)
        self.quad(a + z, b + z, c + z, d + z, mix(color, 0xFFF7DE, 0.17))
        self.quad(a - z, b - z, c - z, d - z, shade)
        self.quad(a - z, b - z, b + z, a + z, color)
        self.quad(c - z, d - z, d + z, c + z, color)
        self.quad(b - z, c - z, c + z, b + z, shade)
        self.quad(d - z, a - z, a + z, d + z, mix(color, 0xE9F9FF, 0.12))

    def spire(self, p: Vec3, r: float, height: float, color: int, sides: int = 6) -> None:
        """Vertical cone with directional facet shading; p is the base centre."""
        tip = p + Z * height
        a = p + X * r
        for i in range(1, sides + 1):
            t = tau * i / sides
            b = p + Vec3(cos(t) * r, sin(t) * r, 0)
            self.tri(a, b, tip, mix(color, 0x102449, 0.2 + 0.2 * cos(t - 0.18)))
            a = b

    def attach(self, parent: NodePath, name: str) -> NodePath:
        vdata = GeomVertexData(name, GeomVertexFormat.get_v3c4(), Geom.UH_static)
        vdata.modify_array(0).modify_handle().set_data(bytes(self.data))
        primitive = GeomTriangles(Geom.UH_static)
        primitive.set_nonindexed_vertices(0, len(self.data) // _vertex.size)
        mesh = Geom(vdata)
        mesh.add_primitive(primitive)
        node = GeomNode(name)
        node.add_geom(mesh)
        group = parent.attach_new_node(node)
        group.set_two_sided(True)
        group.set_light_off()
        return group
