import struct
import time
import unittest

from chainalarm import tray


class TrayTest(unittest.TestCase):
    def test_tray_start_stop(self):
        t = tray.Tray(lambda: None, lambda: None, "Chain Alarm 테스트")
        t.start()
        deadline = time.monotonic() + 1
        while not t.hwnd and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(t.hwnd)
        t.set_tooltip("Chain Alarm - 다음 알람 07:30")
        t.balloon("Chain Alarm", "테스트 알림")
        t.stop()
        self.assertFalse(t.thread.is_alive())

    def test_icon_valid(self):
        data = tray.icon_path().read_bytes()
        self.assertEqual(data[:4], b"\x00\x00\x01\x00")
        self.assertEqual(struct.unpack_from("<H", data, 4)[0], 4)


if __name__ == "__main__":
    unittest.main()
