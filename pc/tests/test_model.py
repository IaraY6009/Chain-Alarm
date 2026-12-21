import unittest

from chainalarm.model import Anchor, Step, Template, new_id


def make(type_, anchor=True, steps=None, snooze=300):
    return Template(
        id=new_id(), name="t", type=type_, enabled=True, snooze_sec=snooze,
        anchor=Anchor(days=[0, 2], hour=8, minute=0, repeat=True, label="a") if anchor else None,
        steps=steps if steps is not None else [],
    )


class ModelTest(unittest.TestCase):
    def test_roundtrip(self):
        for t in (
            make("static"),
            make("static_chain", steps=[Step("s1", 600, "x.wav"), Step("s2", 300, enabled=False)]),
            make("dynamic_chain", anchor=False, steps=[Step("s1", 60)]),
        ):
            self.assertEqual(Template.from_dict(t.to_dict()), t)

    def test_invalid_rejected(self):
        good = make("static_chain", steps=[Step("s", 60)]).to_dict()
        mutations = [
            lambda d: d.update(type="weird"),
            lambda d: d.update(snooze_sec=59),
            lambda d: d.update(snooze_sec=1801),
            lambda d: (d.pop("snooze_sec"), d.update(snooze_min=0)),
            lambda d: (d.pop("snooze_sec"), d.update(snooze_min=31)),
            lambda d: d["anchor"].update(hour=24),
            lambda d: d["anchor"].update(days=[7]),
            lambda d: d.update(type="dynamic_chain", anchor=None, steps=[]),
            lambda d: d.update(anchor=None),
            lambda d: d["steps"][0].update(offset_sec=-1),
            lambda d: d["steps"][0].update(offset_sec=7 * 86400 + 1),
            lambda d: d["steps"][0].update(offset_sec=10 ** 12),
            lambda d: d["anchor"].update(repeat="false"),
            lambda d: d.update(enabled="true"),
            lambda d: d["steps"][0].update(enabled=1),
            lambda d: d.update(name=123),
        ]
        for i, m in enumerate(mutations):
            d = Template.from_dict(good).to_dict()
            m(d)
            with self.subTest(i=i), self.assertRaises(ValueError):
                Template.from_dict(d)

    def test_null_optional_fields_use_defaults(self):
        d = make("static_chain", steps=[Step("s", 60)]).to_dict()
        d.update(name=None, enabled=None, snooze_min=None)
        d["anchor"].update(days=None, repeat=None, label=None)
        d["steps"][0].update(label=None, enabled=None)
        t = Template.from_dict(d)
        self.assertEqual((t.name, t.enabled, t.snooze_sec), ("이름 없음", False, 300))
        self.assertEqual((t.anchor.days, t.anchor.repeat, t.anchor.label), ([], True, ""))
        self.assertEqual((t.steps[0].label, t.steps[0].enabled), ("", True))

    def test_snooze_sec_written_with_min(self):
        d = Template("a", "n", "static", False, 90, Anchor([], 7, 0, True)).to_dict()
        self.assertEqual((d["snooze_sec"], d["snooze_min"]), (90, 1))
        d = Template("a", "n", "static", False, 1800, Anchor([], 7, 0, True)).to_dict()
        self.assertEqual((d["snooze_sec"], d["snooze_min"]), (1800, 30))

    def test_snooze_reads_old_min_only(self):
        d = {"type": "static", "anchor": {"hour": 7, "minute": 0}, "snooze_min": 7}
        self.assertEqual(Template.from_dict(d).snooze_sec, 420)

    def test_snooze_sec_wins_over_min(self):
        d = {"type": "static", "anchor": {"hour": 7, "minute": 0}, "snooze_min": 7, "snooze_sec": 95}
        self.assertEqual(Template.from_dict(d).snooze_sec, 95)

    def test_snooze_default_300(self):
        self.assertEqual(Template.from_dict({"type": "static", "anchor": {"hour": 7, "minute": 0}}).snooze_sec, 300)

    def test_snooze_sec_range(self):
        for bad in (59, 1801, 90.0, "90", True):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "1분~30분"):
                Template.from_dict({"type": "static", "anchor": {"hour": 7, "minute": 0}, "snooze_sec": bad})

    def test_alarms_cumulative(self):
        t = make("static_chain", steps=[Step("s1", 600), Step("s2", 300)])
        self.assertEqual([a[0] for a in t.alarms()], [0, 600, 900])

    def test_dynamic_alarms(self):
        t = make("dynamic_chain", anchor=False, steps=[Step("s1", 60), Step("s2", 120)])
        self.assertEqual([a[0] for a in t.alarms()], [60, 180])


if __name__ == "__main__":
    unittest.main()
