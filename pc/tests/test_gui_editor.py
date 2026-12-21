import gc
import tkinter as tk
import unittest

from chainalarm.editing import Draft, StepDraft
from chainalarm.gui.editor import EditorDialog


def chain_draft():
    return Draft("static_chain", "출근준비", 7, 30, [0, 1, 2, 3, 4], True, "기상", None,
                 [StepDraft("씻기", "10분", "bell.wav", True), StepDraft("출발", "1시간 30분", None, False)], 300)


class EditorTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.saved = []

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def open(self, draft, is_new=False, on_save=None):
        dlg = EditorDialog(self.root, draft, ["bell.wav"], is_new, on_save or (lambda d, e: self.saved.append((d, e))))
        self.root.update_idletasks()
        return dlg

    def test_read_draft_roundtrip(self):
        d = chain_draft()
        dlg = self.open(d)
        self.assertEqual(dlg.read_draft(), d)

    def test_type_switch_hides_anchor(self):
        dlg = self.open(Draft("static_chain", "", 8, 0, [], True, "", None, [], 300), is_new=True)
        self.assertTrue(dlg.enable_var.get())
        dlg.type_var.set("dynamic_chain")
        self.root.update_idletasks()
        self.assertEqual(dlg.anchor_frame.winfo_manager(), "")
        self.assertNotEqual(dlg.chain_frame.winfo_manager(), "")
        self.assertFalse(dlg.enable_var.get())
        dlg.type_var.set("static")
        self.root.update_idletasks()
        self.assertNotEqual(dlg.anchor_frame.winfo_manager(), "")
        self.assertEqual(dlg.chain_frame.winfo_manager(), "")
        self.assertTrue(dlg.enable_var.get())

    def test_save_error_shown(self):
        def bad(d, e):
            raise ValueError("x")
        dlg = self.open(chain_draft(), on_save=bad)
        dlg.save()
        self.assertEqual(dlg.error_label.cget("text"), "x")
        self.assertTrue(dlg.winfo_exists())

    def test_save_calls_back_and_closes(self):
        dlg = self.open(chain_draft(), is_new=True)
        dlg.save()
        self.assertEqual(self.saved, [(chain_draft(), True)])
        self.assertFalse(dlg.winfo_exists())

    def test_bad_hour_shown_as_error(self):
        dlg = self.open(chain_draft())
        dlg.hour_var.set("25")
        dlg.save()
        self.assertIn("0~23", dlg.error_label.cget("text"))
        self.assertEqual(self.saved, [])

    def test_step_move_up(self):
        dlg = self.open(chain_draft())
        dlg.steps_tree.selection_set(dlg.steps_tree.get_children()[1])
        dlg.move_step(-1)
        self.assertEqual([s.label for s in dlg.read_draft().steps], ["출발", "씻기"])
        self.assertEqual(dlg.steps_tree.selection(), (dlg.steps_tree.get_children()[0],))


if __name__ == "__main__":
    unittest.main()
