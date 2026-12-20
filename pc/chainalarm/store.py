"""data.json(템플릿) / state.json(실행 상태) 저장소."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .model import Template, new_id

SCHEMA = 1
LOG_MAX = 200


def default_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "ChainAlarm"


def _empty_state() -> dict:
    return {"bases": {}, "snoozes": [], "last_seen": None, "log": []}


def _write_atomic(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path):
    """파일을 읽는다. 없으면 None, 손상되었으면 .bak으로 옮기고 None."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        try:
            os.replace(path, path.with_name(path.name + ".bak"))
        except OSError:
            pass
        return None


def parse_templates(doc) -> list[Template]:
    if not isinstance(doc, dict) or not isinstance(doc.get("templates"), list):
        raise ValueError("Chain Alarm 템플릿 파일 형식이 아닙니다.")
    return [Template.from_dict(d) for d in doc["templates"]]


class Store:
    def __init__(self, dir: Path):
        self.dir = Path(dir)
        self.templates: list[Template] = []
        self.state: dict = _empty_state()
        self.lock = threading.RLock()

    @property
    def sounds_dir(self) -> Path:
        return self.dir / "sounds"

    def load(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sounds_dir.mkdir(exist_ok=True)
        doc = _read(self.dir / "data.json")
        try:
            self.templates = parse_templates(doc) if doc is not None else []
        except ValueError:
            os.replace(self.dir / "data.json", self.dir / "data.json.bak")
            self.templates = []
        st = _read(self.dir / "state.json")
        self.state = _empty_state()
        if isinstance(st, dict):
            for k in self.state:
                if k in st and isinstance(st[k], type(self.state[k]) if self.state[k] is not None else (int, float)):
                    self.state[k] = st[k]

    def save(self) -> None:
        with self.lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            _write_atomic(self.dir / "data.json", self._doc())
            _write_atomic(self.dir / "state.json", self.state)

    def _doc(self) -> dict:
        return {"schema": SCHEMA, "templates": [t.to_dict() for t in self.templates]}

    def get(self, id: str) -> Template | None:
        return next((t for t in self.templates if t.id == id), None)

    def add(self, t: Template) -> None:
        with self.lock:
            self.templates.append(t)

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

    def export_json(self, path: Path) -> None:
        Path(path).write_text(json.dumps(self._doc(), ensure_ascii=False, indent=2), encoding="utf-8")

    def import_json(self, path: Path) -> int:
        try:
            doc = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise ValueError(f"파일을 읽을 수 없습니다: {e}") from e
        new = parse_templates(doc)
        with self.lock:
            ids = {t.id for t in self.templates}
            for t in new:
                if t.id in ids:
                    t.id = new_id()
                ids.add(t.id)
                t.enabled = False
                self.templates.append(t)
        return len(new)
