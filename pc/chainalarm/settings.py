"""PC 전용 설정(settings.json). 알람 데이터와 분리한다."""
from __future__ import annotations

import json
import os
from pathlib import Path

NAME = "settings.json"


def load(dir: Path) -> dict:
    try:
        d = json.loads((Path(dir) / NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def save(dir: Path, d: dict) -> None:
    p = Path(dir) / NAME
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)
