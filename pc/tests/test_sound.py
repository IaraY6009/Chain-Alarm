import tempfile
import unittest
import wave
from pathlib import Path

from chainalarm.sound import add_sound, ensure_default, resolve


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


if __name__ == "__main__":
    unittest.main()
