import gc
import tkinter as tk
import unittest

from chainalarm.editing import Draft, StepDraft
from chainalarm.gui.editor import EditorDialog, StepDialog


def chain_draft():
    return Draft("static_chain", "출근준비", 7, 30, [0, 1, 2, 3, 4], True, "기상", None,
                 [StepDraft("씻기", "10분", "bell.wav", True), StepDraft("출발", "1시간 30분", None, False)], 300)


class FakeSounds:
    def __init__(self):
        self.on_pick = None

    def display(self, name):
        return name or "기본 알람음"

    def pick(self, parent, selected, on_pick, on_renamed=None):
        self.selected, self.on_pick, self.on_renamed = selected, on_pick, on_renamed


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.saved = []
        self.sounds = FakeSounds()

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def open(self, draft, is_new=False, on_save=None):
        dlg = EditorDialog(self.root, draft, self.sounds, is_new, on_save or (lambda d, e: self.saved.append((d, e))))
        self.root.update_idletasks()
        return dlg

    def test_sound_renamed_in_picker_updates_draft(self):
        d = chain_draft()
        d.anchor_sound = "bell.wav"
        dlg = self.open(d)
        dlg.pick_anchor_sound()
        self.sounds.on_renamed("bell.wav", "ring.wav")
        got = dlg.read_draft()
        self.assertEqual(got.anchor_sound, "ring.wav")
        self.assertEqual([s.sound for s in got.steps], ["ring.wav", None])
        self.sounds.on_renamed("ring.wav", None)
        got = dlg.read_draft()
        self.assertIsNone(got.anchor_sound)
        self.assertEqual([s.sound for s in got.steps], [None, None])

    def test_sound_renamed_from_step_dialog_updates_editor_and_step(self):
        dlg = self.open(chain_draft())
        dlg.edit_step(0)
        self.root.update_idletasks()
        step = next(w for w in dlg.winfo_children() if isinstance(w, StepDialog))
        step._pick()
        self.sounds.on_renamed("bell.wav", "ring.wav")
        self.assertEqual(step.sound, "ring.wav")
        self.assertEqual(dlg.read_draft().steps[0].sound, "ring.wav")
        step.ok()
        self.assertEqual(dlg.read_draft().steps[0].sound, "ring.wav")

    def test_editor_fits_screen_at_high_dpi(self):
        old = self.root.tk.call("tk", "scaling")
        self.root.tk.call("tk", "scaling", 4.0)  # 300%: 편집 창(780) 요청 높이가 화면보다 크다
        try:  # tk scaling은 같은 프로세스의 다음 Tk 창에도 남으므로 꼭 되돌린다
            dlg = self.open(chain_draft())
            self.root.update()
            sh = dlg.winfo_screenheight()
            self.assertGreater(780 * 3, sh)
            self.assertGreaterEqual(dlg.winfo_rooty(), 0)
            self.assertLessEqual(dlg.winfo_rooty() + dlg.winfo_height(), sh)
        finally:
            self.root.tk.call("tk", "scaling", old)

    def test_closing_step_dialog_restores_editor_grab(self):
        dlg = self.open(chain_draft())
        self.assertEqual(dlg.grab_current(), dlg)
        dlg.edit_step(0)
        self.root.update_idletasks()
        step = next(w for w in dlg.winfo_children() if isinstance(w, StepDialog))
        self.assertEqual(dlg.grab_current(), step)
        step.destroy()
        self.root.update()
        self.assertEqual(dlg.grab_current(), dlg)

    def test_read_draft_roundtrip(self):
        d = chain_draft()
        dlg = self.open(d)
        self.assertEqual(dlg.read_draft(), d)

    def test_type_switch_hides_anchor(self):
        dlg = self.open(Draft("static_chain", "", 8, 0, [], True, "", None, [], 300), is_new=True)
        self.assertTrue(dlg.enable_var.get())
        dlg.type_var.set("dynamic_chain")
        self.root.update_idletasks()
        self.assertFalse(dlg.page.is_visible(dlg.anchor_frame))
        self.assertTrue(dlg.page.is_visible(dlg.chain_frame))
        self.assertFalse(dlg.enable_var.get())
        dlg.type_var.set("static")
        self.root.update_idletasks()
        self.assertTrue(dlg.page.is_visible(dlg.anchor_frame))
        self.assertFalse(dlg.page.is_visible(dlg.chain_frame))
        self.assertTrue(dlg.enable_var.get())

    def test_save_error_shown(self):
        def bad(d, e):
            raise ValueError("x")
        dlg = self.open(chain_draft(), on_save=bad)
        dlg.save()
        self.assertEqual(dlg.error_text(), "x")
        self.assertTrue(dlg.winfo_exists())

    def test_save_calls_back_and_closes(self):
        dlg = self.open(chain_draft(), is_new=True)
        dlg.save()
        self.assertEqual(self.saved, [(chain_draft(), True)])
        self.assertFalse(dlg.winfo_exists())

    def test_ampm_wheel_changes_hour(self):
        dlg = self.open(Draft("static", "", 11, 0, [], True, "", None, [], 300))
        dlg.step_hour(1)
        self.assertEqual(dlg.hour_var.get(), 12)
        self.assertEqual((dlg.ampm_btn.text, dlg.hour_label.cget("text")), ("오후", "12"))
        dlg.step_hour(-13)
        self.assertEqual(dlg.hour_var.get(), 23)
        dlg.toggle_ampm()
        self.assertEqual(dlg.hour_var.get(), 11)
        dlg.step_minute(-1)
        self.assertEqual(dlg.minute_var.get(), 59)  # 분은 순환

    def test_day_buttons_sunday_first(self):
        dlg = self.open(chain_draft())
        self.assertEqual(list(dlg.day_buttons), [6, 0, 1, 2, 3, 4, 5])
        dlg.day_buttons[6].set(True)
        self.assertEqual(dlg.read_draft().days, [0, 1, 2, 3, 4, 6])

    def test_snooze_row_updates(self):
        dlg = self.open(chain_draft())
        dlg.set_snooze(90)
        self.assertEqual(dlg.read_draft().snooze_sec, 90)
        self.assertEqual(dlg.snooze_label.cget("text"), "1분 30초 ›")

    def test_sound_row_picks(self):
        dlg = self.open(chain_draft())
        dlg.pick_anchor_sound()
        self.sounds.on_pick("bell.wav")
        self.assertEqual(dlg.read_draft().anchor_sound, "bell.wav")
        self.assertEqual(dlg.sound_label.cget("text"), "bell.wav ›")

    def test_step_move_up(self):
        dlg = self.open(chain_draft())
        dlg.move_step(1, -1)
        self.assertEqual([s.label for s in dlg.read_draft().steps], ["출발", "씻기"])
        dlg.move_step(0, -1)  # 맨 위에서 위로: 그대로
        self.assertEqual([s.label for s in dlg.read_draft().steps], ["출발", "씻기"])

    def test_step_switch_toggles_enabled(self):
        dlg = self.open(chain_draft())
        dlg.step_rows[1].switch.set_and_notify(True)
        self.assertTrue(dlg.read_draft().steps[1].enabled)

    def test_step_dialog_validates_duration(self):
        got = []
        sd = StepDialog(self.root, StepDraft("a", "10분"), self.sounds, got.append, "체인 알람 수정")
        sd.dur_var.set("abc")
        sd.ok()
        self.assertEqual(got, [])
        self.assertNotEqual(sd.error_label.cget("text"), "")
        sd.dur_var.set("5m")
        sd.ok()
        self.assertEqual(got[0].duration, "5m")


if __name__ == "__main__":
    unittest.main()
