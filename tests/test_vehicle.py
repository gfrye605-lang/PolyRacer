"""Exercise the actual Panda scene graph without opening a graphics pipe."""

from dataclasses import replace
from types import SimpleNamespace
from unittest import TestCase

from panda3d.core import NodePath, PerspectiveLens, Point2, Vec3

from racer.physics import Car, Controls
from racer.tracks import make_track
from racer.vehicle import Fleet


class VehicleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = make_track(
            [
                {"type": "straight", "length": 200, "checkpoint": True},
                {"type": "loop"},
                {"type": "straight"},
            ]
        )

    def setUp(self):
        root = NodePath("render")
        self.base = SimpleNamespace(
            render=root, camera=root.attachNewNode("cam"), camLens=PerspectiveLens()
        )
        self.base.camLens.setAspectRatio(16 / 9)
        self.base.camLens.setNear(0.05)
        self.fleet = Fleet(self.base, self.track)
        self.addCleanup(self.fleet.destroy)

    def test_menu_offset_and_color_do_not_leak_into_race(self):
        fleet = self.fleet
        car = Car()
        fleet.update(car, None, 1 / 60, 4, 82, False, None)
        self.assertLess(self.base.camLens.getFilmOffset().x, 0)
        fleet.paint("#118bdd")
        self.assertEqual(fleet.driver.color, "#118bdd")
        fleet.update(car, None, 1 / 60, 0, 82, False, None)
        self.assertEqual(self.base.camLens.getFilmOffset().x, 0)
        self.assertAlmostEqual(self.base.camLens.getHfov(), 82, places=4)

    def test_loop_has_stable_local_up_and_visible_car(self):
        cam = self.base.camera
        for mode in range(4):
            for s in range(200, 401):
                car = Car(s=s, speed=58.0)
                frame = self.track.frame(s)
                self.fleet.update(car, None, 1 / 58, mode, 82, False, None)
                local_up = cam.getQuat().getUp()
                self.assertGreater(local_up.dot(frame.up), 0.50)
                if s == 300:
                    self.assertLess(local_up.z, -0.50)
                if mode != 2:
                    point = cam.getRelativePoint(self.base.render, frame.pos - frame.forward * 2.3)
                    self.assertTrue(self.base.camLens.project(point, Point2()))

    def test_clearance_and_ghost_during_drift(self):
        # Drive the raised camera through the first checkpoint beside the rail.
        for s in range(185, 225):
            car = Car(s=s, offset=8.0, speed=35.0, heading=-0.28, steer=-0.7)
            before = replace(car)
            ghost = Car(s=s + 12, speed=36.0)
            self.fleet.update(
                car, ghost, 1 / 35, 3, 82, False, (12, 22, 55, 25, 7), Controls(drift=True)
            )
            self.assertEqual(car, before)
            eye = self.base.camera.getPos()
            self.assertLess(abs(eye.x), self.track.width / 2)
            if abs(eye.y - 200) < 1:
                self.assertLess(eye.z, 5.5)
        self.assertFalse(self.fleet.rival.mount.isHidden())
        self.assertFalse(self.fleet.rays.node.isHidden())
        self.assertTrue(self.fleet.fx.live)
        self.assertGreater(self.fleet.rays.lines.getVertex(1).y, 200)
        self.fleet.update(Car(), None, 1, 0, 82, False, None)
        self.assertTrue(self.fleet.rival.mount.isHidden())
        self.assertTrue(self.fleet.rays.node.isHidden())
        self.assertFalse(self.fleet.fx.live)
        self.assertLess(self.base.camera.getPos().dot(Vec3(0, 1, 0)), 0)
