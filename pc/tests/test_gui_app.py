import gc
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path

from chainalarm.editing import draft_from
from chainalarm.gui.app import GuiApp
from chainalarm.gui.editor import EditorDialog
from chainalarm.model import Anchor, Step, Template
from chainalarm.schedule import Ring
from chainalarm.store import Store
from chainalarm.text import describe_start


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

    def test_ring_window_close_button_keeps_window(self):
        self.app.controller.on_ring(Ring(datetime(2026, 12, 21, 7, 30), "s1", 0))
        self.root.update()
        self.app.ring.on_close()
        self.assertEqual(self.app.ring.state(), "normal")
        self.assertIn("완료 또는 미루기", self.app.ring.hint_label.cget("text"))

    def test_ring_window_usable_while_editor_open(self):
        self.app.show()
        dlg = EditorDialog(self.root, draft_from(None), [], True, lambda d, e: None)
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
        dlg = EditorDialog(self.root, draft_from(None), [], True, lambda d, e: None)
        self.root.update()
        self.assertIsNone(self.root.grab_current())
        dlg.destroy()

    def test_main_list_shows_templates(self):
        self.app.controller.engine.set_enabled("s1", True)
        self.app.show()
        tree = self.app.main.tree
        rows = [tree.item(i, "values") for i in tree.get_children()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0][2], "정적 체인")
        self.assertEqual(rows[0][3], describe_start(self.static))
        self.assertNotEqual(rows[0][4], "-")  # 켜진 템플릿은 다음 시각이 있다
        self.assertEqual(rows[1][4], "-")

    def test_toggle_dynamic_starts_chain(self):
        self.app.show()
        self.app.main.tree.selection_set("d1")
        self.app.main.toggle_selected()
        self.assertTrue(self.store.get("d1").enabled)
        self.assertIn("d1", self.store.state["bases"])
        self.assertIn("시작", self.app.main.status_label.cget("text"))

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
        self.assertNotEqual(self.app.main.banner.winfo_manager(), "")


if __name__ == "__main__":
    unittest.main()
