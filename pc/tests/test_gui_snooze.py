import gc
import tkinter as tk
import unittest

from chainalarm.gui.snooze_dialog import SnoozeDialog


class SnoozeDialogTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.got = []

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def test_initial_fields(self):
        d = SnoozeDialog(self.root, 90, self.got.append)
        self.assertEqual((d.min_var.get(), d.sec_var.get()), ("1", "30"))
        d.destroy()

    def test_snooze_dialog_rejects_out_of_range(self):
        d = SnoozeDialog(self.root, 300, self.got.append)
        d.min_var.set("31")
        d.sec_var.set("0")
        d.ok()
        self.assertEqual(self.got, [])
        self.assertIn("1분~30분", d.error_label.cget("text"))
        self.assertTrue(d.winfo_exists())
        d.destroy()

    def test_snooze_presets_and_ok(self):
        d = SnoozeDialog(self.root, 300, self.got.append)
        d.preset(600)
        self.assertEqual((d.min_var.get(), d.sec_var.get()), ("10", "0"))
        d.min_var.set("2")
        d.sec_var.set("15")
        d.ok()
        self.assertEqual(self.got, [135])
        self.assertFalse(d.winfo_exists())


if __name__ == "__main__":
    unittest.main()
