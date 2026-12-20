import tempfile
import unittest
from pathlib import Path

from chainalarm import errlog


class ErrlogTest(unittest.TestCase):
    def test_errlog_truncates(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(10):
                errlog.append(Path(d), f"line{i}", limit=100)
            p = Path(d) / "error.log"
            self.assertLessEqual(p.stat().st_size, 100)
            self.assertIn("line9", p.read_text(encoding="utf-8"))

    def test_errlog_ignores_unwritable_dir(self):
        errlog.append(Path("Z:/nonexistent/dir/for/test"), "x")  # 예외 없이 무시


if __name__ == "__main__":
    unittest.main()
