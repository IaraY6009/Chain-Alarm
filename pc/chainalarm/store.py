"""data.json(템플릿) / state.json(실행 상태) 저장소."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path

from .model import Template, new_id

SCHEMA = 1
LOG_MAX = 200


class StoreReadError(Exception):
    """파일이 있는데 읽을 수 없음(다른 프로그램이 잠금 등). 손상과 달리 덮어쓰면 안 된다."""


def default_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "ChainAlarm"


def _empty_state() -> dict:
    return {"bases": {}, "snoozes": [], "last_seen": None, "log": [], "pending": []}


def _write_atomic(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2))
        f.flush()
        os.fsync(f.fileno())  # 전원이 꺼져도 반쯤 쓴 파일이 남지 않게
    os.replace(tmp, path)


def _backup(path: Path) -> Path | None:
    """손상된 파일을 시각이 붙은 .bak으로 옮긴다(이전 백업을 덮어쓰지 않음)."""
    dst = path.with_name(f"{path.name}.{datetime.now():%Y%m%d-%H%M%S-%f}.bak")
    try:
        os.replace(path, dst)
        return dst
    except OSError:
        pass
    try:  # 이름 변경이 막혀 있으면(다른 프로그램이 잡고 있음 등) 복사본이라도 남긴다
        shutil.copyfile(path, dst)
        return dst
    except OSError:
        return None


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _valid_state(st) -> bool:
    if not isinstance(st, dict):
        return False
    bases, snoozes, log = st.get("bases", {}), st.get("snoozes", []), st.get("log", [])
    pending = st.get("pending", [])
    last = st.get("last_seen")
    return (isinstance(bases, dict) and all(isinstance(k, str) and _num(v) for k, v in bases.items())
            and isinstance(snoozes, list)
            and all(isinstance(s, dict) and isinstance(s.get("template_id"), str)
                    and isinstance(s.get("index"), int) and _num(s.get("due")) for s in snoozes)
            and (last is None or _num(last))
            and isinstance(log, list) and all(isinstance(x, dict) for x in log)
            and isinstance(pending, list)
            and all(isinstance(p, dict) and isinstance(p.get("template_id"), str)
                    and isinstance(p.get("index"), int) and _num(p.get("when")) for p in pending))


def parse_templates(doc) -> list[Template]:
    if not isinstance(doc, dict) or not isinstance(doc.get("templates"), list):
        raise ValueError("Chain Alarm 템플릿 파일 형식이 아닙니다.")
    schema = doc.get("schema", SCHEMA)
    if not isinstance(schema, int) or isinstance(schema, bool) or schema > SCHEMA:
        raise ValueError("더 새로운 버전에서 만든 파일입니다. 앱을 업데이트한 뒤 다시 시도하세요.")
    return [Template.from_dict(d) for d in doc["templates"]]


class Store:
    def __init__(self, dir: Path):
        self.dir = Path(dir)
        self.templates: list[Template] = []
        self.state: dict = _empty_state()
        self.lock = threading.RLock()
        self.recovered: list[Path] = []  # 손상되어 백업한 파일 (UI가 알림)
        self.data_readonly = False  # 손상된 data.json을 백업하지 못함 -> 덮어쓰지 않는다

    @property
    def sounds_dir(self) -> Path:
        return self.dir / "sounds"

    def _load_file(self, name: str, parse):
        """파일을 읽어 parse한다. 없으면 None. 내용이 손상되었으면 백업하고 None.
        읽기 자체가 안 되면(잠금 등) StoreReadError: 덮어써서 데이터를 잃지 않도록."""
        path = self.dir / name
        if not path.exists():
            return None
        for attempt in range(3):
            try:
                raw = path.read_bytes()
                break
            except OSError as e:
                err = e
                time.sleep(0.5)
        else:
            raise StoreReadError(f"{path} 파일을 읽을 수 없습니다: {err}")
        try:
            # 메모장 ANSI 저장 등 UTF-8이 아닌 파일도 손상으로 처리(UnicodeDecodeError는 ValueError)
            return parse(json.loads(raw.decode("utf-8-sig")))
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
            bak = _backup(path)
            if bak is not None:
                self.recovered.append(bak)
            elif name == "data.json":
                self.data_readonly = True
            return None

    def load(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sounds_dir.mkdir(exist_ok=True)
        self.recovered = []
        self.templates = self._load_file("data.json", parse_templates) or []

        def parse_state(st):
            if not _valid_state(st):
                raise ValueError("state 형식 오류")
            return {**_empty_state(), **{k: st[k] for k in _empty_state() if k in st}}

        self.state = self._load_file("state.json", parse_state) or _empty_state()

    def save(self, data: bool = True) -> None:
        """data=False면 실행 상태(state.json)만 저장한다."""
        with self.lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            if data and not self.data_readonly:
                _write_atomic(self.dir / "data.json", self._doc())
            _write_atomic(self.dir / "state.json", self.state)

    def _doc(self) -> dict:
        return {"schema": SCHEMA, "templates": [t.to_dict() for t in self.templates]}

    def get(self, id: str) -> Template | None:
        return next((t for t in self.templates if t.id == id), None)

    def add(self, t: Template) -> None:
        with self.lock:
            self.templates.append(t)

    def replace(self, t: Template) -> None:
        """같은 id의 템플릿을 교체한다(편집 저장)."""
        for i, x in enumerate(self.templates):
            if x.id == t.id:
                self.templates[i] = t
                return

    def remove(self, id: str) -> None:
        with self.lock:
            self.templates = [t for t in self.templates if t.id != id]
            self.state["bases"].pop(id, None)
            self.state["snoozes"] = [s for s in self.state["snoozes"] if s["template_id"] != id]

    def add_log(self, template_id: str, index: int, action: str, at: float) -> None:
        with self.lock:
            log = self.state["log"]
            log.append({"template_id": template_id, "index": index, "at": at, "action": action})
            del log[:-LOG_MAX]

    def export_json(self, path: Path, ids: list[str] | None = None) -> None:
        """ids가 주어지면 그 템플릿만(목록 순서대로) 내보낸다."""
        doc = self._doc()
        if ids is not None:
            keep = set(ids)
            doc["templates"] = [t for t in doc["templates"] if t["id"] in keep]
        Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")

    def import_json(self, path: Path) -> int:
        try:
            doc = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise ValueError(f"파일을 읽을 수 없습니다: {e}") from e
        except RecursionError:
            raise ValueError("파일 구조가 너무 깊어 읽을 수 없습니다.") from None
        try:
            new = parse_templates(doc)
        except RecursionError:
            raise ValueError("파일 구조가 너무 깊어 읽을 수 없습니다.") from None
        with self.lock:
            ids = {t.id for t in self.templates}
            for t in new:
                if t.id in ids:
                    t.id = new_id()
                ids.add(t.id)
                t.enabled = False
                self.templates.append(t)
        return len(new)
