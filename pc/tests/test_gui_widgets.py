import gc
import tkinter as tk
import unittest

from chainalarm.gui import theme, widgets


class WidgetTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry("400x300+0+0")

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def test_png_loads_in_tk(self):
        img = tk.PhotoImage(master=self.root, data=theme.png(5, 3, lambda x, y: (255, 0, 0, 128)))
        self.assertEqual((img.width(), img.height()), (5, 3))

    def test_switch_toggles_and_calls_back(self):
        got = []
        s = widgets.Switch(self.root, False, got.append)
        s.pack()
        self.root.update()
        s.event_generate("<Button-1>")
        self.assertEqual((s.get(), got), (True, [True]))
        s.set(False)  # 코드에서 바꾸면 콜백 없음
        self.assertEqual((s.get(), got), (False, [True]))

    def test_check_and_radio(self):
        c = widgets.CircleCheck(self.root, False)
        c.pack()
        self.root.update()
        c.event_generate("<Button-1>")
        self.assertTrue(c.get())
        r = widgets.Radio(self.root, True)
        self.assertTrue(r.get())

    def test_row_paddings_scale_with_dpi(self):
        old = self.root.tk.call("tk", "scaling")
        self.root.tk.call("tk", "scaling", 2.0)  # 150%
        try:
            card = tk.Frame(self.root)
            card.pack()
            widgets.nav_row(card, "알람음", lambda: None)
            widgets.field_row(card, "이름", tk.StringVar(master=self.root))
            rows = card.winfo_children()
            self.assertEqual(int(rows[0].pack_info()["pady"]), 12)  # 8px x 1.5
            self.assertEqual(int(rows[1].pack_info()["pady"]), 9)  # 6px x 1.5
        finally:
            self.root.tk.call("tk", "scaling", old)

    def test_background_stripes_capped(self):
        p = widgets.Page(self.root)
        p._draw_bg(400, 20000)
        self.assertLessEqual(len(p.find_withtag("bg")), 400)

    def test_pill_image_cache_bounded_and_buttons_keep_images(self):
        b = widgets.PillButton(self.root, "완료", lambda: None)
        b.pack()
        self.root.update()
        for w in range(10, 10 + theme.PILL_CACHE_MAX + 30):
            theme.pill(self.root, w, 6, "#3E7BFA")
        pills = [k for k in theme._cache(self.root) if k[0] == "pill"]
        self.assertLessEqual(len(pills), theme.PILL_CACHE_MAX)
        self.assertGreater(b._pill.width(), 0)  # 캐시에서 빠져도 단추 그림은 살아 있다

    def test_pill_widths_share_images_in_steps(self):
        imgs = set()
        for w in (201, 202, 203):
            b = widgets.PillButton(self.root, "x", lambda: None, width=w)
            b.pack()
            self.root.update()
            imgs.add(str(b._pill))
        self.assertEqual(len(imgs), 1)

    def test_page_stacks_blocks(self):
        p = widgets.Page(self.root)
        p.pack(fill="both", expand=True)
        t = p.add_text("머리말", 20, bold=True)
        a = p.add_card()
        tk.Label(a, text="x", bg=theme.CARD).pack()
        b = p.add_card()
        tk.Label(b, text="y", bg=theme.CARD).pack()
        self.root.update()
        self.assertLess(p.bbox(t.item)[3], a.winfo_y())
        self.assertLess(a.winfo_y() + a.winfo_height(), b.winfo_y())

    def test_page_hide_block(self):
        p = widgets.Page(self.root)
        p.pack(fill="both", expand=True)
        a = p.add_card()
        tk.Label(a, text="x" * 3, bg=theme.CARD, height=3).pack()
        b = p.add_card()
        tk.Label(b, text="y", bg=theme.CARD).pack()
        self.root.update()
        y_before = b.winfo_y()
        p.set_visible(a, False)
        self.root.update()
        self.assertFalse(p.is_visible(a))
        self.assertLess(b.winfo_y(), y_before)

    def test_page_wheel_scrolls_only_when_long(self):
        p = widgets.Page(self.root)
        p.pack(fill="both", expand=True)
        f = p.add_card()
        tk.Label(f, text="x", bg=theme.CARD).pack()
        self.root.update()
        p.event_generate("<MouseWheel>", delta=-120)
        self.assertEqual(p.yview()[0], 0.0)
        for i in range(30):
            tk.Label(f, text=f"줄 {i}", bg=theme.CARD).pack()
        self.root.update()
        p.event_generate("<MouseWheel>", delta=-120)
        self.root.update()
        self.assertGreater(p.yview()[0], 0.0)

    def test_pill_invoke(self):
        got = []
        b = widgets.PillButton(self.root, "저장", lambda: got.append(1))
        b.pack()
        self.root.update()
        b.invoke()
        b.config_state(False)
        b.invoke()
        self.assertEqual(got, [1])
        b.set_text("저장됨")
        self.assertEqual(b.text, "저장됨")

    def _click(self, w):
        w.event_generate("<ButtonPress-1>", x=5, y=5)
        w.event_generate("<ButtonRelease-1>", x=5, y=5)

    def test_pill_keyboard_invokes_and_respects_hold(self):
        got = []
        b = widgets.PillButton(self.root, "완료", lambda: got.append(1))
        b.pack()
        self.root.update()
        self.assertTrue(int(b.cget("takefocus")))
        b.focus_force()  # Tab으로 초점이 온 상태
        self.root.update()
        b.event_generate("<KeyPress-space>")
        b.event_generate("<KeyPress-Return>")
        self.assertEqual(got, [1, 1])
        b.hold_clicks(10)
        b.event_generate("<KeyPress-Return>")
        self.assertEqual(got, [1, 1])

    def test_pill_key_does_not_reach_window_binding(self):
        """단추에서 Enter를 누르면 그 단추만 실행되고, 창의 Enter(확인) 바인딩까지 가지 않는다."""
        got = []
        self.root.bind("<Return>", lambda _e: got.append("window"))
        b = widgets.PillButton(self.root, "취소", lambda: got.append("button"))
        b.pack()
        b.focus_force()
        self.root.update()
        b.event_generate("<KeyPress-Return>")
        self.assertEqual(got, ["button"])

    def test_buttons_ignore_release_without_press(self):
        """다른 곳에서 누른 마우스를 단추 위에서 떼면(창이 포인터 아래 새로 뜬 경우 등) 눌리지 않는다."""
        got = []
        pill = widgets.PillButton(self.root, "완료", lambda: got.append("pill"))
        icon = widgets.IconButton(self.root, "+", lambda: got.append("icon"))
        pill.pack()
        icon.pack()
        self.root.update()
        for w in (pill, icon):
            w.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.assertEqual(got, [])
        self._click(pill)
        self._click(icon)
        self.assertEqual(got, ["pill", "icon"])

    def test_pill_hold_clicks(self):
        got = []
        b = widgets.PillButton(self.root, "완료", lambda: got.append(1))
        b.pack()
        self.root.update()
        b.hold_clicks(10)
        self._click(b)
        self.assertEqual(got, [])  # 막아 둔 동안 마우스로는 안 눌린다
        b.invoke()
        b.hold_clicks(0)
        self._click(b)
        self.assertEqual(got, [1, 1])

    def test_segmented(self):
        var = tk.StringVar(master=self.root, value="a")
        s = widgets.Segmented(self.root, [("a", "가"), ("b", "나")], var)
        s.pack()
        self.root.update()
        s.buttons["b"].invoke()
        self.assertEqual(var.get(), "b")

    def test_scale_images(self):
        self.root.tk.call("tk", "scaling", 96 / 72)
        w1 = theme.switch_img(self.root, True).width()
        self.root.tk.call("tk", "scaling", 192 / 72)
        w2 = theme.switch_img(self.root, True).width()
        self.assertAlmostEqual(w2 / w1, 2.0, delta=0.1)

    def test_ampm(self):
        self.assertEqual([theme.ampm(h, m) for h, m in ((0, 5), (7, 30), (12, 0), (23, 59))],
                         [("오전", "12:05"), ("오전", "7:30"), ("오후", "12:00"), ("오후", "11:59")])

    def test_gradient_color(self):
        self.assertEqual(theme.gradient_at(0.0, theme.PAGE_GRADIENT), theme.BG_TOP)
        self.assertEqual(theme.gradient_at(1.0, theme.PAGE_GRADIENT), theme.BG_BOTTOM)


if __name__ == "__main__":
    unittest.main()
