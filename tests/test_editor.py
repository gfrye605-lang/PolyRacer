"""Exercise the workshop's command dispatch and real pygame hit regions offscreen."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from racer.canvas import Canvas
from racer.editor import Editor
from racer.session import Session
from racer.tracks import KINDS, load_track


class EditorTests(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in ("tracks", "exchange"):
            (self.root / name).mkdir()
        self.editor = Editor(self.root)
        self.app = Mock(c=Canvas(), testing=False)

    def dispatch(self, *keys):
        for key in keys:
            self.editor.action(key.removeprefix("-"), self.app, -1 if key.startswith("-") else 1)

    def draw(self, files=False):
        c = self.app.c
        c.begin()
        (self.editor.draw_files if files else self.editor.draw)(c)
        return {action: box for box, action in c.buttons}

    def test_insert_every_kind_remove_and_undo(self):
        initial = self.editor.track
        for kind in KINDS:
            with self.subTest(kind=kind):
                box = self.draw()["ed:" + kind]
                self.app.c.pointer(box.center)
                self.assertEqual(self.app.c.hover, "ed:" + kind)
                self.dispatch(kind)
                inserted = self.editor.track
                self.assertEqual(inserted.pieces[self.editor.index]["type"], kind)
                self.assertGreater(inserted.length, initial.length)
                controls = self.draw()
                self.assertEqual("ed:angle" in controls, kind.endswith(("left", "right")))
                self.assertEqual("ed:length" in controls, kind not in ("jump", "loop"))
                self.dispatch("remove")
                self.assertEqual(self.editor.track, initial)
                self.dispatch("undo")
                self.assertEqual(self.editor.track, inserted)
                self.dispatch("undo")
                self.assertEqual(self.editor.track, initial)

    def test_adjust_reorder_and_pick_from_both_map_views(self):
        self.dispatch("angle", "-length", "-turn", "width", "-theme", "cp")
        t = self.editor.validate()
        self.assertEqual((t.width, t.rotation, t.theme), (19, 345, 7))
        self.assertEqual((t.pieces[1]["angle"], t.pieces[1]["length"]), (105, 130))
        self.assertEqual(t.checkpoints, t.ends[:2])
        self.dispatch("down")
        self.assertEqual(self.editor.track.pieces[2], t.pieces[1])
        self.dispatch("up")
        self.assertEqual(self.editor.track, t)
        for s, index in [(80, 0), (400, 2)]:
            self.draw()
            self.app.c.pointer(self.editor.at(s))
            self.assertEqual(self.app.c.hover, "ed:map")
            self.dispatch("map")
            self.assertEqual(self.editor.index, index)
            self.dispatch("view")

    def test_set_start_finish_and_recover_invalid_draft(self):
        self.dispatch("straight", "cp", "start")
        self.assertEqual(len(self.editor.validate().pieces), 2)
        self.dispatch("next", "left", "prev", "finish")
        self.assertEqual(len(self.editor.validate().pieces), 2)
        self.dispatch("prev", "cp")
        for key in ("save", "export", "test", "train"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.dispatch(key)
        self.app.start.assert_not_called()
        self.assertFalse(self.app.testing)
        self.assertFalse(list(self.root.rglob("*.json")))
        self.dispatch("undo")
        self.assertEqual(len(self.editor.validate().checkpoints), 1)

    def test_save_export_load_and_import(self):
        self.dispatch("name")
        self.assertTrue(self.editor.naming)
        self.editor.draft = "  Spiral Hill  "
        self.dispatch("rename", "loop", "save", "export")
        course = self.editor.validate()
        self.assertEqual(course.name, "Spiral Hill")
        for folder, command in [("tracks", "load"), ("exchange", "import")]:
            with self.subTest(command=command):
                (path,) = (self.root / folder).glob("*.json")
                self.assertEqual(load_track(path), course)
                self.dispatch("remove", command)
                self.app.show.assert_called_with("files")
                self.assertEqual(self.editor.files, [path])
                self.assertIn("ed:file0", self.draw(files=True))
                self.dispatch("file0")
                self.app.show.assert_called_with("editor")
                self.assertEqual(self.editor.track, course)
                self.assertFalse(self.editor.history)

    def test_import_and_reexport_preserves_medals(self):
        authored = self.editor.track
        authored.medals = [10.5, 12.5, 14.25]
        authored.difficulty = "Hard"
        authored.save(self.root / "exchange" / "course.json")
        self.dispatch("import", "file0", "save")
        (path,) = (self.root / "tracks").glob("*.json")
        self.assertEqual(load_track(path), authored)

    def test_browse_pages_and_bad_import_preserves_design(self):
        old = self.editor.track
        for i in range(9):
            (self.root / "exchange" / f"{i}.json").write_text("{}", encoding="utf-8")
        self.dispatch("import", "browse")
        buttons = self.draw(files=True)
        self.assertIn("ed:file8", buttons)
        self.assertNotIn("ed:file0", buttons)
        with self.assertRaises(ValueError):
            self.dispatch("file8")
        self.assertEqual(self.editor.track, old)
        self.dispatch("browse")
        self.assertEqual(self.editor.page, 0)

    def test_play_and_train_receive_edited_course(self):
        self.dispatch("rise", "jump")
        for action, mode in [("test", "Manual"), ("train", "Learning")]:
            self.app.testing = False
            self.dispatch(action)
            self.app.choose.assert_called_with(self.editor.validate())
            self.app.start.assert_called_with(mode)
            self.assertTrue(self.app.testing)

    def test_ai_finishes_a_saved_custom_jump(self):
        self.dispatch("rise", "jump", "save", "load", "file0", "train")
        session = Session(self.app.choose.call_args.args[0], self.root)
        session.restart(self.app.start.call_args.args[0])
        for _ in range(12000):
            session.step()
            if session.over:
                break
        self.assertTrue(session.race.finished)
        self.assertGreaterEqual(session.race.landings, 1)
        reopened = Session(self.editor.track, self.root)
        self.assertEqual(reopened.ai.stats.completed, 1)
        self.assertEqual(reopened.ai.stats.best, session.race.time)
        self.assertEqual(reopened.rival.time, session.race.time)

    def test_new_design_requires_confirmation(self):
        initial = self.editor.track
        self.dispatch("bank_left")
        self.app.confirm.return_value = False
        self.dispatch("new")
        self.assertNotEqual(self.editor.track, initial)
        self.app.confirm.return_value = True
        self.dispatch("new")
        self.assertEqual(self.editor.track, initial)
