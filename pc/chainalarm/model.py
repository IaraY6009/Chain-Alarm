"""템플릿/알람 데이터 모델 (JSON schema 1)."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

TYPES = ("static", "static_chain", "dynamic_chain")
MAX_OFFSET_SEC = 7 * 86400  # 체인 간격 상한 7일
TYPE_NAMES = {"static": "일반 알람", "static_chain": "정적 체인", "dynamic_chain": "동적 체인"}
SNOOZE_MIN_SEC, SNOOZE_MAX_SEC = 60, 1800  # 미루기 1분~30분
SNOOZE_ERROR = "미루기 시간은 1분~30분 사이여야 합니다."


def new_id() -> str:
    return uuid.uuid4().hex


def _req(cond: bool, msg: str) -> None:
    if not cond:
        raise ValueError(msg)


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _bool(d: dict, key: str, default: bool) -> bool:
    v = d.get(key)
    if v is None:  # 없거나 null이면 기본값 (Android와 동일)
        return default
    _req(isinstance(v, bool), f"'{key}' 값은 true/false여야 합니다.")
    return v


def _str(d: dict, key: str, default: str = "") -> str:
    v = d.get(key)
    if v is None:
        return default
    _req(isinstance(v, str), f"'{key}' 형식이 올바르지 않습니다.")
    return v


@dataclass
class Anchor:
    days: list[int]
    hour: int
    minute: int
    repeat: bool
    label: str = ""
    sound: str | None = None

    def to_dict(self) -> dict:
        return {"days": list(self.days), "hour": self.hour, "minute": self.minute,
                "repeat": self.repeat, "label": self.label, "sound": self.sound}

    @classmethod
    def from_dict(cls, d: dict) -> "Anchor":
        _req(isinstance(d, dict), "anchor 형식이 올바르지 않습니다.")
        days = d.get("days")
        days = [] if days is None else days
        _req(isinstance(days, list) and all(_is_int(x) and 0 <= x <= 6 for x in days),
             "요일은 0(월)~6(일) 사이여야 합니다.")
        h, m = d.get("hour"), d.get("minute")
        _req(_is_int(h) and 0 <= h <= 23, "시(hour)는 0~23 사이여야 합니다.")
        _req(_is_int(m) and 0 <= m <= 59, "분(minute)은 0~59 사이여야 합니다.")
        sound = d.get("sound")
        _req(sound is None or isinstance(sound, str), "알람음 형식이 올바르지 않습니다.")
        return cls(days=sorted(set(days)), hour=h, minute=m, repeat=_bool(d, "repeat", True),
                   label=_str(d, "label"), sound=sound)


@dataclass
class Step:
    label: str
    offset_sec: int
    sound: str | None = None
    enabled: bool = True

    def to_dict(self) -> dict:
        return {"label": self.label, "offset_sec": self.offset_sec,
                "sound": self.sound, "enabled": self.enabled}

    @classmethod
    def from_dict(cls, d: dict) -> "Step":
        _req(isinstance(d, dict), "step 형식이 올바르지 않습니다.")
        off = d.get("offset_sec")
        _req(_is_int(off) and 0 < off <= MAX_OFFSET_SEC, "체인 간격은 1초 이상 7일 이하여야 합니다.")
        sound = d.get("sound")
        _req(sound is None or isinstance(sound, str), "알람음 형식이 올바르지 않습니다.")
        return cls(label=_str(d, "label"), offset_sec=off, sound=sound,
                   enabled=_bool(d, "enabled", True))


@dataclass
class Template:
    id: str
    name: str
    type: str
    enabled: bool
    snooze_sec: int
    anchor: Anchor | None
    steps: list[Step] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "type": self.type, "enabled": self.enabled,
                "snooze_sec": self.snooze_sec,
                "snooze_min": max(1, min(30, self.snooze_sec // 60)),  # 이전 버전 호환용
                "anchor": self.anchor.to_dict() if self.anchor else None,
                "steps": [s.to_dict() for s in self.steps]}

    @classmethod
    def from_dict(cls, d: dict) -> "Template":
        _req(isinstance(d, dict), "템플릿 형식이 올바르지 않습니다.")
        t = d.get("type")
        _req(t in TYPES, f"알 수 없는 템플릿 종류입니다: {t}")
        if d.get("snooze_sec") is not None:
            sn = d["snooze_sec"]
            _req(_is_int(sn) and SNOOZE_MIN_SEC <= sn <= SNOOZE_MAX_SEC, SNOOZE_ERROR)
        else:
            m = d.get("snooze_min")
            m = 5 if m is None else m
            _req(_is_int(m) and 1 <= m <= 30, SNOOZE_ERROR)
            sn = m * 60
        anchor = Anchor.from_dict(d["anchor"]) if d.get("anchor") is not None else None
        steps_raw = d.get("steps")
        steps_raw = [] if steps_raw is None else steps_raw
        _req(isinstance(steps_raw, list), "steps 형식이 올바르지 않습니다.")
        steps = [Step.from_dict(s) for s in steps_raw]
        if t == "dynamic_chain":
            _req(bool(steps), "동적 체인에는 알람이 1개 이상 필요합니다.")
            anchor = None
        else:
            _req(anchor is not None, "기준 시각(anchor)이 필요합니다.")
        if t == "static":
            steps = []
        tid = d.get("id") or new_id()
        _req(isinstance(tid, str), "id 형식이 올바르지 않습니다.")
        return cls(id=tid, name=_str(d, "name") or "이름 없음", type=t,
                   enabled=_bool(d, "enabled", False), snooze_sec=sn, anchor=anchor, steps=steps)

    def alarms(self) -> list[tuple[int, str, str | None, bool]]:
        """(기준 시각부터 누적 초, 라벨, 알람음, 활성 여부) 목록. 인덱스 = 알람 인덱스."""
        out: list[tuple[int, str, str | None, bool]] = []
        if self.anchor is not None:
            out.append((0, self.anchor.label or self.name, self.anchor.sound, True))
        total = 0
        for s in self.steps:
            total += s.offset_sec
            out.append((total, s.label or f"{len(out) + 1}번째 알람", s.sound, s.enabled))
        return out
