import json
import tempfile
import unittest
from pathlib import Path

from chainalarm.model import Anchor, Step, Template, new_id
from chainalarm.store import Store


def sample(name="t"):
    return Template(id=new_id(), name=name, type="static_chain", enabled=True, snooze_sec=300,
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
        self.assertEqual(s.state, {"bases": {}, "snoozes": [], "last_seen": None, "log": [], "pending": []})

    def test_corrupt_data_is_backed_up(self):
        (self.dir / "data.json").write_text("{", encoding="utf-8")
        s = Store(self.dir)
        s.load()
        self.assertEqual(s.templates, [])
        self.assertEqual(len(list(self.dir.glob("data.json.*.bak"))), 1)
        self.assertEqual(len(s.recovered), 1)  # UI가 사용자에게 알릴 수 있도록 기록

    def test_backup_falls_back_to_copy_when_rename_fails(self):
        (self.dir / "data.json").write_text("{", encoding="utf-8")
        from unittest import mock
        import chainalarm.store as st
        with mock.patch.object(st.os, "replace", side_effect=OSError("locked")):
            s = Store(self.dir)
            s.load()
        self.assertEqual(len(list(self.dir.glob("data.json.*.bak"))), 1)
        self.assertEqual(len(s.recovered), 1)

    def test_pending_survives_reload(self):
        s = Store(self.dir)
        s.load()
        s.state["pending"].append({"template_id": "x", "index": 0, "when": 1.0})
        s.save(data=False)
        s2 = Store(self.dir)
        s2.load()
        self.assertEqual(s2.state["pending"], [{"template_id": "x", "index": 0, "when": 1.0}])

    def test_read_error_is_not_treated_as_corruption(self):
        s = Store(self.dir)
        s.load()
        s.add(sample())
        s.save()
        from unittest import mock
        from chainalarm.store import StoreReadError
        with mock.patch("pathlib.Path.read_bytes", side_effect=PermissionError("locked")), \
                mock.patch("time.sleep"):
            with self.assertRaises(StoreReadError):
                Store(self.dir).load()
        s2 = Store(self.dir)
        s2.load()
        self.assertEqual(len(s2.templates), 1)

    def test_failed_backup_blocks_data_overwrite(self):
        (self.dir / "data.json").write_text("{", encoding="utf-8")
        from unittest import mock
        import chainalarm.store as st
        with mock.patch.object(st.os, "replace", side_effect=OSError("locked")), \
                mock.patch.object(st.shutil, "copyfile", side_effect=OSError("locked")):
            s = Store(self.dir)
            s.load()
        self.assertEqual(s.recovered, [])
        self.assertTrue(s.data_readonly)
        s.save()
        self.assertEqual((self.dir / "data.json").read_text(encoding="utf-8"), "{")

    def test_non_utf8_file_is_treated_as_corruption(self):
        d = Path(self._tmp.name) if hasattr(self, "_tmp") else None
        tmpdir = tempfile.mkdtemp()
        (Path(tmpdir) / "data.json").write_bytes("{\"schema\":1,\"templates\":[{\"name\":\"알람\"}]}".encode("cp949"))
        s = Store(Path(tmpdir))
        s.load()  # 예외 없이 복구되어야 한다
        self.assertEqual(s.templates, [])
        self.assertEqual(len(s.recovered), 1)

    def test_import_accepts_utf8_bom(self):
        s = Store(self.dir)
        s.load()
        p = self.dir / "bom.json"
        p.write_text(json.dumps({"schema": 1, "templates": [sample().to_dict()]}), encoding="utf-8-sig")
        self.assertEqual(s.import_json(p), 1)

    def test_import_rejects_newer_schema(self):
        s = Store(self.dir)
        s.load()
        p = self.dir / "new.json"
        p.write_text(json.dumps({"schema": 2, "templates": []}), encoding="utf-8")
        with self.assertRaises(ValueError):
            s.import_json(p)

    def test_import_deeply_nested_is_value_error(self):
        s = Store(self.dir)
        s.load()
        p = self.dir / "deep.json"
        p.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        with self.assertRaises(ValueError):
            s.import_json(p)

    def test_second_corruption_keeps_first_backup(self):
        for content in ("{", "["):
            (self.dir / "data.json").write_text(content, encoding="utf-8")
            Store(self.dir).load()
            import time; time.sleep(0.01)
        self.assertEqual(len(list(self.dir.glob("data.json.*.bak"))), 2)

    def test_state_with_wrong_inner_types_is_reset(self):
        bad = {"bases": {"x": "abc"}, "snoozes": [1], "last_seen": None, "log": []}
        (self.dir / "state.json").write_text(json.dumps(bad), encoding="utf-8")
        s = Store(self.dir)
        s.load()
        self.assertEqual(s.state, {"bases": {}, "snoozes": [], "last_seen": None, "log": [], "pending": []})
        self.assertEqual(len(list(self.dir.glob("state.json.*.bak"))), 1)

    def test_valid_state_is_kept(self):
        good = {"bases": {"x": 1.5}, "snoozes": [{"template_id": "x", "index": 0, "due": 2.0}],
                "last_seen": 3.0, "log": [], "pending": []}
        (self.dir / "state.json").write_text(json.dumps(good), encoding="utf-8")
        s = Store(self.dir)
        s.load()
        self.assertEqual(s.state, good)
        self.assertEqual(s.recovered, [])

    def test_save_state_only_does_not_touch_data(self):
        s = Store(self.dir)
        s.load()
        s.add(sample())
        s.save()
        (self.dir / "data.json").unlink()
        s.save(data=False)
        self.assertFalse((self.dir / "data.json").exists())
        self.assertTrue((self.dir / "state.json").exists())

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

    def test_export_selected_ids_only(self):
        s = Store(self.dir)
        s.load()
        a, b, c = sample("a"), sample("b"), sample("c")
        for t in (a, b, c):
            s.add(t)
        p = self.dir / "out.json"
        s.export_json(p, [c.id, a.id])
        doc = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual([t["id"] for t in doc["templates"]], [a.id, c.id])  # 목록 순서 유지
        s.export_json(p)
        self.assertEqual(len(json.loads(p.read_text(encoding="utf-8"))["templates"]), 3)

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
