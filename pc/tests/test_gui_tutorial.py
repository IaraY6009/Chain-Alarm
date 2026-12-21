import gc
import tkinter as tk
import unittest

from chainalarm.gui.tutorial import PAGES, TutorialWindow, timeline_state


class TutorialTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.closed = []

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def test_timeline_state(self):
        self.assertEqual(timeline_state(0.0), (0.0, 0))
        self.assertEqual(timeline_state(0.6 * 3.0)[1], 1)
        self.assertEqual(timeline_state(1.0)[1], -1)
        self.assertAlmostEqual(timeline_state(4.0)[0], 0.0)
        self.assertEqual(timeline_state(3.5)[0], 1.0)

    def test_five_pages(self):
        self.assertEqual([p.kind for p in PAGES], ["intro", "dynamic", "static", "ring", "manage"])
        self.assertIn("동적 체인", PAGES[1].title)
        self.assertIn("정적 체인", PAGES[2].title)

    def test_pages_and_finish_button(self):
        w = TutorialWindow(self.root, lambda: self.closed.append(1))
        self.assertEqual(w.next_btn_text(), "다음")
        for _ in range(4):
            w.next()
        self.assertEqual(w.page, 4)
        self.assertEqual(w.next_btn_text(), "시작하기")
        w.prev()
        self.assertEqual(w.page, 3)
        w.next()
        w.next()  # 마지막 장에서 다음 = 닫기
        self.assertEqual(self.closed, [1])
        self.assertFalse(w.winfo_exists())

    def test_draws_every_page(self):
        w = TutorialWindow(self.root, lambda: None)
        for i in range(5):
            w.page = i
            w.draw(1.2)
            self.assertGreater(len(w.art.find_all()), 3)
        w.skip()

    def test_animation_stops_when_closed(self):
        w = TutorialWindow(self.root, lambda: self.closed.append(1))
        self.root.update()
        self.assertTrue(w.animating)
        w.skip()
        self.assertFalse(w.animating)
        self.assertEqual(self.closed, [1])
        self.root.update()


if __name__ == "__main__":
    unittest.main()
