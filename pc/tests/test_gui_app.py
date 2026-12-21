import gc
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path

from chainalarm.editing import draft_from
from unittest import mock

from chainalarm import settings, winsys
from chainalarm.gui.app import GuiApp
from chainalarm.gui.editor import EditorDialog
from chainalarm.model import Anchor, Step, Template
from chainalarm.schedule import Ring
from chainalarm.store import Store


class FakePlayer:
    def __init__(self):
        self.playing = None

    def play_loop(self, path):
        self.playing = path

    def stop(self):
        self.playing = None


class GuiAppTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self._tmp.name))
        self.store.load()
        self.static = Template("s1", "출근준비", "static_chain", False, 300,
                               Anchor([0, 1, 2, 3, 4], 7, 30, True, "기상"), [Step("출발", 1800)])
        self.dyn = Template("d1", "라면", "dynamic_chain", False, 180, None, [Step("불 끄기", 180)])
        self.store.add(self.static)
        self.store.add(self.dyn)
        self.store.save()
        self.app = GuiApp(self.store, start_hidden=True, player=FakePlayer(), use_tray=False,
                          check_updates=False)
        self.app.settings["tutorial_shown"] = True  # 다른 테스트에서 튜토리얼이 뜨지 않게
        self.app.start()
        self.root = self.app.root

    def tearDown(self):
        self.app.shutdown(save=False)
        self.app = self.root = None
        gc.collect()  # tk 객체는 메인 스레드에서 정리되어야 한다
        self._tmp.cleanup()

    def pump(self, until, timeout=3.0):
        """mainloop을 돌리며 until()이 참이 될 때까지 기다린다(다른 스레드의 tk 호출은 mainloop가 있어야 처리됨)."""
        def check():
            if until():
                self.root.quit()
            else:
                self.root.after(20, check)
        self.root.after(20, check)
        self.root.after(int(timeout * 1000), self.root.quit)
        self.root.mainloop()

    def test_notify_from_thread_shows_ring_window(self):
        r = Ring(datetime(2026, 12, 21, 7, 30), "s1", 0)
        self.root.after(50, lambda: threading.Thread(target=self.app.controller.on_ring, args=(r,)).start())
        self.pump(lambda: self.app.ring.state() == "normal")
        self.assertEqual(self.app.ring.state(), "normal")
        self.assertIn("출근준비", self.app.ring.name_label.cget("text"))
        self.assertEqual(self.app.ring.label_label.cget("text"), "기상")

    def test_complete_from_ring_window_hides_it(self):
        r = Ring(datetime(2026, 12, 21, 7, 30), "s1", 0)
        self.app.controller.on_ring(r)
        self.root.update()
        self.assertEqual(self.app.ring.state(), "normal")
        self.app.ring.complete_btn.invoke()
        self.root.update()
        self.assertEqual(self.app.ring.state(), "withdrawn")
        self.assertIsNone(self.app.controller.current())

    def test_ring_ignores_clicks_right_after_appearing(self):
        """알람 창이 마우스 포인터 아래 뜨는 순간의 클릭으로 알람이 끝나면 안 된다."""
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        for b in (self.app.ring.complete_btn, self.app.ring.snooze_btn):
            b.event_generate("<ButtonRelease-1>", x=5, y=5)  # 누르지 않은 떼기
            b.event_generate("<ButtonPress-1>", x=5, y=5)  # 뜬 직후의 클릭
            b.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root.update()
        self.assertEqual(self.app.ring.state(), "normal")
        self.assertIsNotNone(self.app.controller.current())
        b = self.app.ring.complete_btn
        b.hold_clicks(0)  # 잠시 뒤에는 클릭이 먹는다
        b.event_generate("<ButtonPress-1>", x=5, y=5)
        b.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.root.update()
        self.assertIsNone(self.app.controller.current())

    def test_ring_buttons_work_from_keyboard(self):
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        b = self.app.ring.complete_btn
        self.assertTrue(int(b.cget("takefocus")))
        b.focus_force()
        self.root.update()
        b.event_generate("<KeyPress-Return>")  # 뜬 직후에는 키도 무시
        self.root.update()
        self.assertIsNotNone(self.app.controller.current())
        b.hold_clicks(0)
        b.event_generate("<KeyPress-space>")
        self.root.update()
        self.assertIsNone(self.app.controller.current())

    def test_menu_order_matches_spec(self):
        m = self.app.main.menu
        labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) != "separator"]
        want = ["가져오기", "내보내기", "알람음 관리", "사용 설명 보기", "업데이트 확인", "Windows 시작 시 실행", "정보", "종료"]
        self.assertEqual(len(labels), len(want))
        for got, w in zip(labels, want):
            self.assertTrue(got.startswith(w), (got, w))

    def test_ring_window_close_button_keeps_window(self):
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        self.app.ring.on_close()
        self.assertEqual(self.app.ring.state(), "normal")
        self.assertIn("완료 또는 미루기", self.app.ring.hint_label.cget("text"))

    def test_ring_window_usable_while_editor_open(self):
        self.app.show()
        dlg = EditorDialog(self.root, draft_from(None), self.app.sounds_access(), True, lambda d, e: None)
        self.root.update()
        self.assertIsNotNone(self.root.grab_current())  # 편집 창이 입력을 잡고 있다
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        self.assertIsNone(self.root.grab_current())  # 알람 창 단추가 눌리도록 잡기를 푼다
        self.app.ring.complete_btn.invoke()
        self.root.update()
        self.assertEqual(self.root.grab_current(), dlg)  # 응답 뒤 편집 창이 다시 모달
        dlg.destroy()

    def test_editor_opened_during_alarm_does_not_block_it(self):
        self.app.show()
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        dlg = EditorDialog(self.root, draft_from(None), self.app.sounds_access(), True, lambda d, e: None)
        self.root.update()
        self.assertIsNone(self.root.grab_current())
        dlg.destroy()

    def test_main_rows_show_templates(self):
        self.app.controller.engine.set_enabled("s1", True)
        self.app.show()
        self.root.update()
        rows = self.app.main.rows
        self.assertEqual(list(rows), ["s1", "d1"])
        self.assertEqual(rows["s1"].time_label.cget("text"), "7:30")
        self.assertIn("정적 체인", rows["s1"].meta_label.cget("text"))
        self.assertTrue(rows["s1"].switch.get())
        self.assertNotEqual(rows["s1"].next_label.cget("text"), "")  # 켜진 템플릿은 다음 시각이 있다
        self.assertEqual(rows["d1"].time_label.cget("text"), "켠 순간부터")
        self.assertFalse(rows["d1"].switch.get())

    def test_switch_on_dynamic_starts_chain(self):
        self.app.show()
        self.root.update()
        self.app.main.rows["d1"].switch.set_and_notify(True)
        self.assertTrue(self.store.get("d1").enabled)
        self.assertIn("d1", self.store.state["bases"])
        self.assertIn("지금부터", self.app.main.status_text())

    def test_header_shows_remaining(self):
        self.app.show()
        self.root.update()
        self.assertEqual(self.app.main.header_text(), "켜진 알람이 없습니다")
        self.app.main.rows["s1"].switch.set_and_notify(True)
        self.root.update()
        self.assertTrue(self.app.main.header_text().endswith("후에 알람"))

    def test_delete_asks_and_removes(self):
        self.app.show()
        self.app.confirm = lambda *a: False
        self.app.main.delete("s1")
        self.assertIsNotNone(self.store.get("s1"))
        self.app.confirm = lambda *a: True
        self.app.main.delete("s1")
        self.root.update()
        self.assertIsNone(self.store.get("s1"))
        self.assertEqual(list(self.app.main.rows), ["d1"])

    def test_menu_has_items(self):
        m = self.app.main.menu
        labels = [m.entrycget(i, "label") for i in range(m.index("end") + 1) if m.type(i) != "separator"]
        for want in ("가져오기...", "내보내기...", "알람음 관리", "사용 설명 보기", "Windows 시작 시 실행", "정보", "종료"):
            self.assertIn(want, labels)

    def test_ring_shows_ampm_time(self):
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 8, 0), "s1", 0))
        self.root.update()
        self.assertEqual(self.app.ring.time_label.cget("text"), "오전 8:00")
        self.assertEqual((self.app.ring.min_var.get(), self.app.ring.sec_var.get()), ("5", "0"))

    def test_ring_snooze_min_sec(self):
        r = Ring(datetime(2026, 12, 21, 7, 30), "s1", 0)
        self.app.controller.on_ring(r)
        self.root.update()
        self.app.ring.min_var.set("1")
        self.app.ring.sec_var.set("30")
        got = []
        self.app.controller.engine.snooze = lambda ring, sec: got.append((ring, sec))
        self.app.ring.snooze_btn.invoke()
        self.assertEqual(got, [(r, 90)])
        self.assertIsNone(self.app.controller.current())

    def test_ring_snooze_bad_input_keeps_ringing(self):
        r = Ring(datetime(2026, 12, 21, 7, 30), "s1", 0)
        self.app.controller.on_ring(r)
        self.root.update()
        self.app.ring.min_var.set("0")
        self.app.ring.sec_var.set("10")
        self.app.ring.snooze_btn.invoke()
        self.assertIn("1분~30분", self.app.ring.error_label.cget("text"))
        self.assertEqual(self.app.controller.current(), r)

    def test_ring_plus_minus(self):
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        self.app.ring.plus_btn.invoke()
        self.assertEqual((self.app.ring.min_var.get(), self.app.ring.sec_var.get()), ("6", "0"))
        self.app.ring.min_var.set("30")
        self.app.ring.plus_btn.invoke()
        self.assertEqual(self.app.ring.min_var.get(), "30")
        self.app.ring.min_var.set("1")
        self.app.ring.sec_var.set("20")
        self.app.ring.minus_btn.invoke()
        self.assertEqual((self.app.ring.min_var.get(), self.app.ring.sec_var.get()), ("1", "0"))

    def test_sounds_access_display(self):
        acc = self.app.sounds_access()
        self.assertEqual(acc.display(None), "기본 알람음")
        self.assertEqual(acc.display("a.wav"), "a.wav")

    def test_dialogs_over_visible_main_are_shown(self):
        self.app.show()
        self.root.update()
        dlg = EditorDialog(self.root, draft_from(None), self.app.sounds_access(), True, lambda d, e: None)
        self.root.update()
        self.assertEqual(dlg.state(), "normal")  # 보이지 않는 채 입력만 잡으면 앱이 멈춘 것처럼 된다
        dlg.destroy()

    def test_first_show_opens_tutorial_once(self):
        self.app.settings.pop("tutorial_shown")
        self.app.show()
        self.root.update()
        self.assertIsNotNone(self.app.tutorial)
        self.app.tutorial.skip()
        self.root.update()
        self.assertIsNone(self.app.tutorial)
        self.assertTrue(settings.load(self.store.dir)["tutorial_shown"])
        self.app.on_close()
        self.app.show()
        self.root.update()
        self.assertIsNone(self.app.tutorial)

    def test_hidden_start_shows_nothing_until_show(self):
        self.app.settings.pop("tutorial_shown")
        self.root.update()
        self.assertIsNone(self.app.tutorial)

    def test_open_tutorial_from_menu(self):
        self.app.show()
        self.app.open_tutorial()
        self.assertIsNotNone(self.app.tutorial)
        first = self.app.tutorial
        self.app.open_tutorial()  # 이미 열려 있으면 새로 만들지 않는다
        self.assertIs(self.app.tutorial, first)
        first.skip()

    def test_autostart_off_needs_confirm(self):
        calls = []
        self.app.can_autostart = lambda: True
        with mock.patch.object(winsys, "set_autostart", lambda on, exe: calls.append(on)), \
                mock.patch.object(winsys, "autostart_enabled", lambda: True):
            self.app.confirm = lambda *a: False
            self.app.request_autostart(False)
            self.assertEqual(calls, [])
            self.assertTrue(self.app.main.autostart_var.get())  # 취소하면 체크 복원
            self.app.confirm = lambda *a: True
            self.app.request_autostart(False)
            self.assertEqual(calls, [False])
            self.app.confirm = lambda *a: self.fail("켜기는 확인 없이")
            self.app.request_autostart(True)
            self.assertEqual(calls, [False, True])

    def test_autostart_notice_once(self):
        shown = []
        self.app.can_autostart = lambda: True
        self.app.autostart_enabled = lambda: True
        self.app.info = lambda title, text: shown.append(text)
        self.app.show()
        self.root.update()
        self.assertEqual(len(shown), 1)
        self.assertIn("시작 프로그램", shown[0])
        self.app.on_close()
        self.app.show()
        self.root.update()
        self.assertEqual(len(shown), 1)
        self.assertTrue(settings.load(self.store.dir)["autostart_notice_shown"])

    def test_close_hides_and_keeps_running(self):
        self.app.show()
        self.app.on_close()
        self.assertEqual(self.root.state(), "withdrawn")
        self.assertTrue(self.app.controller.engine_running())

    def test_missed_shows_banner(self):
        self.app.show()
        self.app.controller.on_missed([Ring(datetime(2026, 12, 21, 7, 30), "s1", 0)])
        self.root.update()
        self.assertIn("놓친 알람 1개", self.app.main.banner_label.cget("text"))
        self.assertTrue(self.app.main.page.is_visible(self.app.main.banner))


if __name__ == "__main__":
    unittest.main()
