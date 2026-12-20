import json
import tempfile
import unittest
from pathlib import Path

from chainalarm.model import Anchor, Step, Template, new_id
from chainalarm.store import Store


def sample(name="t"):
    return Template(id=new_id(), name=name, type="static_chain", enabled=True, snooze_min=5,
                    anchor=Anchor([], 8, 0, True), steps=[Step("s", 60)])


class StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_load_roundtrip(self):
        s = Store(self.dir)
        s.load()
        t = sample()
        s.add(t)
        s.state["bases"][t.id] = 123.0
        s.save()
        s2 = Store(self.dir)
        s2.load()
        self.assertEqual(s2.templates, [t])
        self.assertEqual(s2.state["bases"], {t.id: 123.0})

    def test_missing_files_start_empty(self):
        s = Store(self.dir)
        s.load()
        self.assertEqual(s.templates, [])
        self.assertEqual(s.state, {"bases": {}, "snoozes": [], "last_seen": None, "log": []})

    def test_corrupt_data_is_backed_up(self):
        (self.dir / "data.json").write_text("{", encoding="utf-8")
        s = Store(self.dir)
        s.load()
        self.assertEqual(s.templates, [])
        self.assertTrue((self.dir / "data.json.bak").exists())

    def test_remove_clears_state(self):
        s = Store(self.dir)
        s.load()
        t = sample()
        s.add(t)
        s.state["bases"][t.id] = 1.0
        s.state["snoozes"].append({"template_id": t.id, "index": 0, "due": 1.0})
        s.remove(t.id)
        self.assertIsNone(s.get(t.id))
        self.assertEqual(s.state["bases"], {})
        self.assertEqual(s.state["snoozes"], [])

    def test_export_import_adds_with_new_ids(self):
        s = Store(self.dir)
        s.load()
        s.add(sample("a"))
        s.add(sample("b"))
        out = self.dir / "export.json"
        s.export_json(out)
        self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["schema"], 1)
        self.assertEqual(s.import_json(out), 2)
        self.assertEqual(len(s.templates), 4)
        self.assertEqual(len({t.id for t in s.templates}), 4)

    def test_import_invalid_adds_nothing(self):
        s = Store(self.dir)
        s.load()
        bad = {"schema": 1, "templates": [sample().to_dict(), sample().to_dict(),
                                          {"type": "weird"}]}
        p = self.dir / "bad.json"
        p.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ValueError):
            s.import_json(p)
        self.assertEqual(s.templates, [])

    def test_log_capped_at_200(self):
        s = Store(self.dir)
        s.load()
        for i in range(250):
            s.add_log("x", 0, "done", float(i))
        self.assertEqual(len(s.state["log"]), 200)
        self.assertEqual(s.state["log"][-1]["at"], 249.0)


if __name__ == "__main__":
    unittest.main()
