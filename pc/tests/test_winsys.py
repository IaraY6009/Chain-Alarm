import os
import tempfile
import threading
import time
import unittest
import uuid
import winreg
from pathlib import Path

from chainalarm import settings, winsys

TEST_KEY = r"Software\ChainAlarmTest\Run"


class AutostartTest(unittest.TestCase):
    def tearDown(self):
        for k in (TEST_KEY, r"Software\ChainAlarmTest"):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, k)
            except OSError:
                pass

    def _value(self):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, TEST_KEY) as k:
            return winreg.QueryValueEx(k, winsys.VALUE)[0]

    def test_run_value_quotes_path(self):
        p = Path(r"C:\Users\홍길동\바탕 화면\ChainAlarm.exe")
        self.assertEqual(winsys.run_value(p), '"C:\\Users\\홍길동\\바탕 화면\\ChainAlarm.exe" --tray')

    def test_autostart_on_off_refresh(self):
        a, b = Path(r"C:\a\ChainAlarm.exe"), Path(r"D:\새 폴더\ChainAlarm.exe")
        self.assertFalse(winsys.autostart_enabled(TEST_KEY))
        winsys.set_autostart(True, a, TEST_KEY)
        self.assertTrue(winsys.autostart_enabled(TEST_KEY))
        self.assertEqual(self._value(), winsys.run_value(a))
        winsys.refresh_autostart(b, TEST_KEY)
        self.assertEqual(self._value(), winsys.run_value(b))
        winsys.set_autostart(False, b, TEST_KEY)
        self.assertFalse(winsys.autostart_enabled(TEST_KEY))
        winsys.set_autostart(False, b, TEST_KEY)  # 이미 꺼져 있어도 오류 없음
        winsys.refresh_autostart(a, TEST_KEY)
        self.assertFalse(winsys.autostart_enabled(TEST_KEY))


class ShowSignalTest(unittest.TestCase):
    def test_show_signal(self):
        name = "Local\\ChainAlarmTest." + uuid.uuid4().hex
        got = threading.Event()
        stop = winsys.listen_show(got.set, name)
        try:
            self.assertTrue(winsys.signal_show(name))
            self.assertTrue(got.wait(1))
        finally:
            stop()
        self.assertFalse(winsys.signal_show("Local\\ChainAlarmTest.none." + uuid.uuid4().hex))


class OldExitTest(unittest.TestCase):
    def test_wait_for_old_exit(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            old = Path(str(exe) + ".old")
            self.assertTrue(winsys.wait_for_old_exit(exe, 0.5))  # 없으면 바로 True
            f = open(old, "wb")
            try:
                t0 = time.monotonic()
                self.assertFalse(winsys.wait_for_old_exit(exe, 0.5))
                self.assertGreaterEqual(time.monotonic() - t0, 0.4)
            finally:
                f.close()
            self.assertTrue(winsys.wait_for_old_exit(exe, 0.5))
            self.assertFalse(old.exists())


class SettingsTest(unittest.TestCase):
    def test_settings_roundtrip_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(settings.load(Path(d)), {})
            settings.save(Path(d), {"autostart_initialized": True})
            self.assertEqual(settings.load(Path(d)), {"autostart_initialized": True})
            (Path(d) / "settings.json").write_text("{깨짐", encoding="utf-8")
            self.assertEqual(settings.load(Path(d)), {})


if __name__ == "__main__":
    unittest.main()
