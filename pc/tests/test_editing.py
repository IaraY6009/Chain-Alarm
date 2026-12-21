import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from chainalarm.editing import (Draft, StepDraft, build_template, default_enable, draft_from, save_draft,
                                schedule_changed)
from chainalarm.engine import Engine
from chainalarm.model import Anchor, Step, Template
from chainalarm.store import Store

D = datetime


class EditingTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        self.now = D(2026, 12, 21, 9)  # 월요일
        self.eng = Engine(self.store, lambda r: None, clock=lambda: self.now)

    def tearDown(self):
        self._tmp.cleanup()

    def add(self, t):
        self.store.add(t)
        self.store.save()
        return t

    def once_chain(self):
        return self.add(Template("c", "체인", "static_chain", False, 300, Anchor([0], 10, 0, False, "시작"),
                                 [Step("둘째", 1800)]))

    def test_new_draft_defaults(self):
        d = draft_from(None)
        self.assertEqual((d.type, d.hour, d.minute, d.days, d.repeat, d.steps, d.snooze_sec),
                         ("static_chain", 8, 0, [], True, [], 300))

    def test_draft_roundtrip(self):
        t = Template("x", "루틴", "static_chain", True, 540, Anchor([0, 2], 7, 15, True, "기상", "a.wav"),
                     [Step("약", 1800, "b.wav", True), Step("운동", 5400, None, False)])
        d = draft_from(t)
        self.assertEqual(d.steps[1], StepDraft("운동", "1시간 30분", None, False))
        built = build_template(d, "x")
        self.assertFalse(built.enabled)
        built.enabled = True
        self.assertEqual(built, t)

    def test_bad_duration_message(self):
        d = draft_from(None)
        d.steps = [StepDraft("a", "abc")]
        with self.assertRaises(ValueError) as cm:
            build_template(d, "x")
        self.assertTrue(str(cm.exception).startswith("2번째 체인 알람 간격:"))
        d.type = "dynamic_chain"
        with self.assertRaises(ValueError) as cm:
            build_template(d, "x")
        self.assertTrue(str(cm.exception).startswith("1번째 체인 알람 간격:"))

    def test_empty_name_becomes_default(self):
        d = draft_from(None)
        d.type = "static"
        self.assertEqual(build_template(d, "x").name, "이름 없음")

    def test_label_only_edit_keeps_base(self):
        self.once_chain()
        self.eng.set_enabled("c", True)
        base = self.store.state["bases"]["c"]
        self.now = D(2026, 12, 21, 10, 5)  # 체인 진행 중
        d = draft_from(self.store.get("c"))
        d.anchor_label = "새 이름"
        d.steps[0].sound = "x.wav"
        save_draft(self.store, self.eng, d, "c", enable_now=False)
        self.assertEqual(self.store.state["bases"]["c"], base)
        self.assertTrue(self.store.get("c").enabled)
        self.assertEqual(self.store.get("c").anchor.label, "새 이름")

    def test_time_change_rebases(self):
        self.once_chain()
        self.eng.set_enabled("c", True)
        d = draft_from(self.store.get("c"))
        d.hour = 11
        save_draft(self.store, self.eng, d, "c", enable_now=False)
        self.assertEqual(self.store.state["bases"]["c"], D(2026, 12, 21, 11).timestamp())

    def test_once_to_repeat_next_ring(self):
        self.add(Template("o", "o", "static", False, 300, Anchor([0], 8, 0, False), []))
        self.eng.set_enabled("o", True)  # 다음 주 월 08:00
        d = draft_from(self.store.get("o"))
        d.days, d.hour, d.minute, d.repeat = [], 7, 0, True
        save_draft(self.store, self.eng, d, "o", enable_now=False)
        self.assertEqual(self.eng.next_ring_time(), D(2026, 12, 22, 7, 0))

    def test_enabled_state_read_at_save(self):
        self.once_chain()
        self.eng.set_enabled("c", True)
        d = draft_from(self.store.get("c"))
        self.eng.set_enabled("c", False)  # 편집 중에 꺼짐(체인 종료 등)
        d.name = "바뀜"
        save_draft(self.store, self.eng, d, "c", enable_now=False)
        self.assertFalse(self.store.get("c").enabled)
        self.assertEqual(self.store.get("c").name, "바뀜")

    def test_new_template_enable_now(self):
        d = draft_from(None)
        d.type, d.name, d.steps = "dynamic_chain", "라면", [StepDraft("끝", "3m")]
        t = save_draft(self.store, self.eng, d, None, enable_now=True)
        self.assertTrue(self.store.get(t.id).enabled)
        self.assertEqual(self.store.state["bases"][t.id], self.now.timestamp())
        reloaded = Store(Path(self._tmp.name))
        reloaded.load()
        self.assertIsNotNone(reloaded.get(t.id))

    def test_new_template_save_failure_does_not_duplicate(self):
        d = draft_from(None)
        d.name = "알람"
        def fail(data=True):
            raise OSError("locked by antivirus")
        self.store.save = fail
        for _ in range(2):  # 저장 실패 뒤 다시 [저장]을 눌러도 하나도 늘지 않아야 한다
            with self.assertRaises(OSError):
                save_draft(self.store, self.eng, d, None, enable_now=False)
        self.assertEqual(self.store.templates, [])

    def test_deleted_while_editing(self):
        self.once_chain()
        d = draft_from(self.store.get("c"))
        self.store.remove("c")
        with self.assertRaises(ValueError):
            save_draft(self.store, self.eng, d, "c", enable_now=False)

    def test_new_dynamic_not_enabled_by_default(self):
        self.assertFalse(default_enable("dynamic_chain"))
        self.assertTrue(default_enable("static"))
        self.assertTrue(default_enable("static_chain"))

    def test_schedule_changed(self):
        t = Template("x", "x", "static", True, 300, Anchor([0], 8, 0, True, "a", None), [])
        same = Template("x", "y", "static", True, 540, Anchor([0], 8, 0, True, "b", "s.wav"), [])
        self.assertFalse(schedule_changed(t, same))
        self.assertTrue(schedule_changed(t, Template("x", "x", "static", True, 300, Anchor([1], 8, 0, True), [])))
        self.assertTrue(schedule_changed(t, Template("x", "x", "static_chain", True, 300, Anchor([0], 8, 0, True),
                                                     [Step("a", 60)])))


if __name__ == "__main__":
    unittest.main()
