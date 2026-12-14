"""Construct the Panda3D scene graph without opening a graphics device."""

from types import SimpleNamespace
from unittest import TestCase

from panda3d.core import FontPool, NodePath

from racer.scenery import Scenery, gate_positions
from racer.tracks import builtin_tracks, make_track


class SceneryTests(TestCase):
    def test_static_batches_leave_simulation_geometry_untouched(self):
        world = NodePath("world")
        base = SimpleNamespace(
            render=world, camera=world.attach_new_node("camera"), loader=FontPool
        )
        for track in builtin_tracks():
            with self.subTest(course=track.name):
                points = [tuple(track.frame(s).pos) for s in range(int(track.length))]
                scene = Scenery(base, track, quality=bool(track.theme % 2))
                self.assertEqual(
                    points, [tuple(track.frame(s).pos) for s in range(int(track.length))]
                )
                self.assertFalse(scene.root.find("**/horizon").is_empty())
                roads = scene.root.find_all_matches("**/road")
                self.assertGreater(len(roads), 0)
                self.assertLess(len(roads), track.length / 30)
                for distance, (name, _) in gate_positions(track).items():
                    frame = track.frame(distance)
                    sign = scene.root.find("**/" + name)
                    delta = sign.get_pos() - frame.pos
                    self.assertGreater(delta.dot(frame.up), 5)
                    self.assertLess(abs(delta.dot(frame.forward)), 1)
                scene.destroy()
                self.assertEqual(world.get_num_children(), 1)

    def test_short_custom_start_has_no_extra_arch(self):
        track = make_track(
            [
                {"type": "straight", "length": 20, "checkpoint": True},
                {"type": "straight", "length": 40},
            ]
        )
        self.assertEqual(tuple(gate_positions(track)), (20, 60))
