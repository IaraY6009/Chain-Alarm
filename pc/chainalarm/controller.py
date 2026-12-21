"""화면과 무관한 알람 처리: 울리는 알람 대기열, 소리, 무응답 소리 끔, 엔진 스레드, 업데이트 순서.

GUI는 메인 스레드에서 이 클래스를 부르고, 엔진 스레드에서 일어난 일은 notify()로만 알려 받는다.
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import errlog, soundlib, updater
from .engine import Engine
from .schedule import Ring
from .sound import Player, ensure_default, resolve
from .store import Store


class AlarmController:
    SILENCE_AFTER = 600  # 응답이 없으면 10분 뒤 소리만 끈다(알람은 대기열에 남음)

    def __init__(self, store: Store, notify: Callable[[], None], player=None, clock=datetime.now):
        self.store = store
        self.notify = notify
        self.player = player if player is not None else Player()
        self.engine = Engine(store, self.on_ring, clock=clock, on_missed=self.on_missed, on_error=self.on_error)
        self._lock = threading.Lock()  # 알람 도착(엔진 스레드)과 응답(메인 스레드) 사이 경합 방지
        self._queue: list[Ring] = []
        self._missed: list[Ring] = []
        self._silencer: threading.Timer | None = None
        self._stop: threading.Event | None = None
        self._thread: threading.Thread | None = None

    # ----- 엔진 -----
    def start(self) -> None:
        ensure_default(self.store.sounds_dir)
        soundlib.purge_trash(self.store)
        missed = self.engine.startup()
        for r in self.engine.unanswered():  # 응답 없이 종료된 알람은 다시 울린다(엔진 시작 전: 중복 방지)
            self.on_ring(r)
        self._start_engine()
        if missed:
            self.on_missed(missed)

    def _start_engine(self) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self.engine.run, args=(self._stop,), daemon=True)
        self._thread.start()

    def _stop_engine(self) -> None:
        if self._stop is not None:
            self._stop.set()
            self.engine.wake()
            if self._thread is not None and self._thread is not threading.current_thread():
                self._thread.join(timeout=5)
        self._stop = None
        self._thread = None

    def engine_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def stop(self) -> None:
        self._stop_engine()
        with self._lock:
            self.player.stop()
            self._cancel_silencer()

    # ----- 엔진 스레드 콜백 -----
    def on_ring(self, ring: Ring) -> None:
        _, _, sound, _ = self.label(ring)
        with self._lock:
            if ring in self._queue:
                return
            self._queue.append(ring)
            self.player.play_loop(resolve(self.store.sounds_dir, sound))
            self._cancel_silencer()
            self._silencer = threading.Timer(self.SILENCE_AFTER, self._silence)
            self._silencer.daemon = True
            self._silencer.start()
        self.notify()

    def on_missed(self, rings: list[Ring]) -> None:
        with self._lock:
            self._missed.extend(rings)
        self.notify()

    def on_error(self, text: str) -> None:
        errlog.append(self.store.dir, text)

    def _silence(self) -> None:
        with self._lock:
            self.player.stop()

    def _cancel_silencer(self) -> None:
        if self._silencer is not None:
            self._silencer.cancel()
            self._silencer = None

    # ----- 화면에서 부르는 것 -----
    def current(self) -> Ring | None:
        with self._lock:
            return self._queue[0] if self._queue else None

    def pending_count(self) -> int:
        with self._lock:
            return len(self._queue)

    def label(self, ring: Ring) -> tuple[str, str, str | None, int]:
        """(템플릿 이름, 알람 이름, 알람음, 미루기 기본 초)."""
        t = self.store.get(ring.template_id)
        if t is None:
            return "(삭제된 템플릿)", "", None, 300
        alarms = t.alarms()
        if ring.index >= len(alarms):
            return t.name, "", None, t.snooze_sec
        _, label, sound, _ = alarms[ring.index]
        return t.name, label, sound, t.snooze_sec

    def complete(self, ring: Ring) -> None:
        self.engine.complete(ring)
        self._remove(ring)

    def snooze(self, ring: Ring, seconds: int) -> None:
        self.engine.snooze(ring, seconds)  # 범위 오류(ValueError)면 대기열에 그대로 둔다
        self._remove(ring)

    def _remove(self, ring: Ring) -> None:
        with self._lock:
            if ring in self._queue:
                self._queue.remove(ring)
            if not self._queue:
                self.player.stop()  # 대기열이 빈 것을 확인한 같은 잠금 안에서 끈다
                self._cancel_silencer()

    def take_missed(self) -> list[Ring]:
        with self._lock:
            out, self._missed = self._missed, []
        return out

    def apply_update(self, rel: updater.Release, exe: Path) -> None:
        """내려받는 동안에는 알람이 계속 울리고, exe를 바꾸기 직전에 엔진을 멈추고 저장한다."""
        stopped = []

        def before_swap() -> None:
            self._stop_engine()
            stopped.append(True)
            self.store.save()

        try:
            updater.apply(rel, exe, before_swap=before_swap)
        except BaseException:
            if stopped:
                self._start_engine()
            raise
