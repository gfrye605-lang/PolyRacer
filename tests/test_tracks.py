import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from panda3d.core import Vec3

from racer.tracks import builtin_tracks, load_track, make_track

START = {"type": "straight", "length": 260, "checkpoint": True}
END = {"type": "straight"}


class TrackGeometry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tracks = builtin_tracks()

    def test_distinct_courses_and_ordered_gates(self):
        self.assertGreaterEqual(len(self.tracks), 8)
        self.assertEqual({t.theme for t in self.tracks}, set(range(8)))
        for attr in ("key", "name"):
            self.assertEqual(len({getattr(t, attr) for t in self.tracks}), len(self.tracks))
        for track in self.tracks:
            with self.subTest(track.name):
                self.assertGreaterEqual(len(track.checkpoints), 2)
                gates = [0, *track.checkpoints, track.length]
                self.assertEqual(gates, sorted(set(gates)))
                for s in gates:
                    f = track.frame(s)
                    self.assertFalse(f.gap)
                    self.assertAlmostEqual(f.up.z, 1)
                self.assertEqual(track.medals, sorted(set(track.medals)))
                self.assertEqual(track.length, sum(piece["length"] for piece in track.pieces))
                self.assertEqual(track.point(-1), track.point(0))
                self.assertEqual(track.point(track.length + 1), track.point(track.length))

    def test_continuous_arc_length_and_orthonormal_basis(self):
        for track in self.tracks:
            with self.subTest(track.name):
                for i in range(track.length):
                    start, end = track.frame(i), track.frame(i + 1)
                    self.assertAlmostEqual((end.pos - start.pos).length(), 1, delta=0.001)
                    self.assertGreater(start.forward.dot(end.forward), 0.98)
                    f = track.frame(i + 0.5)
                    self.assertAlmostEqual(f.forward.dot(f.right), 0, places=5)
                    for axis in (f.forward, f.right, f.up):
                        self.assertAlmostEqual(axis.length(), 1, places=5)
                    self.assertLess((f.right.cross(f.forward) - f.up).length(), 1e-5)

    def test_loop_inverts_and_separates_entry_and_exit(self):
        track = make_track([START, {"type": "loop"}, END])
        entry, exit = track.ends[:2]
        top = track.frame((entry + exit) / 2)
        self.assertLess(top.up.z, -0.99)
        self.assertGreater(top.pos.z, 50)
        self.assertGreater(track.point(exit).x - track.point(entry).x, track.width)
        self.assertAlmostEqual(track.frame(exit).forward.y, 1)

    def test_jump_lip_and_bank(self):
        track = make_track([START, {"type": "jump"}, {"type": "bank_left"}, END])
        lip = track.ends[0] + 60
        self.assertGreater(track.frame(lip - 0.1).pitch, 0.16)
        self.assertTrue(track.frame(lip).gap)
        self.assertTrue(track.frame(lip + 23.99).gap)
        self.assertFalse(track.frame(lip + 24).gap)
        bank = track.frame((track.ends[1] + track.ends[2]) / 2)
        self.assertLess(bank.curve, 0)
        self.assertLess(bank.bank, 0)
        self.assertGreater(bank.right.z, 0)
        self.assertAlmostEqual(track.frame(track.length).forward.x, -1)


class TrackEditor(unittest.TestCase):
    def test_save_load_and_content_id(self):
        layout = [START, {"type": "right", "angle": 45}, END]
        track = make_track(layout, "Workshop 1", rotation=90)
        self.assertAlmostEqual((track.point(40, 3, 1) - Vec3(40, -3, 1)).length(), 0, places=5)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "track.json"
            track.save(path)
            self.assertEqual(load_track(path), track)
        renamed = make_track(track.pieces, "Workshop 2", rotation=90, theme=2)
        self.assertEqual(track.key, renamed.key)
        self.assertNotEqual(track.key, make_track(layout, rotation=90, width=20).key)

    def test_preview_can_be_incomplete(self):
        draft = [{"type": "left"}]
        self.assertGreater(make_track(draft, preview=True).length, 0)
        with self.assertRaises(ValueError):
            make_track(draft)

    def test_reject_overlaps_and_missing_gates(self):
        crossing = [START, *([{"type": "right"}] * 4), END]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            make_track(crossing)
        for invalid in ([END, END], [START, START], [START, {"type": "loop"}], []):
            with self.subTest(invalid), self.assertRaises(ValueError):
                make_track(invalid)

    def test_reject_invalid_or_oversized_imports(self):
        spec = {"pieces": [START, END]}
        invalid = [
            {"pieces": [START] * 65},
            {"pieces": [START] * 31 + [END]},
            {"pieces": [START, {"type": "jump", "length": 10}, END]},
            {"pieces": [START, {"type": "straight", "length": 20.5}, END]},
            {"pieces": [START, {"type": "left", "angle": True}, END]},
            {"pieces": [START, {"type": "straight", "x": 3}, END]},
            {"pieces": [START, {"type": "teleport"}, END]},
            {**spec, "preview": True},
            {**spec, "name": "../bad"},
            {**spec, "theme": -1},
            {**spec, "width": float("nan")},
            {**spec, "medals": [12, 12, 20]},
            {**spec, "name": "a" * 65536},
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            for i, data in enumerate(invalid):
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.subTest(i), self.assertRaises(ValueError):
                    load_track(path)
