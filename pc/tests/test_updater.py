import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chainalarm import updater
from chainalarm.updater import Release, apply, check, cleanup_old, parse_version

URL = "https://example.invalid/ChainAlarm.exe"


def api(tag, assets=("ChainAlarm.exe",)):
    body = {"tag_name": tag, "assets": [{"name": n, "browser_download_url": URL} for n in assets]}
    return lambda url: json.dumps(body).encode()


class UpdaterTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("1.10.0"), (1, 10, 0))

    def test_newer_release_found(self):
        self.assertEqual(check("1.0.0", api("v1.0.1")), Release("1.0.1", URL))
        self.assertEqual(check("1.9.0", api("v1.10.0")), Release("1.10.0", URL))

    def test_same_or_older_none(self):
        self.assertIsNone(check("1.0.0", api("v1.0.0")))
        self.assertIsNone(check("1.2.0", api("v1.1.9")))

    def test_missing_asset_none(self):
        self.assertIsNone(check("1.0.0", api("v2.0.0", assets=("ChainAlarm.apk",))))

    def test_check_network_error_returns_none(self):
        def boom(url):
            raise OSError("offline")
        self.assertIsNone(check("1.0.0", boom))
        self.assertIsNone(check("1.0.0", lambda url: b"not json"))

    def test_apply_swaps_files(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            exe.write_bytes(b"old")
            with mock.patch.object(updater.subprocess, "Popen") as popen:
                apply(Release("2.0.0", URL), exe, fetch=lambda url: b"new")
            self.assertEqual(exe.read_bytes(), b"new")
            self.assertEqual((Path(d) / "ChainAlarm.exe.old").read_bytes(), b"old")
            popen.assert_called_once()
            self.assertEqual(popen.call_args.args[0], [str(exe)])
            # 새 exe가 옛 프로세스의 압축 해제 폴더를 재사용하지 않도록 PyInstaller 환경을 초기화
            self.assertEqual(popen.call_args.kwargs["env"].get("PYINSTALLER_RESET_ENVIRONMENT"), "1")
            cleanup_old(exe)
            self.assertFalse((Path(d) / "ChainAlarm.exe.old").exists())

    def test_apply_empty_download_keeps_old(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            exe.write_bytes(b"old")
            with self.assertRaises(RuntimeError):
                apply(Release("2.0.0", URL), exe, fetch=lambda url: b"")
            self.assertEqual(exe.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
