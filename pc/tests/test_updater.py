import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from chainalarm import updater
from chainalarm.updater import Release, apply, check, cleanup_old, parse_version

URL = "https://example.invalid/ChainAlarm.exe"


EXE = b"MZ" + b"x" * 98


def api(tag, assets=("ChainAlarm.exe",)):
    body = {"tag_name": tag, "assets": [{"name": n, "browser_download_url": URL, "size": len(EXE)} for n in assets]}
    return lambda url: json.dumps(body).encode()


class UpdaterTest(unittest.TestCase):
    def test_parse_version(self):
        self.assertEqual(parse_version("v1.2.3"), (1, 2, 3))
        self.assertEqual(parse_version("1.10.0"), (1, 10, 0))

    def test_newer_release_found(self):
        self.assertEqual(check("1.0.0", api("v1.0.1")), Release("1.0.1", URL, len(EXE)))
        self.assertEqual(check("1.9.0", api("v1.10.0")), Release("1.10.0", URL, len(EXE)))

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
                apply(Release("2.0.0", URL, len(EXE)), exe, fetch=lambda url: EXE)
            self.assertEqual(exe.read_bytes(), EXE)
            self.assertEqual((Path(d) / "ChainAlarm.exe.old").read_bytes(), b"old")
            popen.assert_called_once()
            self.assertEqual(popen.call_args.args[0], [str(exe)])
            # 새 exe가 옛 프로세스의 압축 해제 폴더를 재사용하지 않도록 PyInstaller 환경을 초기화
            self.assertEqual(popen.call_args.kwargs["env"].get("PYINSTALLER_RESET_ENVIRONMENT"), "1")
            cleanup_old(exe)
            self.assertFalse((Path(d) / "ChainAlarm.exe.old").exists())

    def test_digest_is_read_and_verified(self):
        import hashlib
        good = hashlib.sha256(EXE).hexdigest()
        body = {"tag_name": "v2.0.0", "assets": [{"name": "ChainAlarm.exe", "browser_download_url": URL,
                                                  "size": len(EXE), "digest": "sha256:" + good}]}
        rel = check("1.0.0", lambda url: json.dumps(body).encode())
        self.assertEqual(rel.sha256, good)
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            exe.write_bytes(b"old")
            bad = Release("2.0.0", URL, len(EXE), "0" * 64)
            with mock.patch.object(updater.subprocess, "Popen") as popen, self.assertRaises(RuntimeError):
                apply(bad, exe, fetch=lambda url: EXE)
            self.assertEqual(exe.read_bytes(), b"old")
            popen.assert_not_called()

    def test_before_swap_runs_after_download_before_replace(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            exe.write_bytes(b"old")
            order = []
            with mock.patch.object(updater.subprocess, "Popen"):
                apply(Release("2.0.0", URL, len(EXE)), exe,
                      fetch=lambda url: order.append("fetch") or EXE,
                      before_swap=lambda: order.append("swap:" + exe.read_bytes().decode()))
            self.assertEqual(order, ["fetch", "swap:old"])

    def test_apply_empty_download_keeps_old(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "ChainAlarm.exe"
            exe.write_bytes(b"old")
            with self.assertRaises(RuntimeError):
                apply(Release("2.0.0", URL, 0), exe, fetch=lambda url: b"")
            self.assertEqual(exe.read_bytes(), b"old")

    def test_apply_rejects_non_exe_and_size_mismatch(self):
        for data, size in ((b"<html>error</html>", 0), (EXE[:50], len(EXE))):
            with tempfile.TemporaryDirectory() as d:
                exe = Path(d) / "ChainAlarm.exe"
                exe.write_bytes(b"old")
                with mock.patch.object(updater.subprocess, "Popen") as popen, self.assertRaises(RuntimeError):
                    apply(Release("2.0.0", URL, size), exe, fetch=lambda url, data=data: data)
                self.assertEqual(exe.read_bytes(), b"old")
                popen.assert_not_called()
                self.assertFalse((Path(d) / "ChainAlarm.exe.new").exists())


if __name__ == "__main__":
    unittest.main()
