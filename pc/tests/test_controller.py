import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from chainalarm import updater
from chainalarm.controller import AlarmController
from chainalarm.model import Anchor, Template
from chainalarm.schedule import Ring
from chainalarm.store import Store


class FakePlayer:
    def __init__(self):
        self.calls = []
        self.paths = []

    def play_loop(self, path):
        self.calls.append("play")
        self.paths.append(Path(path).name)

    def stop(self):
        self.calls.append("stop")


class ControllerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        self.store.add(Template(id="t", name="약", type="static", enabled=True, snooze_sec=420,
                                anchor=Anchor([], 8, 0, True, "아침")))
        self.store.save()
        self.notified = 0
        self.player = FakePlayer()
        self.c = AlarmController(self.store, self._notify, player=self.player)

    def _notify(self):
        self.notified += 1

    def tearDown(self):
        self.c.stop()
        self._tmp.cleanup()

    def test_ring_calls_notify_and_plays(self):
        r = Ring(datetime(2026, 12, 21, 8), "t", 0)
        self.c.on_ring(r)
        self.assertEqual(self.c.current(), r)
        self.assertGreaterEqual(self.notified, 1)
        self.assertEqual(self.player.calls, ["play"])
        self.assertEqual(self.c.label(r), ("약", "아침", None, 420))

    def test_snoozed_ring_plays_renamed_then_default_sound(self):
        from chainalarm import soundlib
        (self.store.sounds_dir / "bell.wav").write_bytes(b"x")
        self.store.templates[0].anchor.sound = "bell.wav"
        self.store.save()
        r = Ring(datetime(2026, 12, 21, 8), "t", 0)
        self.c.on_ring(r)
        self.c.snooze(r, 90)  # 미루기 대기 중에 이름을 바꾸고, 다시 울릴 때 새 이름으로
        soundlib.rename(self.store, "bell.wav", "종")
        self.c.on_ring(Ring(datetime(2026, 12, 21, 8, 1, 30), "t", 0))
        self.assertEqual(self.player.paths[-1], "종.wav")
        self.c.snooze(self.c.current(), 90)
        soundlib.delete(self.store, "종.wav")
        self.c.on_ring(Ring(datetime(2026, 12, 21, 8, 3), "t", 0))
        self.assertEqual(self.player.paths[-1], "default.wav")

    def test_start_purges_deleted_sound_leftovers(self):
        (self.store.sounds_dir / "x.wav.deleting").write_bytes(b"x")
        self.c.start()
        self.assertFalse((self.store.sounds_dir / "x.wav.deleting").exists())

    def test_second_ring_queued_and_sound_stops_after_last(self):
        r1 = Ring(datetime(2026, 12, 21, 8), "t", 0)
        r2 = Ring(datetime(2026, 12, 21, 8, 1), "t", 0)
        self.c.on_ring(r1)
        self.c.on_ring(r2)
        self.assertEqual(self.c.pending_count(), 2)
        with mock.patch.object(self.c.engine, "complete"), mock.patch.object(self.c.engine, "snooze"):
            self.c.complete(r1)
            self.assertEqual(self.c.current(), r2)
            self.assertNotIn("stop", self.player.calls)
            self.c.snooze(r2, 300)
        self.assertIsNone(self.c.current())
        self.assertEqual(self.player.calls[-1], "stop")

    def test_silence_after_timeout_keeps_alarm(self):
        self.c.SILENCE_AFTER = 0.05
        r = Ring(datetime(2026, 12, 21, 8), "t", 0)
        self.c.on_ring(r)
        time.sleep(0.3)
        self.assertEqual(self.player.calls[-1], "stop")
        self.assertEqual(self.c.current(), r)

    def test_start_rerings_unanswered_before_engine_thread(self):
        when = (datetime.now() - timedelta(seconds=60)).timestamp()
        self.store.state["pending"] = [{"template_id": "t", "index": 0, "when": when}]
        self.store.state["last_seen"] = datetime.now().timestamp()
        self.store.save()
        self.c.start()
        self.assertEqual(self.c.pending_count(), 1)
        time.sleep(0.3)
        self.assertEqual(self.c.pending_count(), 1)

    def test_missed_collected_and_taken(self):
        r = Ring(datetime(2026, 12, 21, 8), "t", 0)
        self.c.on_missed([r])
        self.assertGreaterEqual(self.notified, 1)
        self.assertEqual(self.c.take_missed(), [r])
        self.assertEqual(self.c.take_missed(), [])

    def test_update_runs_engine_during_download(self):
        self.c.start()
        seen = {}

        def fake_apply(rel, exe, before_swap=None):
            seen["running_during_download"] = self.c.engine_running()
            before_swap()
            seen["running_after_swap"] = self.c.engine_running()

        with mock.patch.object(updater, "apply", side_effect=fake_apply):
            self.c.apply_update(updater.Release("9.9.9", "u", 100), Path("x.exe"))
        self.assertTrue(seen["running_during_download"])
        self.assertFalse(seen["running_after_swap"])

    def test_update_failure_restarts_engine(self):
        self.c.start()

        def fake_apply(rel, exe, before_swap=None):
            before_swap()
            raise RuntimeError("boom")

        with mock.patch.object(updater, "apply", side_effect=fake_apply):
            with self.assertRaises(RuntimeError):
                self.c.apply_update(updater.Release("9.9.9", "u", 100), Path("x.exe"))
        self.assertTrue(self.c.engine_running())

    def test_engine_error_goes_to_log(self):
        self.c.on_error("Traceback: 문제")
        self.assertIn("문제", (Path(self._tmp.name) / "error.log").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
