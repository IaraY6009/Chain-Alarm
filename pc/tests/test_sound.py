import tempfile
import unittest
import wave
from pathlib import Path

from chainalarm.sound import Preview, add_sound, ensure_default, resolve


class SoundTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "sounds"
        self.dir.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_default_generated_valid_wav(self):
        p = ensure_default(self.dir)
        with wave.open(str(p)) as w:
            self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (1, 2, 22050))
            self.assertEqual(w.getnframes(), 22050)

    def test_add_sound_dedup(self):
        src = Path(self._tmp.name) / "bell.mp3"
        src.write_bytes(b"x")
        self.assertEqual(add_sound(self.dir, src), "bell.mp3")
        self.assertEqual(add_sound(self.dir, src), "bell(2).mp3")
        self.assertTrue((self.dir / "bell(2).mp3").exists())

    def test_resolve_fallback(self):
        default = ensure_default(self.dir)
        self.assertEqual(resolve(self.dir, None), default)
        self.assertEqual(resolve(self.dir, "missing.wav"), default)
        (self.dir / "a.wav").write_bytes(b"x")
        self.assertEqual(resolve(self.dir, "a.wav"), self.dir / "a.wav")

    def test_resolve_rejects_path_escape(self):
        default = ensure_default(self.dir)
        self.assertEqual(resolve(self.dir, "../secret.wav"), default)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def mci(cmd):
            self.calls.append(cmd)
            return "playing" if cmd.startswith("status") else 0

        self.p = Preview(mci=mci)

    def test_play_uses_own_alias_and_stop_closes(self):
        self.p.play(Path("C:/x/a b.wav"))
        self.assertEqual(self.p.playing, "a b.wav")
        self.assertTrue(any("alias chainalarm_preview" in c and '"C:' in c for c in self.calls))
        self.assertIn("play chainalarm_preview", self.calls)
        self.p.stop()
        self.assertIsNone(self.p.playing)
        self.assertEqual(self.calls[-1], "close chainalarm_preview")

    def test_play_again_closes_previous(self):
        self.p.play(Path("a.wav"))
        self.p.play(Path("b.wav"))
        self.assertEqual(self.calls.count("close chainalarm_preview"), 1)
        self.assertEqual(self.p.playing, "b.wav")

    def test_is_playing_queries_status(self):
        self.assertFalse(self.p.is_playing())
        self.p.play(Path("a.wav"))
        self.assertTrue(self.p.is_playing())


if __name__ == "__main__":
    unittest.main()
