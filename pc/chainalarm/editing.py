"""편집 창의 입력값(Draft) <-> 템플릿 변환과 저장 규칙(화면과 무관)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .engine import Engine
from .model import Anchor, Step, Template, new_id
from .store import Store
from .text import format_duration, parse_duration


@dataclass
class StepDraft:
    label: str
    duration: str  # parse_duration 형식(30m, 1h30m, 90s, 1:30:00)
    sound: str | None = None
    enabled: bool = True


@dataclass
class Draft:
    type: str
    name: str
    hour: int
    minute: int
    days: list[int]
    repeat: bool
    anchor_label: str
    anchor_sound: str | None
    steps: list[StepDraft] = field(default_factory=list)
    snooze_sec: int = 300


def draft_from(t: Template | None) -> Draft:
    if t is None:
        return Draft("static_chain", "", 8, 0, [], True, "", None, [], 300)
    a = t.anchor
    return Draft(
        type=t.type, name=t.name,
        hour=a.hour if a else 8, minute=a.minute if a else 0,
        days=list(a.days) if a else [], repeat=a.repeat if a else True,
        anchor_label=a.label if a else "", anchor_sound=a.sound if a else None,
        steps=[StepDraft(s.label, format_duration(s.offset_sec), s.sound, s.enabled) for s in t.steps],
        snooze_sec=t.snooze_sec,
    )


def build_template(d: Draft, tid: str) -> Template:
    """입력값을 검증해 템플릿을 만든다(켜짐=False). 잘못된 값은 ValueError(화면에 그대로 표시)."""
    anchor = None
    if d.type != "dynamic_chain":
        anchor = Anchor(sorted(set(d.days)), d.hour, d.minute, d.repeat, d.anchor_label.strip(), d.anchor_sound)
    steps: list[Step] = []
    if d.type != "static":
        first = 2 if anchor else 1  # 화면 번호: 정적 체인은 시작 알람이 1번
        for i, s in enumerate(d.steps):
            try:
                sec = parse_duration(s.duration)
            except ValueError as e:
                raise ValueError(f"{i + first}번째 체인 알람 간격: {e}") from None
            steps.append(Step(s.label.strip(), sec, s.sound, s.enabled))
    t = Template(id=tid, name=d.name.strip() or "이름 없음", type=d.type, enabled=False,
                 snooze_sec=d.snooze_sec, anchor=anchor, steps=steps)
    return Template.from_dict(t.to_dict())  # 모델 규칙으로 최종 검증(범위, 동적 체인 최소 1개 등)


def schedule_changed(old: Template, new: Template) -> bool:
    """울리는 시각에 영향을 주는 변경인지(이름/라벨/알람음/미루기 변경은 아님)."""
    if old.type != new.type:
        return True
    a, b = old.anchor, new.anchor
    if (a is None) != (b is None):
        return True
    return a is not None and (a.days, a.hour, a.minute, a.repeat) != (b.days, b.hour, b.minute, b.repeat)


def default_enable(type_: str) -> bool:
    """새 템플릿의 '저장하고 바로 켜기' 기본값. 동적 체인은 켜는 순간 시작되므로 꺼짐."""
    return type_ != "dynamic_chain"


def save_draft(store: Store, engine: Engine, d: Draft, existing_id: str | None, enable_now: bool) -> Template:
    if existing_id is None:
        t = build_template(d, new_id())
        store.add(t)
        try:
            store.save()
        except OSError:
            store.remove(t.id)  # 저장 실패 뒤 다시 [저장]하면 같은 템플릿이 두 개 생기지 않게
            raise
        if enable_now:
            engine.set_enabled(t.id, True)
        return t
    with store.lock:
        cur = store.get(existing_id)
        if cur is None:
            raise ValueError("이미 삭제된 템플릿입니다.")
        t = build_template(d, existing_id)
        t.enabled = cur.enabled  # 편집 중 체인이 끝나 자동으로 꺼졌을 수 있으므로 저장 시점 상태를 쓴다
        store.replace(t)
        store.save()
    if t.enabled and schedule_changed(cur, t):
        engine.set_enabled(t.id, True)
    return t
