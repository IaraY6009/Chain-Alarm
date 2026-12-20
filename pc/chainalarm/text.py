"""입력 해석과 표시용 문자열(화면과 무관, 콘솔/GUI 공용)."""
from __future__ import annotations

import re
from datetime import datetime

from .model import MAX_OFFSET_SEC, Template

DAY_NAMES = "월화수목금토일"
# ---------- 입력 해석 ----------
def parse_duration(s: str) -> int:
    """'1h30m', '45m', '90s', '1:30:00', '2:30'(분:초), '1시간 5분', '10'(분) -> 초."""
    s = s.strip().lower().replace(" ", "")
    if not s:
        raise ValueError("시간을 입력하세요.")
    if ":" in s:
        parts = s.split(":")
        if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
            raise ValueError("시간 형식이 올바르지 않습니다.")
        nums = [int(p) for p in parts]
        total = nums[0] * 3600 + nums[1] * 60 + nums[2] if len(nums) == 3 else nums[0] * 60 + nums[1]
    elif s.isdigit():
        total = int(s) * 60
    else:
        units = {"h": 3600, "시간": 3600, "m": 60, "분": 60, "s": 1, "초": 1}
        tokens = re.findall(r"(\d+)(h|m|s|시간|분|초)", s)
        if not tokens or "".join(n + u for n, u in tokens) != s:
            raise ValueError("시간 형식이 올바르지 않습니다. 예: 30m, 1h30m, 90s, 1:30:00")
        total = sum(int(n) * units[u] for n, u in tokens)
    if total <= 0:
        raise ValueError("1초 이상이어야 합니다.")
    if total > MAX_OFFSET_SEC:
        raise ValueError("간격은 최대 7일(168시간)입니다.")
    return total


def parse_int(s: str) -> int:
    try:
        return int(s.strip())
    except ValueError:
        raise ValueError("숫자를 입력하세요.") from None


def parse_days(s: str) -> list[int]:
    s = s.strip().replace(" ", "")
    if s in ("", "매일"):
        return []
    if s == "평일":
        return [0, 1, 2, 3, 4]
    if s == "주말":
        return [5, 6]
    if all(c in DAY_NAMES for c in s):
        return sorted({DAY_NAMES.index(c) for c in s})
    try:
        days = sorted({int(x) for x in s.split(",") if x != ""})
    except ValueError:
        raise ValueError("요일 형식이 올바르지 않습니다. 예: 월수금, 평일, 0,2,4") from None
    if not days or any(d < 0 or d > 6 for d in days):
        raise ValueError("요일 번호는 0(월)~6(일)입니다.")
    return days


def format_duration(sec: int) -> str:
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    parts = [f"{h}시간" if h else "", f"{m}분" if m else "", f"{s}초" if s else ""]
    return " ".join(p for p in parts if p) or "0초"


def format_time(t: datetime) -> str:
    return f"{t.month}/{t.day}({DAY_NAMES[t.weekday()]}) {t:%H:%M:%S}"


def format_days(days: list[int]) -> str:
    if not days:
        return "매일"
    if list(days) == [0, 1, 2, 3, 4]:
        return "평일"
    if list(days) == [5, 6]:
        return "주말"
    return "".join(DAY_NAMES[d] for d in days)


def describe_start(t: Template) -> str:
    """목록에 보이는 시작 기준. 예: '평일 07:30', '매일 08:00 (1회)', '켠 순간부터'."""
    a = t.anchor
    if a is None:
        return "켠 순간부터"
    return f"{format_days(a.days)} {a.hour:02d}:{a.minute:02d}" + ("" if a.repeat else " (1회)")
