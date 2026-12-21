"""스케줄러 엔진. 다음 알람까지 잠들었다가 그 시각에만 깨어난다(폴링 없음)."""
from __future__ import annotations

import threading
import traceback
from datetime import datetime, timedelta
from typing import Callable

from .model import SNOOZE_ERROR, SNOOZE_MAX_SEC, SNOOZE_MIN_SEC
from .schedule import Ring, chain_end, chain_length, first_occurrence_after, rings_between, uses_base
from .store import Store

MAX_SLEEP = 60.0
LOOKAHEAD = timedelta(days=8)
MISSED_AFTER = timedelta(minutes=2)  # 이보다 늦게 처리되는 알람(절전 복귀 등)은 울리지 않고 "놓친 알람"으로
PENDING_MAX_AGE = timedelta(hours=12)  # 응답 없는 알람을 다시 울리는 최대 기간(Android와 동일)


class Engine:
    def __init__(self, store: Store, on_ring: Callable[[Ring], None],
                 clock: Callable[[], datetime] = datetime.now,
                 on_missed: Callable[[list[Ring]], None] | None = None,
                 on_error: Callable[[str], None] | None = None):
        self.store = store
        # 엔진 스레드가 콘솔 출력에 막히지 않도록 UI가 비동기 출력 함수를 넘긴다
        self.on_error = on_error or print
        self.on_ring = on_ring
        self.on_missed = on_missed
        self.clock = clock
        self._wake = threading.Event()

    # ---- 내부 도우미 ----
    def _base(self, tid: str) -> datetime | None:
        ts = self.store.state["bases"].get(tid)
        return datetime.fromtimestamp(ts) if ts is not None else None

    def _rings(self, start: datetime, end: datetime) -> list[Ring]:
        out: list[Ring] = []
        for t in self.store.templates:
            out += rings_between(t, self._base(t.id), start, end)
        return out

    def _take_due_snoozes(self, now: datetime) -> list[Ring]:
        due, keep = [], []
        for s in self.store.state["snoozes"]:
            (due if s["due"] <= now.timestamp() else keep).append(s)
        self.store.state["snoozes"] = keep
        return [Ring(datetime.fromtimestamp(s["due"]), s["template_id"], s["index"])
                for s in due if self.store.get(s["template_id"]) is not None]

    def _finish_ended(self, now: datetime) -> bool:
        """끝난 1회성 체인을 끈다. 템플릿이 바뀌었으면 True."""
        changed = False
        for t in self.store.templates:
            if t.enabled and uses_base(t):
                base = self._base(t.id)
                if base is None or chain_end(t, base) <= now:
                    t.enabled = False
                    self.store.state["bases"].pop(t.id, None)
                    changed = True
        return changed

    def _collect(self, now: datetime) -> tuple[list[Ring], bool]:
        last = self.store.state["last_seen"]
        start = datetime.fromtimestamp(last) if last is not None else now
        rings = self._rings(start, now) if start < now else []
        rings += self._take_due_snoozes(now)
        rings.sort(key=lambda r: (r.when, r.index))
        changed = self._finish_ended(now)
        self.store.state["last_seen"] = now.timestamp()
        return rings, changed

    @staticmethod
    def _key(r: Ring) -> dict:
        return {"template_id": r.template_id, "index": r.index, "when": r.when.timestamp()}

    def _unpend(self, r: Ring) -> bool:
        """대기 목록에서 뺀다. 없었으면 False(이미 처리했거나 템플릿을 끔)."""
        k = self._key(r)
        before = len(self.store.state["pending"])
        self.store.state["pending"] = [p for p in self.store.state["pending"]
                                       if not (p["template_id"] == k["template_id"] and p["index"] == k["index"]
                                               and abs(p["when"] - k["when"]) < 0.5)]
        return len(self.store.state["pending"]) < before

    def _save(self, data: bool) -> None:
        """엔진 스레드의 저장. 실패해도(백신이 파일을 잡고 있음 등) 알람은 계속 울린다."""
        try:
            self.store.save(data=data)
        except OSError as e:
            self.on_error(f"\n  ! 상태 저장 실패: {e} (알람은 계속 울립니다)")

    def unanswered(self) -> list[Ring]:
        """울렸지만 응답 없이 종료된 알람(12시간 이내) - 다시 울린다."""
        with self.store.lock:
            return [Ring(datetime.fromtimestamp(p["when"]), p["template_id"], p["index"])
                    for p in self.store.state["pending"]]

    # ---- 공개 API ----
    def startup(self) -> list[Ring]:
        """꺼져 있던 동안 지나간 알람과, 울렸지만 응답 없이 종료된 알람을 울리지 않고 반환한다."""
        with self.store.lock:
            now = self.clock()
            missed, changed = self._collect(now)
            cutoff = (now - PENDING_MAX_AGE).timestamp()
            pend = [p for p in self.store.state["pending"] if self.store.get(p["template_id"]) is not None]
            old = [p for p in pend if p["when"] < cutoff]
            self.store.state["pending"] = [p for p in pend if p["when"] >= cutoff]
            left = [Ring(datetime.fromtimestamp(p["when"]), p["template_id"], p["index"]) for p in old]
            self._save(data=changed)
        return sorted(left + missed, key=lambda r: (r.when, r.index))

    def tick(self) -> float:
        with self.store.lock:
            now = self.clock()
            rings, changed = self._collect(now)
            fresh = [r for r in rings if now - r.when <= MISSED_AFTER]
            old = [r for r in rings if now - r.when > MISSED_AFTER]
            self.store.state["pending"] += [self._key(r) for r in fresh]
            if rings or changed:  # 아무 일도 없으면 디스크에 쓰지 않는다(절전)
                self._save(data=changed)
        if old and self.on_missed:
            self.on_missed(old)
        for r in fresh:
            self.on_ring(r)
        nxt = self.next_ring_time()
        if nxt is None:
            return MAX_SLEEP
        return max(0.0, min(MAX_SLEEP, (nxt - self.clock()).total_seconds()))

    def next_ring_time(self, tid: str | None = None) -> datetime | None:
        """다음 알람 시각. tid를 주면 그 템플릿(미룬 알람 포함)만 본다."""
        with self.store.lock:
            now = self.clock()
            cands = []
            for t in self.store.templates:
                if tid is not None and t.id != tid:
                    continue
                end = now + LOOKAHEAD + timedelta(seconds=chain_length(t))
                rs = rings_between(t, self._base(t.id), now, end)
                if rs:
                    cands.append(rs[0].when)
            cands += [datetime.fromtimestamp(s["due"]) for s in self.store.state["snoozes"]
                      if tid is None or s["template_id"] == tid]
        return min(cands) if cands else None

    def set_enabled(self, tid: str, on: bool) -> None:
        with self.store.lock:
            t = self.store.get(tid)
            if t is None:
                return
            now = self.clock()
            t.enabled = on
            bases = self.store.state["bases"]
            if on and uses_base(t):
                base = now if t.type == "dynamic_chain" else first_occurrence_after(t.anchor, now)
                bases[tid] = base.timestamp()
            elif on:  # 반복 알람: 켠 시각을 기록해 이미 시작된 회차의 남은 체인은 울리지 않게
                bases[tid] = now.timestamp()
            else:
                bases.pop(tid, None)
            if not on:
                self.store.state["snoozes"] = [s for s in self.store.state["snoozes"]
                                               if s["template_id"] != tid]
                self.store.state["pending"] = [p for p in self.store.state["pending"]
                                               if p["template_id"] != tid]
            self._save(data=True)
        self.wake()

    def snooze(self, ring: Ring, seconds: int) -> None:
        if not (isinstance(seconds, int) and not isinstance(seconds, bool)
                and SNOOZE_MIN_SEC <= seconds <= SNOOZE_MAX_SEC):
            raise ValueError(SNOOZE_ERROR)
        with self.store.lock:
            if not self._unpend(ring):
                return  # 이미 처리했거나 템플릿을 꺼서 대기 목록에 없음
            now = self.clock()
            due = now + timedelta(seconds=seconds)
            self.store.state["snoozes"].append(
                {"template_id": ring.template_id, "index": ring.index, "due": due.timestamp()})
            self.store.add_log(ring.template_id, ring.index, "snooze", now.timestamp())
            self._save(data=False)
        self.wake()

    def complete(self, ring: Ring) -> None:
        with self.store.lock:
            self._unpend(ring)
            self.store.add_log(ring.template_id, ring.index, "done", self.clock().timestamp())
            self._save(data=False)

    def wake(self) -> None:
        self._wake.set()

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                secs = self.tick()
            except Exception:  # 스레드가 죽으면 알람이 멈추므로 계속 돈다
                self.on_error(traceback.format_exc())
                secs = MAX_SLEEP
            self._wake.wait(secs)
            self._wake.clear()
