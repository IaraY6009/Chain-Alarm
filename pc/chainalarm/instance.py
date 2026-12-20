"""한 번에 하나만 실행되게 하는 잠금(두 개가 돌면 알람이 두 번 울리고 저장이 서로 덮어씀)."""
from __future__ import annotations

import sys
import time
from pathlib import Path


class SingleInstance:
    def __init__(self, dir: Path):
        self.path = Path(dir) / "instance.lock"
        self._f = None

    def acquire(self, wait_sec: float = 10) -> bool:
        """잠금을 잡는다. 업데이트 직후처럼 이전 프로세스가 끝나는 중이면 wait_sec까지 기다린다."""
        if sys.platform != "win32":
            return True
        import msvcrt
        self.path.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.path, "a+")
        deadline = time.monotonic() + wait_sec
        while True:
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                self._f = f
                return True
            except OSError:
                if time.monotonic() >= deadline:
                    f.close()
                    return False
                time.sleep(0.5)

    def release(self) -> None:
        if self._f is None:
            return
        import msvcrt
        try:
            self._f.seek(0)
            msvcrt.locking(self._f.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self._f.close()
        self._f = None
