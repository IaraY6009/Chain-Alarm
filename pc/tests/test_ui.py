import unittest

from chainalarm.ui import format_duration, parse_days, parse_duration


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


if __name__ == "__main__":
    unittest.main()
