"""Visuals are driven by snapshots. Nothing here writes to the simulation."""

from __future__ import annotations

from math import cos, degrees, radians, sin, tau
from random import Random
from typing import TYPE_CHECKING

from panda3d.core import (
    CardMaker,
    DepthTestAttrib,
    PNMImage,
    Texture,
    OmniBoundingVolume,
    ColorWriteAttrib,
    LineSegs,
    NodePath,
    TransparencyAttrib,
    Vec3,
)

from . import bodywork
from .camera import Camera
from .learning import RAY_ANGLES

if TYPE_CHECKING:
    from .physics import Car, Controls
    from .tracks import Frame, Track


def _shadow(parent: NodePath) -> NodePath:
    """Soft contact patch fading out in three steps beyond the bumpers."""
    blob = parent.attachNewNode("shadow")
    shape = [(0.91, 2.12), (1.08, 1.76), (1.08, -1.85), (0.94, -2.245)]
    for scale, opacity in ((1, 0.44), (1.06, 0.19), (1.13, 0.12)):
        mesh = bodywork.Mesh()
        mesh.face(
            "#101932", *((x, y, 0) for x, y in shape), *((-x, y, 0) for x, y in reversed(shape))
        )
        layer = mesh.node(blob, "falloff")
        layer.setTransparency(TransparencyAttrib.MAlpha)
        layer.setDepthWrite(False)
        layer.setScale(scale, scale, 1)
        layer.setAlphaScale(opacity)
    return blob


class _Model:
    def __init__(self, parent: NodePath, color: str, ghost: bool = False):
        self.mount = parent.attachNewNode("GT")
        self.shell = self.mount.attachNewNode("alignment")
        self.body = self.shell.attachNewNode("suspension")
        self.paint(color)
        self.wheels = []
        self.last_s = 0.0
        self.revolution = 0.0
        prototype = bodywork.wheel(self.shell)
        for axle in bodywork.AXLES:
            for side in (-1, 1):
                wheel = prototype.copyTo(self.shell)
                wheel.setPos(side * bodywork.TIRE_X, axle, bodywork.RADIUS)
                self.wheels.append((wheel, side, axle))
        prototype.removeNode()
        lamps = bodywork.Mesh()
        for x in (-0.571, 0.571):
            lamps.box("#fff3c6", (x, -2.258, 0.71), (0.705, 0.006, 0.047))
        self.brakes = lamps.node(self.body, "stop lamps")
        self.brakes.hide()
        if ghost:
            # A depth-only instance after opaque geometry prevents viewing
            # every inner panel and the opposite side through the lit shell.
            depth = self.mount.attachNewNode("depth")
            depth.setAttrib(ColorWriteAttrib.make(ColorWriteAttrib.COff))
            depth.setBin("fixed", 10)
            depth.setDepthWrite(True)
            surface = self.mount.attachNewNode("hologram")
            self.shell.reparentTo(surface)
            self.shell.instanceTo(depth)
            surface.setBin("fixed", 11)
            surface.setTransparency(TransparencyAttrib.MAlpha)
            surface.setDepthWrite(False)
            surface.setAttrib(DepthTestAttrib.make(DepthTestAttrib.MLessEqual))
            self.hologram = surface

    def paint(self, color: str) -> None:
        if getattr(self, "color", None) == color:
            return
        if hasattr(self, "panels"):
            self.panels.removeNode()
        self.panels = bodywork.chassis(self.body, color)
        self.color = color

    def pose(self, frame: Frame, car: Car, braking: bool) -> None:
        ground = frame.pos + frame.right * car.offset
        origin = ground + frame.up * car.height
        forward = frame.forward * cos(car.heading) + frame.right * sin(car.heading)
        self.mount.setPos(origin)
        self.mount.lookAt(origin + forward, frame.up)
        self.shell.setP(degrees(car.pitch) if not car.grounded else 0)
        # The sprung mass moves relative to grounded wheels.
        self.body.setP(degrees(car.pitch) * 0.68 if car.grounded else 0)
        self.body.setR(degrees(car.roll) * 0.68)
        ds = car.s - self.last_s
        if abs(ds) < 20:
            self.revolution = (self.revolution - ds / bodywork.RADIUS) % tau
        self.last_s = car.s
        for wheel, side, axle in self.wheels:
            h = (180 if side < 0 else 0) - (18 * car.steer if axle > 0 else 0)
            wheel.setHpr(h, side * degrees(self.revolution), 0)
        if braking:
            self.brakes.show()
        else:
            self.brakes.hide()


class _Particles:
    """Pool drifting tire dust and brief spark bursts on a rail impact."""

    def __init__(self, parent: NodePath):
        # One reusable alpha mask for soft dust and compact hot sparks.
        # A fan of opaque triangles leaves a row of diamonds in the chase view.
        mask = PNMImage(32, 32, 4)
        mask.fill(1, 1, 1)
        for x in range(32):
            for y in range(32):
                distance2 = ((x - 15.5) ** 2 + (y - 15.5) ** 2) / (15.5**2)
                mask.setAlpha(x, y, max(0, 1 - distance2) ** 1.65)
        texture = Texture("falloff")
        texture.load(mask)
        quad = CardMaker("particle")
        quad.setFrame(-1, 1, -1, 1)
        prototype = parent.attachNewNode(quad.generate())
        prototype.setTexture(texture)
        prototype.setLightOff()
        prototype.setBillboardPointEye()
        prototype.setTransparency(TransparencyAttrib.MAlpha)
        prototype.setDepthWrite(False)
        prototype.hide()
        self.pool = [prototype.copyTo(parent) for _ in range(42)]
        self.live = {}
        self.rng = Random(7)
        self.timer = 0.0
        prototype.removeNode()

    def _emit(self, p: Vec3, v: Vec3, spark: bool):
        if self.pool:
            node = self.pool.pop()
            node.show()
            node.setPos(p)
            self.live[node] = (v, 1.0, spark)

    def update(self, dt: float, model: _Model, frame: Frame, car: Car, impact: bool, slide: bool):
        rand = self.rng.uniform
        center = model.mount.getPos()
        if impact:
            side = 1 if car.offset > 0 else -1
            for _ in range(14):
                self._emit(
                    center + frame.up * 0.52 + frame.right * side,
                    frame.up * rand(-0.8, 4)
                    - frame.right * side * rand(1, 4)
                    - frame.forward * rand(1, 9),
                    True,
                )
        self.timer -= dt
        if slide and self.timer <= 0 and car.grounded and abs(car.speed) > 5:
            self.timer = 0.023
            for offset in (-0.9, 0.9):
                pos = model.mount.getQuat().xform(Vec3(offset, -1.42, 0.31))
                self._emit(
                    center + pos, frame.up * rand(2.4, 3.2) + frame.right * rand(-1.8, 1.8), False
                )
        for node, (velocity, remaining, spark) in tuple(self.live.items()):
            remaining -= dt * (3.2 if spark else 2.5)
            if remaining <= 0:
                node.hide()
                self.pool.append(node)
                del self.live[node]
                continue
            node.setPos(node.getPos() + velocity * dt)
            if spark:
                node.setScale(0.066, 1, 0.106)
                node.setColor(1, 0.58 + remaining * 0.32, 0.25, remaining)
            else:
                node.setScale(0.34 + 1.18 * (1 - remaining))
                node.setColor(0.89, 0.93, 1, 0.58 * remaining)
            self.live[node] = (velocity, remaining, spark)


class _Rays:
    """Re-fold the planar boundary observations over the road elevation."""

    STEPS = 14

    def __init__(self, parent: NodePath, track: Track):
        self.track = track
        self.lines = LineSegs("edge probes")
        self.lines.setThickness(2.4)
        self.lines.setColor(0.27, 1, 0.95, 1)
        for _ in RAY_ANGLES:
            self.lines.moveTo(0, 0, 0)
            for _ in range(self.STEPS):
                self.lines.drawTo(0, 0, 0)
        self.node = parent.attachNewNode(self.lines.create(True))
        self.node.setLightOff()
        self.node.node().setBounds(OmniBoundingVolume())
        self.node.node().setFinal(True)
        self.node.hide()

    def update(self, car: Car, distances: tuple[float, ...] | None):
        if not distances:
            self.node.hide()
            return
        self.node.show()
        for i, (angle, distance) in enumerate(zip(RAY_ANGLES, distances)):
            stride = distance / self.STEPS
            s, offset, direction = car.s, car.offset, car.heading + radians(angle)
            for j in range(self.STEPS + 1):
                frame = self.track.frame(s)
                pos = (
                    frame.pos
                    + frame.right * offset
                    + frame.up * (0.32 + max(0, car.height) * (1 - j / self.STEPS))
                )
                if s > self.track.length:
                    pos += frame.forward * (s - self.track.length)
                self.lines.setVertex(i * (self.STEPS + 1) + j, pos)
                ds = stride * cos(direction) / max(0.35, 1 - frame.curve * offset)
                rotation = frame.curve * ds
                offset += stride * sin(direction - rotation * 0.5)
                s += ds
                direction -= rotation


class Fleet:
    def __init__(self, base, track: Track, color: str = "#ff4625"):
        self.track = track
        self.root = base.render.attachNewNode("paddock")
        self.driver = _Model(self.root, color)
        self.rival = _Model(self.root, "#39f1ff", True)
        self.rival.mount.hide()
        self.shadow = _shadow(self.root)
        self.fx = _Particles(self.root)
        self.rays = _Rays(self.root, track)
        self.camera = Camera(base, track)
        self.crashes = 0
        self.vertical = 0.0

    def paint(self, color: str) -> None:
        self.driver.paint(color)

    def update(
        self,
        car: Car,
        ghost: Car | None,
        dt: float,
        camera: int,
        fov: int,
        shake: bool,
        sensors: tuple[float, ...] | None,
        controls: Controls | None = None,
        crashes: int = 0,
    ) -> None:
        frame = self.track.frame(car.s)
        braking = bool(controls and (controls.brake > 0 or controls.drift))
        self.driver.pose(frame, car, braking)
        # Fade a passing ghost out of the boom before it can mask the road.
        alpha = 0.0
        if ghost is not None and camera != 4:
            lead = ghost.s - car.s
            separation = max(abs(lead) / 4.6, abs(ghost.offset - car.offset) / 2.0)
            alpha = min(1.0, separation, (lead + 4.0) / 4.0)
        if alpha <= 0.08:
            self.rival.mount.hide()
        else:
            self.rival.mount.show()
            self.rival.hologram.setColorScale(0.5, 1, 1, 0.51 * alpha)
            self.rival.pose(self.track.frame(ghost.s), ghost, False)

        if frame.gap or car.height > 12:
            self.shadow.hide()
        else:
            self.shadow.show()
            depth = 0.035 + abs(frame.vertical_curve) * 2.9
            self.shadow.setPos(
                frame.pos
                + frame.right * (car.offset + 0.097)
                + frame.up * depth
                - frame.forward * 0.104
            )
            self.shadow.setQuat(self.driver.mount.getQuat())
            self.shadow.setColorScale(1, 1, 1, max(0.08, 1 - car.height * 0.092))
        slide = abs(car.slip) > 3.4 or bool(controls and controls.drift)
        impact = crashes > self.crashes
        landing = self.vertical < -5 and car.grounded
        self.crashes = crashes
        self.vertical = car.vertical
        self.rays.update(car, sensors)
        self.fx.update(dt, self.driver, frame, car, impact, slide)
        self.camera.update(car, frame, dt, camera, fov, shake, impact or landing)

    def destroy(self) -> None:
        self.root.removeNode()
