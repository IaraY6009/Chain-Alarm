import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chainalarm import soundlib
from chainalarm.model import Anchor, Step, Template
from chainalarm.store import Store


class SoundLibTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.store = Store(self.dir)
        self.store.load()
        self.sounds = self.store.sounds_dir
        for n in ("a.wav", "b.mp3", "c.wav"):
            (self.sounds / n).write_bytes(b"x")
        self.store.add(Template("t1", "t", "static_chain", True, 300, Anchor([], 7, 0, True, "", "a.wav"),
                                [Step("s", 60, "a.wav"), Step("u", 60, "b.mp3")]))
        self.store.save()

    def tearDown(self):
        self._tmp.cleanup()

    def test_ordered_uses_order_file_then_name(self):
        (self.dir / "sound_order.json").write_text('["c.wav", "gone.wav"]', encoding="utf-8")
        self.assertEqual(soundlib.ordered(self.store), ["c.wav", "a.wav", "b.mp3"])

    def test_ordered_hides_default(self):
        (self.sounds / "default.wav").write_bytes(b"x")
        self.assertNotIn("default.wav", soundlib.ordered(self.store))

    def test_corrupt_order_file_falls_back_to_names(self):
        (self.dir / "sound_order.json").write_text("{bad", encoding="utf-8")
        self.assertEqual(soundlib.ordered(self.store), ["a.wav", "b.mp3", "c.wav"])

    def test_move_persists(self):
        soundlib.move(self.store, "c.wav", -1)
        self.assertEqual(soundlib.ordered(self.store), ["a.wav", "c.wav", "b.mp3"])
        soundlib.move(self.store, "a.wav", -1)
        self.assertEqual(soundlib.ordered(self.store), ["a.wav", "c.wav", "b.mp3"])
        soundlib.move(self.store, "b.mp3", 1)
        self.assertEqual(soundlib.ordered(self.store), ["a.wav", "c.wav", "b.mp3"])

    def test_rename_updates_templates_and_order(self):
        soundlib.move(self.store, "c.wav", -2)
        self.assertEqual(soundlib.rename(self.store, "a.wav", "새소리"), "새소리.wav")
        t = Store(self.dir)
        t.load()
        tpl = t.templates[0]
        self.assertEqual((tpl.anchor.sound, tpl.steps[0].sound, tpl.steps[1].sound), ("새소리.wav", "새소리.wav", "b.mp3"))
        self.assertEqual(soundlib.ordered(t), ["c.wav", "새소리.wav", "b.mp3"])
        self.assertFalse((self.sounds / "a.wav").exists())

    def test_rename_rejects(self):
        for stem, msg in (("", "이름을 입력"), ("  ", "이름을 입력"), ("a/b", "쓸 수 없는"), ("x?", "쓸 수 없는"),
                          ("c", "이미 있는"), ("default", "쓸 수 없는")):
            with self.subTest(stem=stem), self.assertRaisesRegex(ValueError, msg):
                soundlib.rename(self.store, "a.wav", stem)
        self.assertTrue((self.sounds / "a.wav").exists())

    def test_rename_case_only(self):
        self.assertEqual(soundlib.rename(self.store, "a.wav", "A"), "A.wav")
        self.assertIn("A.wav", soundlib.ordered(self.store))
        self.assertNotIn("a.wav", [p.name for p in self.sounds.iterdir()])
        self.assertEqual(self.store.templates[0].anchor.sound, "A.wav")

    def test_rename_save_failure_rolls_back(self):
        with mock.patch.object(self.store, "save", side_effect=OSError("locked")):
            with self.assertRaises(ValueError) as cm:
                soundlib.rename(self.store, "a.wav", "x")
        self.assertIn("저장하지 못했습니다", str(cm.exception))
        self.assertTrue((self.sounds / "a.wav").exists())
        self.assertFalse((self.sounds / "x.wav").exists())
        self.assertEqual(self.store.templates[0].anchor.sound, "a.wav")
        self.assertEqual(self.store.templates[0].steps[0].sound, "a.wav")

    def test_rename_order_write_failure_still_renames(self):
        with mock.patch.object(soundlib, "_write_order", side_effect=OSError("locked")):
            self.assertEqual(soundlib.rename(self.store, "a.wav", "x"), "x.wav")
        self.assertIn("x.wav", soundlib.ordered(self.store))

    def test_delete_save_failure_keeps_file_and_refs(self):
        with mock.patch.object(self.store, "save", side_effect=OSError("locked")):
            with self.assertRaises(ValueError):
                soundlib.delete(self.store, "a.wav")
        self.assertTrue((self.sounds / "a.wav").exists())
        self.assertEqual(self.store.templates[0].anchor.sound, "a.wav")
        self.assertEqual(soundlib.ordered(self.store), ["a.wav", "b.mp3", "c.wav"])

    def test_rename_same_name_is_noop(self):
        self.assertEqual(soundlib.rename(self.store, "a.wav", "a"), "a.wav")

    def test_delete_resets_refs_and_counts(self):
        self.assertEqual(soundlib.uses(self.store, "a.wav"), 2)
        self.assertEqual(soundlib.delete(self.store, "a.wav"), 2)
        t = Store(self.dir)
        t.load()
        self.assertIsNone(t.templates[0].anchor.sound)
        self.assertIsNone(t.templates[0].steps[0].sound)
        self.assertNotIn("a.wav", soundlib.ordered(t))
        self.assertFalse((self.sounds / "a.wav").exists())

    def test_busy_file_changes_nothing(self):
        with mock.patch.object(Path, "replace", side_effect=PermissionError("busy")), \
                self.assertRaises(soundlib.SoundBusyError):
            soundlib.rename(self.store, "a.wav", "x")
        with mock.patch.object(Path, "replace", side_effect=PermissionError("busy")), \
                self.assertRaises(soundlib.SoundBusyError):
            soundlib.delete(self.store, "a.wav")  # 열려 있는(재생 중) 파일은 옮길 수도 없다
        self.assertEqual(self.store.templates[0].anchor.sound, "a.wav")
        self.assertTrue((self.sounds / "a.wav").exists())

    def test_delete_leftover_is_hidden(self):
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("busy")):
            soundlib.delete(self.store, "a.wav")
        self.assertNotIn("a.wav.deleting", soundlib.ordered(self.store))
        self.assertIsNone(self.store.templates[0].anchor.sound)

    def test_purge_trash_removes_leftovers(self):
        (self.sounds / "old.wav.deleting").write_bytes(b"x")
        soundlib.purge_trash(self.store)
        self.assertFalse((self.sounds / "old.wav.deleting").exists())
        self.assertTrue((self.sounds / "a.wav").exists())

    def test_default_protected(self):
        (self.sounds / "default.wav").write_bytes(b"x")
        for f in (lambda: soundlib.rename(self.store, "default.wav", "x"),
                  lambda: soundlib.delete(self.store, "default.wav"),
                  lambda: soundlib.move(self.store, "default.wav", 1)):
            with self.assertRaises(ValueError):
                f()

    def test_missing_sound_is_value_error(self):
        with self.assertRaisesRegex(ValueError, "찾을 수 없"):
            soundlib.rename(self.store, "zzz.wav", "x")

    def test_add_goes_last(self):
        soundlib.move(self.store, "c.wav", -2)
        src = self.dir / "0new.wav"
        src.write_bytes(b"y")
        name = soundlib.add(self.store, src)
        self.assertEqual(soundlib.ordered(self.store)[-1], name)
        self.assertEqual(soundlib.ordered(self.store)[0], "c.wav")


if __name__ == "__main__":
    unittest.main()
