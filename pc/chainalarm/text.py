"""입력 해석과 표시용 문자열(화면과 무관, 콘솔/GUI 공용)."""
from __future__ import annotations

import math
import re
from datetime import datetime

from .model import MAX_OFFSET_SEC, SNOOZE_ERROR, SNOOZE_MAX_SEC, SNOOZE_MIN_SEC, Template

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


def format_snooze(sec: int) -> str:
    """미루기 시간 표시: '5분', '1분 30초'."""
    m, s = divmod(sec, 60)
    return f"{m}분" + (f" {s}초" if s else "")


def parse_snooze(min_text: str, sec_text: str) -> int:
    """분·초 입력 칸 -> 초. 빈 칸은 0."""
    vals = []
    for t in (min_text, sec_text):
        t = (t or "").strip()
        if t and not (t.isascii() and t.isdigit()):
            raise ValueError("분과 초는 숫자로 입력해 주세요.")
        vals.append(int(t) if t else 0)
    m, s = vals
    if s > 59:
        raise ValueError("초는 0~59 사이여야 합니다.")
    total = m * 60 + s
    if not SNOOZE_MIN_SEC <= total <= SNOOZE_MAX_SEC:
        raise ValueError(SNOOZE_ERROR)
    return total


def ampm(hour: int, minute: int) -> tuple[str, str]:
    """(오전/오후, '7:30'). 0시는 오전 12시, 12시는 오후 12시."""
    h = hour % 12 or 12
    return ("오전" if hour < 12 else "오후"), f"{h}:{minute:02d}"


def format_when(t: datetime) -> str:
    """'12월 22일 (화) 오전 7:30'."""
    a, hm = ampm(t.hour, t.minute)
    return f"{t.month}월 {t.day}일 ({DAY_NAMES[t.weekday()]}) {a} {hm}"


def remaining_text(now: datetime, when: datetime | None) -> str:
    """머리말 문구: '3시간 12분 후에 알람'. 분은 올림, 1일 이상이면 분은 뺀다."""
    if when is None:
        return "켜진 알람이 없습니다"
    sec = (when - now).total_seconds()
    if sec < 60:
        return "1분 이내에 알람"
    total = math.ceil(sec / 60)
    d, rem = divmod(total, 1440)
    h, m = divmod(rem, 60)
    if d:
        parts = [f"{d}일", f"{h}시간" if h else ""]
    else:
        parts = [f"{h}시간" if h else "", f"{m}분" if m else ""]
    return " ".join(x for x in parts if x) + " 후에 알람"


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
