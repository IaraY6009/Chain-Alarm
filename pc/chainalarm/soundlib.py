"""사용자 알람음 관리: 표시 순서, 이름 바꾸기, 삭제(템플릿의 알람음 참조도 함께 갱신)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .sound import DEFAULT, add_sound
from .store import Store

ORDER_FILE = "sound_order.json"
_BAD_CHARS = set('\\/:*?"<>|')
_TRASH = ".deleting"
BUSY_MSG = "알람음이 재생 중이라 바꿀 수 없습니다. 알람을 끈 뒤 다시 시도해 주세요."


class SoundBusyError(ValueError):
    """파일이 사용 중(재생 중)이라 이름을 바꾸거나 지울 수 없음."""

    def __init__(self):
        super().__init__(BUSY_MSG)


def _files(store: Store) -> list[str]:
    try:
        return sorted(p.name for p in store.sounds_dir.iterdir()
                      if p.is_file() and p.name != DEFAULT and not p.name.endswith(_TRASH))
    except OSError:
        return []


def _read_order(store: Store) -> list[str]:
    try:
        v = json.loads((store.dir / ORDER_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [n for n in v if isinstance(n, str)] if isinstance(v, list) else []


def _write_order(store: Store, names: list[str]) -> None:
    p = store.dir / ORDER_FILE
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def ordered(store: Store) -> list[str]:
    """순서 파일에 있는 것 먼저, 나머지(새로 넣은 것)는 이름순으로 뒤에. 기본음은 빠진다."""
    files = _files(store)
    have = set(files)
    head = [n for n in dict.fromkeys(_read_order(store)) if n in have]
    return head + [n for n in files if n not in set(head)]


def _check(store: Store, name: str) -> None:
    if name == DEFAULT:
        raise ValueError("기본 알람음은 바꿀 수 없습니다.")
    if name not in _files(store):
        raise ValueError(f"알람음을 찾을 수 없습니다: {name}")


def move(store: Store, name: str, delta: int) -> None:
    _check(store, name)
    names = ordered(store)
    i = names.index(name)
    j = max(0, min(len(names) - 1, i + delta))
    if i != j:
        names.insert(j, names.pop(i))
        _write_order(store, names)


def _refs(store: Store):
    for t in store.templates:
        if t.anchor is not None:
            yield t.anchor
        yield from t.steps


def uses(store: Store, name: str) -> int:
    return sum(1 for r in _refs(store) if r.sound == name)


def _retarget(store: Store, old: str, new: str | None) -> int:
    """old를 쓰던 알람을 new로 바꿔 저장한다. 저장에 실패하면 메모리도 되돌리고 OSError를 그대로 올린다."""
    with store.lock:
        changed = [r for r in _refs(store) if r.sound == old]
        for r in changed:
            r.sound = new
        if changed:
            try:
                store.save()
            except OSError:
                for r in changed:
                    r.sound = old
                raise
    return len(changed)


def _save_order(store: Store, names: list[str]) -> None:
    """순서 파일은 못 써도 괜찮다: 없거나 낡은 이름은 ordered()가 이름순으로 채운다."""
    try:
        _write_order(store, names)
    except OSError:
        pass


def _save_error(e: OSError) -> ValueError:
    return ValueError(f"알람음 정보를 저장하지 못했습니다: {e.strerror or e}")


def rename(store: Store, old: str, new_stem: str) -> str:
    """확장자는 그대로 두고 이름만 바꾼다. 새 파일 이름을 돌려준다.
    알람 정보를 저장하지 못하면 파일 이름도 되돌린다(디스크와 메모리가 어긋나지 않게)."""
    _check(store, old)
    stem = (new_stem or "").strip()
    if not stem:
        raise ValueError("이름을 입력해 주세요.")
    new = stem + Path(old).suffix
    if any(c in _BAD_CHARS for c in stem) or stem in (".", "..") or new.lower() == DEFAULT:
        raise ValueError("쓸 수 없는 이름입니다.")
    if new == old:
        return old
    src, dst = store.sounds_dir / old, store.sounds_dir / new
    # Windows는 대소문자를 구분하지 않으므로 대소문자만 바꿀 때는 '이미 있음'이 아니다.
    if new.lower() != old.lower() and dst.exists():
        raise ValueError("이미 있는 이름입니다.")
    names = ordered(store)
    try:
        src.replace(dst)
    except OSError:
        raise SoundBusyError() from None
    try:
        _retarget(store, old, new)
    except OSError as e:
        try:
            dst.replace(src)
        except OSError:
            pass
        raise _save_error(e) from None
    names[names.index(old)] = new
    _save_order(store, names)
    return new


def purge_trash(store: Store) -> None:
    """지우다 남은 임시 파일(재생 중이라 바로 못 지운 것)을 다시 지운다."""
    try:
        leftovers = [p for p in store.sounds_dir.iterdir() if p.name.endswith(_TRASH)]
    except OSError:
        return
    for p in leftovers:
        try:
            p.unlink()
        except OSError:
            pass


def delete(store: Store, name: str) -> int:
    """파일을 지우고, 이 소리를 쓰던 알람은 기본음으로 바꾼다. 바뀐 알람 수를 돌려준다.
    파일을 먼저 임시 이름으로 옮겨 두어, 알람 정보를 저장하지 못하면 되살린다."""
    _check(store, name)
    purge_trash(store)
    names = ordered(store)
    src = store.sounds_dir / name
    trash = store.sounds_dir / (name + _TRASH)
    try:
        src.replace(trash)
    except OSError:
        raise SoundBusyError() from None
    try:
        n = _retarget(store, name, None)
    except OSError as e:
        try:
            trash.replace(src)
        except OSError:
            pass
        raise _save_error(e) from None
    try:
        trash.unlink()
    except OSError:
        pass  # 목록에서는 숨기고, 다음 삭제나 앱 시작 때 purge_trash가 지운다
    names.remove(name)
    _save_order(store, names)
    return n


def add(store: Store, src: Path) -> str:
    """파일을 sounds 폴더로 복사하고 목록 맨 끝에 둔다."""
    names = ordered(store)
    name = add_sound(store.sounds_dir, Path(src))
    _write_order(store, [n for n in names if n != name] + [name])
    return name
