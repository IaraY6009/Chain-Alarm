"""시간 계산 (순수 함수). 모든 datetime은 naive 로컬 시각."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .model import Anchor, Template


@dataclass(frozen=True)
class Ring:
    when: datetime
    template_id: str
    index: int


def anchor_occurrences(a: Anchor, start: datetime, end: datetime) -> list[datetime]:
    """[start, end] 구간의 기준 시각 발생 목록."""
    out: list[datetime] = []
    day = start.date()
    while day <= end.date():
        if not a.days or day.weekday() in a.days:
            t = datetime(day.year, day.month, day.day, a.hour, a.minute)
            if start <= t <= end:
                out.append(t)
        day += timedelta(days=1)
    return out


def first_occurrence_after(a: Anchor, t: datetime) -> datetime:
    """t보다 엄격히 뒤의 첫 발생."""
    occ = anchor_occurrences(a, t + timedelta(seconds=1), t + timedelta(days=8))
    return occ[0]


def chain_length(t: Template) -> int:
    alarms = t.alarms()
    return alarms[-1][0] if alarms else 0


def chain_end(t: Template, base: datetime) -> datetime:
    return base + timedelta(seconds=chain_length(t))


def uses_base(t: Template) -> bool:
    """동적 체인/1회 알람은 state의 base로 시작 시각을 정한다."""
    return t.type == "dynamic_chain" or (t.anchor is not None and not t.anchor.repeat)


def rings_between(t: Template, base: datetime | None, start: datetime, end: datetime) -> list[Ring]:
    """start < when <= end 인 활성 알람 목록(시간순)."""
    if not t.enabled:
        return []
    if uses_base(t):
        bases = [base] if base is not None else []
    else:
        bases = anchor_occurrences(t.anchor, start - timedelta(seconds=chain_length(t)), end)
        if base is not None:  # 반복 알람: 켠 시각 이전에 시작된 회차는 울리지 않는다
            bases = [b for b in bases if b >= base]
    rings = []
    alarms = t.alarms()
    for b in bases:
        for idx, (off, _label, _sound, enabled) in enumerate(alarms):
            when = b + timedelta(seconds=off)
            if enabled and start < when <= end:
                rings.append(Ring(when, t.id, idx))
    rings.sort(key=lambda r: (r.when, r.index))
    return rings
