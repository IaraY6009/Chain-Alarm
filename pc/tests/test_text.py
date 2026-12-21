import unittest
from datetime import datetime, timedelta

from chainalarm.model import Anchor, Step, Template
from chainalarm.text import (ampm, describe_start, format_days, format_duration, format_snooze, format_when, parse_days,
                             parse_duration, parse_int, parse_snooze, remaining_text)


class HeaderTextTest(unittest.TestCase):
    def test_remaining_text(self):
        n = datetime(2026, 12, 21, 4, 18)
        self.assertEqual(remaining_text(n, datetime(2026, 12, 21, 7, 30)), "3시간 12분 후에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(seconds=40)), "1분 이내에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(minutes=12)), "12분 후에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(hours=3)), "3시간 후에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(days=1, hours=2, minutes=5)), "1일 2시간 후에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(days=2)), "2일 후에 알람")
        self.assertEqual(remaining_text(n, n + timedelta(minutes=11, seconds=30)), "12분 후에 알람")
        self.assertEqual(remaining_text(n, None), "켜진 알람이 없습니다")

    def test_format_when(self):
        self.assertEqual(format_when(datetime(2026, 12, 22, 7, 30)), "12월 22일 (화) 오전 7:30")
        self.assertEqual(format_when(datetime(2026, 12, 21, 0, 5)), "12월 21일 (월) 오전 12:05")

    def test_ampm(self):
        self.assertEqual(ampm(13, 5), ("오후", "1:05"))


class SnoozeTextTest(unittest.TestCase):
    def test_format_snooze(self):
        self.assertEqual([format_snooze(s) for s in (300, 90, 60, 1800, 75)],
                         ["5분", "1분 30초", "1분", "30분", "1분 15초"])

    def test_parse_snooze_rejects_non_ascii_digits(self):
        for m, s in (("²", ""), ("1", "٣"), ("５", "")):
            with self.assertRaises(ValueError) as cm:
                parse_snooze(m, s)
            self.assertEqual(str(cm.exception), "분과 초는 숫자로 입력해 주세요.")

    def test_parse_snooze(self):
        self.assertEqual(parse_snooze("1", "30"), 90)
        self.assertEqual(parse_snooze(" 5 ", ""), 300)
        for m, s, msg in (("a", "0", "숫자"), ("1", "60", "0~59"), ("0", "30", "1분~30분"), ("30", "1", "1분~30분"),
                          ("", "", "1분~30분"), ("-1", "0", "숫자")):
            with self.subTest(m=m, s=s), self.assertRaisesRegex(ValueError, msg):
                parse_snooze(m, s)


class ParseTest(unittest.TestCase):
    def test_parse_duration(self):
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("45m"), 2700)
        self.assertEqual(parse_duration("90s"), 90)
        self.assertEqual(parse_duration("1:30:00"), 5400)
        self.assertEqual(parse_duration("2:30"), 150)
        self.assertEqual(parse_duration("1시간 5분 3초"), 3903)
        self.assertEqual(parse_duration("10"), 600)  # 단위 없으면 분
        self.assertEqual(parse_duration("168h"), 7 * 86400)
        for bad in ("0m", "", "abc", "-5m", "169h", "99999999h"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_duration(bad)

    def test_parse_days(self):
        self.assertEqual(parse_days("월수금"), [0, 2, 4])
        self.assertEqual(parse_days("0,2,4"), [0, 2, 4])
        self.assertEqual(parse_days(""), [])
        self.assertEqual(parse_days("매일"), [])
        self.assertEqual(parse_days("평일"), [0, 1, 2, 3, 4])
        self.assertEqual(parse_days("주말"), [5, 6])
        with self.assertRaises(ValueError):
            parse_days("x")

    def test_format_duration(self):
        self.assertEqual(format_duration(5400), "1시간 30분")
        self.assertEqual(format_duration(90), "1분 30초")

    def test_parse_int(self):
        self.assertEqual(parse_int(" 12 "), 12)
        with self.assertRaises(ValueError) as cm:
            parse_int("abc")
        self.assertIn("숫자", str(cm.exception))

    def test_describe_start(self):
        def t(days, h, m, repeat=True, type_="static"):
            return Template("x", "x", type_, False, 300, Anchor(days, h, m, repeat), [])
        self.assertEqual(describe_start(t([0, 1, 2, 3, 4], 7, 30)), "평일 07:30")
        self.assertEqual(describe_start(t([], 8, 0, repeat=False)), "매일 08:00 (1회)")
        self.assertEqual(describe_start(t([0, 2, 4], 9, 5)), "월수금 09:05")
        self.assertEqual(describe_start(t([5, 6], 10, 0)), "주말 10:00")
        dyn = Template("d", "d", "dynamic_chain", False, 5, None, [Step("a", 60)])
        self.assertEqual(describe_start(dyn), "켠 순간부터")
        self.assertEqual(format_days([0, 1, 2, 3, 4]), "평일")


if __name__ == "__main__":
    unittest.main()
