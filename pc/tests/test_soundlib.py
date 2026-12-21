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
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("busy")), \
                self.assertRaises(soundlib.SoundBusyError):
            soundlib.delete(self.store, "a.wav")
        self.assertEqual(self.store.templates[0].anchor.sound, "a.wav")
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
