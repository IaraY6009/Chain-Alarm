import gc
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

from chainalarm import soundlib
from chainalarm.gui.sound_screen import SoundScreen
from chainalarm.model import Anchor, Template
from chainalarm.store import Store


class FakePreview:
    def __init__(self):
        self.playing = None
        self.stops = 0

    def play(self, path):
        self.playing = Path(path).name

    def is_playing(self):
        return self.playing is not None

    def stop(self):
        self.stops += 1
        self.playing = None


class SoundScreenTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        for n in ("a.wav", "c.wav"):
            (self.store.sounds_dir / n).write_bytes(b"x")
        soundlib.move(self.store, "c.wav", -1)
        self.store.add(Template("t", "t", "static", True, 300, Anchor([], 7, 0, True, "", "a.wav")))
        self.root = tk.Tk()
        self.root.withdraw()
        self.preview = FakePreview()
        self.picked = []
        self.changed = 0

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()
        self._tmp.cleanup()

    def open(self, mode="manage", confirm=lambda *a: True, ask_name=lambda *a: None, on_renamed=None):
        def changed():
            self.changed += 1
        scr = SoundScreen(self.root, self.store, self.preview, mode=mode, selected="a.wav",
                          on_pick=self.picked.append, on_change=changed, confirm=confirm, ask_name=ask_name,
                          on_renamed=on_renamed)
        self.root.update_idletasks()
        return scr

    def test_lists_default_first_then_order(self):
        self.assertEqual(self.open().names(), [None, "c.wav", "a.wav"])

    def test_pick_mode_calls_back(self):
        scr = self.open("pick")
        scr.choose("c.wav")
        self.assertEqual(self.picked, ["c.wav"])
        self.assertFalse(scr.winfo_exists())

    def test_pick_mode_default_sound(self):
        scr = self.open("pick")
        scr.choose(None)
        self.assertEqual(self.picked, [None])

    def test_rename_and_delete_report_on_renamed(self):
        seen = []
        scr = self.open("pick", on_renamed=lambda old, new: seen.append((old, new)))
        scr.do_rename("a.wav", "x")
        scr.do_delete("x.wav")
        self.assertEqual(seen, [("a.wav", "x.wav"), ("x.wav", None)])

    def test_cancel_stops_preview(self):
        scr = self.open("pick")
        scr.toggle_preview("a.wav")
        self.assertTrue(self.preview.is_playing())
        scr.destroy()  # 고르기 모드의 [취소] 단추가 부르는 것
        self.assertFalse(self.preview.is_playing())
        self.assertIsNone(scr._poll)

    def test_rename_and_delete_via_screen(self):
        scr = self.open()
        scr.do_rename("a.wav", "x")
        self.assertEqual(scr.names(), [None, "c.wav", "x.wav"])
        self.assertEqual(self.store.templates[0].anchor.sound, "x.wav")
        scr.do_delete("x.wav")
        self.assertEqual(scr.names(), [None, "c.wav"])
        self.assertIsNone(self.store.templates[0].anchor.sound)
        self.assertGreaterEqual(self.changed, 2)

    def test_rename_via_ask_name(self):
        scr = self.open(ask_name=lambda *a: "새이름")
        scr.rename("c.wav")
        self.assertIn("새이름.wav", scr.names())

    def test_rename_error_shown(self):
        scr = self.open()
        scr.do_rename("a.wav", "c")
        self.assertIn("이미 있는", scr.error_text())
        self.assertIn("a.wav", scr.names())

    def test_delete_cancel_keeps(self):
        scr = self.open(confirm=lambda *a: False)
        scr.do_delete("a.wav")
        self.assertIn("a.wav", scr.names())

    def test_delete_confirm_mentions_uses(self):
        texts = []
        scr = self.open(confirm=lambda title, text: texts.append(text) or False)
        scr.do_delete("a.wav")
        self.assertIn("1개", texts[0])

    def test_busy_retry_after_stopping_preview(self):
        scr = self.open()
        real = soundlib.rename
        calls = []

        def flaky(*a):
            calls.append(1)
            if len(calls) == 1:
                raise soundlib.SoundBusyError()
            return real(*a)
        with mock.patch.object(soundlib, "rename", side_effect=flaky):
            scr.do_rename("a.wav", "y")
        self.assertEqual(len(calls), 2)
        self.assertGreaterEqual(self.preview.stops, 1)
        self.assertIn("y.wav", scr.names())

    def test_busy_twice_shows_error(self):
        scr = self.open()
        with mock.patch.object(soundlib, "delete", side_effect=soundlib.SoundBusyError()):
            scr.do_delete("a.wav")
        self.assertIn("재생 중", scr.error_text())

    def test_move(self):
        scr = self.open()
        scr.move("a.wav", -1)
        self.assertEqual(scr.names(), [None, "a.wav", "c.wav"])

    def test_preview_toggle(self):
        scr = self.open()
        scr.toggle_preview("a.wav")
        self.assertEqual(self.preview.playing, "a.wav")
        scr.toggle_preview("a.wav")
        self.assertIsNone(self.preview.playing)
        scr.toggle_preview(None)  # 기본 알람음도 미리 듣기
        self.assertEqual(self.preview.playing, "default.wav")
        scr.close()
        self.assertIsNone(self.preview.playing)

    def test_add_files(self):
        src = Path(self._tmp.name) / "new.mp3"
        src.write_bytes(b"x")
        scr = self.open()
        scr.add_files([str(src)])
        self.assertEqual(scr.names()[-1], "new.mp3")

    def test_edit_mode_toggle(self):
        scr = self.open()
        self.assertFalse(scr.edit_mode)
        scr.toggle_edit()
        self.assertTrue(scr.edit_mode)


if __name__ == "__main__":
    unittest.main()
