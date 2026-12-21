import unittest
from datetime import datetime as D

from chainalarm.model import Anchor, Step, Template
from chainalarm.schedule import Ring, anchor_occurrences, chain_end, first_occurrence_after, rings_between


def tpl(type_, anchor=None, steps=()):
    return Template(id="T", name="t", type=type_, enabled=True, snooze_sec=300,
                    anchor=anchor, steps=list(steps))


class ScheduleTest(unittest.TestCase):
    def test_weekday_filter(self):
        a = Anchor(days=[0, 2], hour=8, minute=0, repeat=True)
        self.assertEqual(anchor_occurrences(a, D(2026, 12, 21), D(2026, 12, 27)),
                         [D(2026, 12, 21, 8), D(2026, 12, 23, 8)])

    def test_empty_days_means_daily(self):
        a = Anchor(days=[], hour=8, minute=0, repeat=True)
        self.assertEqual(len(anchor_occurrences(a, D(2026, 12, 21), D(2026, 12, 27, 23))), 7)

    def test_chain_crosses_midnight(self):
        t = tpl("static_chain", Anchor([], 23, 50, True), [Step("s", 1800)])
        rings = rings_between(t, None, D(2026, 12, 20, 23, 55), D(2026, 12, 21, 1))
        self.assertEqual(rings, [Ring(D(2026, 12, 21, 0, 20), "T", 1)])

    def test_rings_from_anchor_before_window(self):
        t = tpl("static_chain", Anchor([], 8, 0, True), [Step("a", 3600), Step("b", 3600)])
        rings = rings_between(t, None, D(2026, 12, 21, 8, 30), D(2026, 12, 21, 10))
        self.assertEqual([(r.when, r.index) for r in rings],
                         [(D(2026, 12, 21, 9), 1), (D(2026, 12, 21, 10), 2)])

    def test_disabled_step_skipped_but_counts_time(self):
        t = tpl("static_chain", Anchor([], 8, 0, True),
                [Step("a", 600), Step("b", 600, enabled=False), Step("c", 600)])
        rings = rings_between(t, None, D(2026, 12, 21, 7), D(2026, 12, 21, 9))
        self.assertEqual([(r.when.minute, r.index) for r in rings], [(0, 0), (10, 1), (30, 3)])

    def test_dynamic_uses_base(self):
        t = tpl("dynamic_chain", None, [Step("a", 60), Step("b", 60)])
        base = D(2026, 12, 21, 10)
        rings = rings_between(t, base, base, D(2026, 12, 21, 11))
        self.assertEqual([r.when for r in rings], [D(2026, 12, 21, 10, 1), D(2026, 12, 21, 10, 2)])
        self.assertEqual(rings_between(t, None, base, D(2026, 12, 21, 11)), [])
        self.assertEqual(chain_end(t, base), D(2026, 12, 21, 10, 2))

    def test_one_shot_anchor_uses_base(self):
        t = tpl("static", Anchor([], 8, 0, False))
        base = D(2026, 12, 21, 8)
        self.assertEqual(len(rings_between(t, base, D(2026, 12, 20), D(2026, 12, 23))), 1)

    def test_disabled_template_has_no_rings(self):
        t = tpl("static", Anchor([], 8, 0, True))
        t.enabled = False
        self.assertEqual(rings_between(t, None, D(2026, 12, 20), D(2026, 12, 23)), [])

    def test_first_occurrence_after(self):
        a = Anchor(days=[0], hour=8, minute=0, repeat=False)
        self.assertEqual(first_occurrence_after(a, D(2026, 12, 21, 8)), D(2026, 12, 28, 8))
        self.assertEqual(first_occurrence_after(a, D(2026, 12, 20, 9)), D(2026, 12, 21, 8))


if __name__ == "__main__":
    unittest.main()
