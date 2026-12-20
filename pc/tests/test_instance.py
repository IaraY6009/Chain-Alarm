import tempfile
import unittest
from pathlib import Path

from chainalarm.instance import SingleInstance


class InstanceTest(unittest.TestCase):
    def test_second_instance_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            a = SingleInstance(Path(d))
            self.assertTrue(a.acquire(wait_sec=0))
            b = SingleInstance(Path(d))
            self.assertFalse(b.acquire(wait_sec=0))
            a.release()
            self.assertTrue(b.acquire(wait_sec=0))
            b.release()
