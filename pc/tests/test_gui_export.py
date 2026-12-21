import gc
import tkinter as tk
import unittest

from chainalarm.gui.export_dialog import ExportDialog
from chainalarm.model import Anchor, Template


def tpl(i):
    return Template(i, f"이름{i}", "static", False, 300, Anchor([], 7, 0, True))


class ExportDialogTest(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self):
        self.root.destroy()
        self.root = None
        gc.collect()

    def test_export_dialog_selected_ids(self):
        got = []
        d = ExportDialog(self.root, [tpl("t1"), tpl("t2")], got.append)
        self.root.update_idletasks()
        self.assertTrue(all(v.get() for v in d.vars.values()))
        d.vars["t1"].set(False)
        d.export_btn.invoke()
        self.assertEqual(got, [["t2"]])

    def test_export_disabled_when_none(self):
        got = []
        d = ExportDialog(self.root, [tpl("t1"), tpl("t2")], got.append)
        d.set_all(False)
        self.root.update_idletasks()
        self.assertFalse(d.export_btn.enabled)
        d.export_btn.invoke()
        self.assertEqual(got, [])
        d.set_all(True)
        self.assertTrue(d.export_btn.enabled)
        d.destroy()

    def test_row_click_toggles(self):
        d = ExportDialog(self.root, [tpl("t1")], lambda ids: None)
        d.checks["t1"].set_and_notify(False)
        self.assertFalse(d.vars["t1"].get())
        d.destroy()


if __name__ == "__main__":
    unittest.main()
