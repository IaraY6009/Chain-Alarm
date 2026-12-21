import tempfile
import unittest
from datetime import datetime as D, timedelta
from pathlib import Path

from chainalarm.engine import Engine
from chainalarm.model import Anchor, Step, Template
from chainalarm.store import Store


class EngineTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        self.now = D(2026, 12, 21, 10, 0, 0)
        self.rung = []
        self.missed = []
        self.eng = Engine(self.store, self.rung.append, clock=lambda: self.now, on_missed=self.missed.extend)

    def tearDown(self):
        self._tmp.cleanup()

    def at(self, **kw):
        self.now = D(2026, 12, 21, 10, 0, 0) + timedelta(**kw)
        return self.eng.tick()

    def dynamic(self):
        t = Template(id="dyn", name="d", type="dynamic_chain", enabled=False, snooze_sec=300,
                     anchor=None, steps=[Step("a", 60), Step("b", 60)])
        self.store.add(t)
        return t

    def daily(self, h=10, m=1):
        t = Template(id="day", name="s", type="static", enabled=True, snooze_sec=300,
                     anchor=Anchor([], h, m, True))
        self.store.add(t)
        return t

    def test_tick_fires_due_ring_once(self):
        self.daily()
        self.eng.tick()
        self.at(minutes=1)
        self.at(minutes=1)
        self.assertEqual([(r.template_id, r.index) for r in self.rung], [("day", 0)])

    def test_dynamic_enable_sets_base_and_autodisables(self):
        t = self.dynamic()
        self.eng.set_enabled("dyn", True)
        self.eng.tick()
        self.at(seconds=61)
        self.assertEqual(len(self.rung), 1)
        self.at(seconds=121)
        self.assertEqual([r.index for r in self.rung], [0, 1])
        self.assertFalse(t.enabled)
        self.assertNotIn("dyn", self.store.state["bases"])

    def test_snooze_refires(self):
        self.dynamic()
        self.eng.set_enabled("dyn", True)
        self.eng.tick()
        self.at(seconds=60)
        self.eng.snooze(self.rung[0], 300)
        self.at(seconds=120)
        self.assertEqual([r.index for r in self.rung], [0, 1])  # 체인 시각은 그대로
        self.at(seconds=360)
        self.assertEqual([r.index for r in self.rung], [0, 1, 0])
        self.at(seconds=420)
        self.assertEqual(len(self.rung), 3)

    def test_snooze_seconds(self):
        self.dynamic()
        self.eng.set_enabled("dyn", True)
        self.eng.tick()
        self.at(seconds=60)
        self.eng.snooze(self.rung[0], 90)
        due = self.store.state["snoozes"][0]["due"]
        self.assertEqual(due - self.now.timestamp(), 90)

    def test_snooze_range(self):
        self.daily()
        self.eng.tick()
        self.at(minutes=1)
        for bad in (59, 1801, 300.0):
            with self.assertRaises(ValueError):
                self.eng.snooze(self.rung[0], bad)

    def test_startup_reports_missed_without_ringing(self):
        self.daily()
        self.store.state["last_seen"] = D(2026, 12, 21, 9).timestamp()
        missed = self.eng.startup()
        self.assertEqual([(r.when, r.index) for r in missed], [])
        self.now = D(2026, 12, 21, 12)
        missed = self.eng.startup()
        self.assertEqual([r.when for r in missed], [D(2026, 12, 21, 10, 1)])
        self.assertEqual(self.rung, [])

    def test_tick_returns_at_most_60(self):
        self.daily(h=18)
        self.assertLessEqual(self.eng.tick(), 60)
        self.assertEqual(self.eng.next_ring_time(), D(2026, 12, 21, 18, 1))

    def test_tick_returns_seconds_until_next(self):
        self.daily(h=10, m=0)
        self.now = D(2026, 12, 21, 9, 59, 30)
        self.assertAlmostEqual(self.eng.tick(), 30, delta=0.01)

    def test_idle_tick_does_not_rewrite_data(self):
        self.daily(h=18)
        self.store.save()
        (Path(self._tmp.name) / "data.json").unlink()
        self.at(minutes=1)
        self.assertFalse((Path(self._tmp.name) / "data.json").exists())

    def test_autodisable_tick_saves_data(self):
        self.dynamic()
        self.eng.set_enabled("dyn", True)
        (Path(self._tmp.name) / "data.json").unlink()
        self.at(seconds=121)
        self.assertTrue((Path(self._tmp.name) / "data.json").exists())

    def test_tick_after_sleep_reports_old_rings_as_missed(self):
        self.daily(h=10, m=1)
        self.store.state["last_seen"] = D(2026, 12, 21, 9).timestamp()
        self.now = D(2026, 12, 21, 11)  # 노트북이 절전에서 깨어남
        self.eng.tick()
        self.assertEqual(self.rung, [])
        self.assertEqual([r.when for r in self.missed], [D(2026, 12, 21, 10, 1)])

    def test_slightly_late_ring_still_rings(self):
        self.daily(h=10, m=1)
        self.eng.tick()
        self.at(minutes=2)  # 1분 늦게 깨어남(2분 이내)
        self.assertEqual(len(self.rung), 1)

    def test_unanswered_ring_rerings_after_restart(self):
        self.daily(h=10, m=1)
        self.store.save()
        self.eng.tick()
        self.at(minutes=1)
        ring = self.rung[0]
        # 응답 없이 프로그램 종료 -> 30분 뒤 다시 실행: Android와 같이 다시 울린다
        store2 = Store(Path(self._tmp.name))
        store2.load()
        self.now = D(2026, 12, 21, 10, 30)
        eng2 = Engine(store2, lambda r: None, clock=lambda: self.now)
        self.assertNotIn(ring, eng2.startup())
        self.assertEqual(eng2.unanswered(), [ring])

    def test_old_unanswered_ring_reported_missed_on_restart(self):
        self.daily(h=10, m=1)
        self.store.save()
        self.eng.tick()
        self.at(minutes=1)
        ring = self.rung[0]
        store2 = Store(Path(self._tmp.name))
        store2.load()
        self.now = D(2026, 12, 21, 23, 0)  # 12시간 넘게 지남
        eng2 = Engine(store2, lambda r: None, clock=lambda: self.now)
        self.assertIn(ring, eng2.startup())
        self.assertEqual(eng2.unanswered(), [])

    def test_answered_ring_not_reported_on_restart(self):
        self.daily(h=10, m=1)
        self.store.save()
        self.eng.tick()
        self.at(minutes=1)
        self.eng.complete(self.rung[0])
        store2 = Store(Path(self._tmp.name))
        store2.load()
        self.now = D(2026, 12, 21, 10, 30)
        self.assertEqual(Engine(store2, lambda r: None, clock=lambda: self.now).startup(), [])

    def test_save_failure_in_tick_still_rings(self):
        self.daily(h=10, m=1)
        self.eng.tick()
        from unittest import mock
        with mock.patch.object(self.store, "save", side_effect=PermissionError("locked by antivirus")):
            self.at(minutes=1)
        self.assertEqual(len(self.rung), 1)

    def test_idle_tick_does_not_write_state(self):
        self.daily(h=18)
        self.store.save()
        (Path(self._tmp.name) / "state.json").unlink()
        self.at(minutes=1)
        self.assertFalse((Path(self._tmp.name) / "state.json").exists())

    def test_enabling_repeat_chain_midcycle_skips_current_cycle(self):
        t = Template(id="c", name="c", type="static_chain", enabled=False, snooze_sec=300,
                     anchor=Anchor([], 10, 0, True), steps=[Step("b", 1800)])
        self.store.add(t)
        self.now = D(2026, 12, 21, 10, 10)
        self.eng.set_enabled("c", True)
        self.eng.tick()
        self.assertEqual(self.eng.next_ring_time(), D(2026, 12, 22, 10, 0))
        self.now = D(2026, 12, 21, 10, 30)
        self.eng.tick()
        self.assertEqual(self.rung, [])

    def test_snooze_on_disabled_template_is_dropped(self):
        self.daily(h=10, m=1)
        self.eng.tick()
        self.at(minutes=1)
        r = self.rung[0]
        self.eng.set_enabled("day", False)
        self.eng.snooze(r, 300)
        self.assertEqual(self.store.state["snoozes"], [])
        self.assertEqual(self.store.state["pending"], [])

    def test_disable_clears_snoozes(self):
        self.dynamic()
        self.eng.set_enabled("dyn", True)
        self.eng.tick()
        self.at(seconds=60)
        self.eng.snooze(self.rung[0], 300)
        self.eng.set_enabled("dyn", False)
        self.assertEqual(self.store.state["snoozes"], [])


if __name__ == "__main__":
    unittest.main()
