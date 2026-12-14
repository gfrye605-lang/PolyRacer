"""Track-relative chase rig. No global 'up' assumption, even in a loop."""

from __future__ import annotations

from math import atan, cos, exp, sin, tan, radians
from typing import TYPE_CHECKING

from panda3d.core import Vec3

from .scenery import gate_positions

if TYPE_CHECKING:
    from .physics import Car
    from .tracks import Frame, Track


def _unit_blend(start: Vec3, end: Vec3, weight: float) -> Vec3:
    if start.dot(end) <= 0.2:
        return end
    return (start * (1 - weight) + end * weight).normalized()


class Camera:
    """Damp attitude, rather than world translation which lags at high speeds."""

    def __init__(self, base, track: Track):
        self.base = base
        self.track = track
        self.gates = tuple(gate_positions(track))
        self.mode = -1
        self.progress = 0
        self.offset = 0
        self.heading = 0
        self.speed = 0
        self.time = 0
        self.impact = 0
        self.forward = Vec3(0, 1, 0)
        self.up = Vec3(0, 0, 1)

    def _clearance(self, car, anchor: Vec3, pos: Vec3) -> Vec3:
        """Limit the boom to the open corridor inside the rails and arches.

        Project onto successive tangent planes to account for tight turns and
        loop curvature. The near plane fits inside the reserved clearance.
        """
        s = car.s
        f = self.track.frame(s)
        for t in (0.25, 0.5, 0.75, 1.0):
            sample = anchor + (pos - anchor) * t
            s = min(self.track.length, max(0.0, s + (sample - f.pos).dot(f.forward)))
            f = self.track.frame(s)
            delta = sample - f.pos
            if not f.gap:
                h = delta.dot(f.up)
                if h < 0.52:
                    pos += f.up * ((0.52 - h) / t)
                # Reserve headroom under gantries even in the overhead view.
                elif h > 5.08 and any(abs(g - s) < 1.65 for g in self.gates):
                    pos -= f.up * ((h - 5.08) / t)
            side = delta.dot(f.right)
            safe = self.track.width * 0.5 - 0.66
            if abs(side) > safe:
                pos -= f.right * ((side - max(-safe, min(side, safe))) / t)
        return pos

    def update(
        self, car: Car, frame: Frame, dt: float, mode: int, fov: int, shake: bool, impact: bool
    ) -> None:
        lens = self.base.camLens
        camera = self.base.camera
        reset = (
            mode != self.mode
            or abs(car.s - self.progress) > 14
            or abs(car.offset - self.offset) > 5
        )
        self.mode = mode
        self.progress = car.s
        self.offset = car.offset
        origin = frame.pos + frame.right * car.offset + frame.up * car.height
        if mode == 4:
            # Asymmetric frustum leaves the left column for the menu.
            lens.setFov(60)
            width, height = lens.getFilmSize()
            lens.setFilmOffset(-0.14 * width, 0.045 * height)
            camera.setPos(origin - frame.right * 5.55 - frame.forward * 6.1 + frame.up * 1.60)
            camera.lookAt(origin + frame.up * 0.67, frame.up)
            return
        lens.setFilmOffset(0, 0)
        self.time += dt
        self.impact = 0.12 if impact else self.impact * exp(-dt * 12)
        self.speed += (abs(car.speed) - self.speed) * (1 if reset else 1 - exp(-dt * 4))
        effective = fov + min(8, self.speed * 0.12)
        lens.setFov(effective)

        # Interpolate orthogonal axes instead of Euler angles. Fast-forward
        # steps must not leave the camera on the wrong side of the road.
        lag = 1 if reset else 1 - exp(-dt * (28 if mode == 2 else 16))
        self.up = _unit_blend(self.up, frame.up, lag)
        self.forward = _unit_blend(self.forward, frame.forward, lag)
        right = self.forward.cross(self.up).normalized()
        self.forward = self.up.cross(right).normalized()
        self.heading += (car.heading - self.heading) * lag
        yaw = self.heading * (0.94 if mode == 2 else 0.45)
        ahead = self.forward * cos(yaw) + right * sin(yaw)
        up = self.up
        if shake:
            vibration = self.impact + min(0.02, 0.000004 * self.speed**2)
            if mode == 2:
                vibration *= 0.35
            origin += (up * sin(47 * self.time) + right * sin(71 * self.time)) * vibration

        # The hood camera stays near the driver's eye with no rear boom.
        if mode == 2:
            eye = origin + ahead * 0.338 + up * (1.27 + max(0, car.pitch * 0.2))
            camera.setPos(eye)
            camera.lookAt(eye + ahead * 10 + up * (-0.76 + car.pitch * 3), up)
            return

        if mode == 1:
            back, lift = 6.65, 2.43
        elif mode == 3:
            # Anticipate gantries, lowering the boom over several car
            # lengths so the clearance constraint does not cause a sudden cut.
            distance = min(abs(s - car.s) for s in self.gates)
            blend = min(1.0, max(0.0, (distance - 11.0) / 30.0))
            lift = 4.68 + 4.32 * blend * blend * (3 - 2 * blend)
            back = 7.65
        else:
            back, lift = 8.45, 3.55

        back += min(1.0, self.speed * 0.011)
        anchor = origin + up * 0.61
        pos = self._clearance(car, anchor, origin - ahead * back + up * lift)
        # Frame the car below centre as FOV, speed or boom length changes.
        toward = anchor - pos
        horiz = toward - up * toward.dot(up)
        slope = atan(-toward.dot(up) / max(0.1, horiz.length()))
        half_height = tan(radians(effective) * 0.5) / lens.getAspectRatio()
        frame_offset = (0.291, 0.204, 0, 0.26)[mode] - 1.45 * max(0, 0.45 - half_height)
        pitch = slope - atan(min(0.24, half_height * frame_offset))
        camera.setPos(pos)
        camera.lookAt(pos + horiz.normalized() * cos(pitch) - up * sin(pitch), up)
