import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from chainalarm import ui, updater
from chainalarm.model import Anchor, Template
from chainalarm.schedule import Ring
from chainalarm.store import Store


class FakePlayer:
    def __init__(self):
        self.calls = []

    def play_loop(self, path):
        self.calls.append("play")

    def stop(self):
        self.calls.append("stop")


class AppTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        self.store.add(Template(id="t", name="t", type="static", enabled=True, snooze_min=5,
                                anchor=Anchor([], 8, 0, True)))
        self.app = ui.App(self.store)
        self.app.player = FakePlayer()

    def tearDown(self):
        self._tmp.cleanup()

    def test_alarm_arriving_during_response_is_handled_before_stop(self):
        r1 = Ring(datetime(2026, 12, 21, 8), "t", 0)
        r2 = Ring(datetime(2026, 12, 21, 8, 1), "t", 0)
        self.app.on_ring(r1)
        answers = iter(["1", "1"])

        def fake_input(prompt):
            if not hasattr(fake_input, "fired"):
                fake_input.fired = True
                self.app.on_ring(r2)  # 응답 중에 새 알람 도착
            return next(answers)

        with mock.patch("builtins.input", fake_input), mock.patch.object(ui, "_bring_to_front"):
            self.app.handle_alarms()
        self.assertTrue(self.app.alarms.empty())
        self.assertEqual(self.app.player.calls[-1], "stop")
        self.assertEqual(self.app.player.calls.count("stop"), 1)

    def test_alarm_during_prompt_does_not_autocomplete_previous(self):
        r1 = Ring(datetime(2026, 12, 21, 8), "t", 0)
        r2 = Ring(datetime(2026, 12, 21, 8, 1), "t", 0)
        self.app.on_ring(r1)
        answers = iter(["", "2", "", "1"])  # 새 알람 안내를 보고 Enter -> 다시 물음 -> 미루기(기본) / r2 완료

        def fake_input(prompt):
            if not hasattr(fake_input, "fired"):
                fake_input.fired = True
                self.app.on_ring(r2)  # 첫 알람 질문 중에 두 번째 알람
            return next(answers)

        with mock.patch("builtins.input", fake_input), mock.patch.object(ui, "_bring_to_front"), \
                mock.patch.object(self.app.engine, "complete") as complete, \
                mock.patch.object(self.app.engine, "snooze") as snooze:
            self.app.handle_alarms()
        snooze.assert_called_once_with(r1, 5)
        complete.assert_called_once_with(r2)

    def test_unanswered_alarm_sound_stops_after_timeout(self):
        self.app.SILENCE_AFTER = 0.05
        self.app.on_ring(Ring(datetime(2026, 12, 21, 8), "t", 0))
        import time
        time.sleep(0.3)
        self.assertEqual(self.app.player.calls[-1], "stop")
        self.assertFalse(self.app.alarms.empty())  # 알람 자체는 응답을 기다린다

    def test_ctrl_c_at_alarm_prompt_keeps_alarm(self):
        r1 = Ring(datetime(2026, 12, 21, 8), "t", 0)
        self.app.on_ring(r1)

        def fake_input(prompt):
            raise KeyboardInterrupt

        with mock.patch("builtins.input", fake_input), mock.patch.object(ui, "_bring_to_front"):
            with self.assertRaises(KeyboardInterrupt):
                self.app.handle_alarms()
        self.assertEqual(self.app.alarms.get_nowait(), r1)  # 알람이 사라지지 않고 다시 응답할 수 있다

    def test_editing_once_alarm_to_repeat_recomputes_base(self):
        from chainalarm.engine import Engine
        now = [datetime(2026, 12, 21, 9)]  # 월 09:00
        self.app.engine = Engine(self.store, self.app.on_ring, clock=lambda: now[0])
        t = Template(id="o", name="o", type="static", enabled=False, snooze_min=5, anchor=Anchor([0], 8, 0, False))
        self.store.add(t)
        self.app.engine.set_enabled("o", True)  # 다음 주 월 08:00이 base
        answers = iter(["3", "0"])
        with mock.patch.object(self.app, "pick_template", return_value=t), \
                mock.patch.object(self.app, "ask", side_effect=lambda p: next(answers)), \
                mock.patch.object(self.app, "ask_anchor", return_value=Anchor([], 7, 0, True)):
            self.app.cmd_edit()
        self.assertEqual(self.app.engine.next_ring_time(), datetime(2026, 12, 22, 7, 0))

    def test_parse_int_korean_message(self):
        with self.assertRaises(ValueError) as cm:
            ui.parse_int("abc")
        self.assertIn("숫자", str(cm.exception))

    def test_update_stops_engine_and_skips_final_save(self):
        self.app.update = updater.Release("9.9.9", "u", 100)
        seen = {}

        def fake_apply(rel, exe, before_swap=None):
            seen["running_during_download"] = not self.app.stop.is_set()
            before_swap()

        with mock.patch.object(updater, "is_frozen", return_value=True), \
                mock.patch.object(updater, "apply", side_effect=fake_apply) as apply, \
                mock.patch.object(self.app, "ask_yes", return_value=True):
            with self.assertRaises(ui.Quit):
                self.app.cmd_update()
        apply.assert_called_once()
        self.assertTrue(seen["running_during_download"])  # 내려받는 동안에는 알람이 계속 울린다
        self.assertTrue(self.app.stop.is_set())       # 엔진 스레드를 먼저 멈춤
        self.assertTrue(self.app.skip_final_save)     # 새 버전이 시작된 뒤 옛 버전이 state를 덮어쓰지 않음


if __name__ == "__main__":
    unittest.main()
