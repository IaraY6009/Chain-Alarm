"""오류 기록(창 앱에는 콘솔이 없으므로 파일에 남긴다)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path


def append(dir: Path, text: str, limit: int = 1_000_000) -> None:
    """dir/error.log에 시각과 함께 덧붙인다. limit를 넘으면 뒤쪽 절반만 남긴다. 실패는 무시."""
    p = Path(dir) / "error.log"
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {text.rstrip()}\n"
    try:
        with open(p, "a", encoding="utf-8") as f:
            f.write(line)
        if p.stat().st_size > limit:
            data = p.read_bytes()[-(limit // 2):]
            nl = data.find(b"\n")
            p.write_bytes(data[nl + 1:] if nl >= 0 else data)
    except OSError:
        pass
