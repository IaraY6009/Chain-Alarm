"""콘솔 UI. 메인 스레드는 input()에서 대기, 알람은 큐로 전달된다."""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

from . import __version__, updater
from .engine import Engine
from .model import MAX_OFFSET_SEC, TYPE_NAMES, Anchor, Step, Template, new_id
from .schedule import Ring, uses_base
from .sound import Player, add_sound, ensure_default, list_sounds, resolve
from .instance import SingleInstance
from .store import Store, StoreReadError, default_dir

DAY_NAMES = "월화수목금토일"
LINE = "=" * 44


# ---------- 입력 해석 ----------
def parse_duration(s: str) -> int:
    """'1h30m', '45m', '90s', '1:30:00', '2:30'(분:초), '1시간 5분', '10'(분) -> 초."""
    s = s.strip().lower().replace(" ", "")
    if not s:
        raise ValueError("시간을 입력하세요.")
    if ":" in s:
        parts = s.split(":")
        if len(parts) not in (2, 3) or not all(p.isdigit() for p in parts):
            raise ValueError("시간 형식이 올바르지 않습니다.")
        nums = [int(p) for p in parts]
        total = nums[0] * 3600 + nums[1] * 60 + nums[2] if len(nums) == 3 else nums[0] * 60 + nums[1]
    elif s.isdigit():
        total = int(s) * 60
    else:
        units = {"h": 3600, "시간": 3600, "m": 60, "분": 60, "s": 1, "초": 1}
        tokens = re.findall(r"(\d+)(h|m|s|시간|분|초)", s)
        if not tokens or "".join(n + u for n, u in tokens) != s:
            raise ValueError("시간 형식이 올바르지 않습니다. 예: 30m, 1h30m, 90s, 1:30:00")
        total = sum(int(n) * units[u] for n, u in tokens)
    if total <= 0:
        raise ValueError("1초 이상이어야 합니다.")
    if total > MAX_OFFSET_SEC:
        raise ValueError("간격은 최대 7일(168시간)입니다.")
    return total


def parse_int(s: str) -> int:
    try:
        return int(s.strip())
    except ValueError:
        raise ValueError("숫자를 입력하세요.") from None


def parse_days(s: str) -> list[int]:
    s = s.strip().replace(" ", "")
    if s in ("", "매일"):
        return []
    if s == "평일":
        return [0, 1, 2, 3, 4]
    if s == "주말":
        return [5, 6]
    if all(c in DAY_NAMES for c in s):
        return sorted({DAY_NAMES.index(c) for c in s})
    try:
        days = sorted({int(x) for x in s.split(",") if x != ""})
    except ValueError:
        raise ValueError("요일 형식이 올바르지 않습니다. 예: 월수금, 평일, 0,2,4") from None
    if not days or any(d < 0 or d > 6 for d in days):
        raise ValueError("요일 번호는 0(월)~6(일)입니다.")
    return days


def format_duration(sec: int) -> str:
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    parts = [f"{h}시간" if h else "", f"{m}분" if m else "", f"{s}초" if s else ""]
    return " ".join(p for p in parts if p) or "0초"


def format_time(t: datetime) -> str:
    return f"{t.month}/{t.day}({DAY_NAMES[t.weekday()]}) {t:%H:%M:%S}"


def format_days(days: list[int]) -> str:
    return "매일" if not days else "".join(DAY_NAMES[d] for d in days)


def _bring_to_front() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            ctypes.windll.user32.FlashWindow(hwnd, True)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
    except Exception:
        pass


class Quit(Exception):
    pass


# ---------- 앱 ----------
class App:
    def __init__(self, store: Store):
        self.store = store
        self.alarms: "queue.Queue[Ring]" = queue.Queue()
        self.player = Player()
        self.engine = Engine(store, self.on_ring, on_missed=self.on_missed, on_error=self._print_async)
        self.update: updater.Release | None = None
        self._prompt = ""
        self._out = threading.Lock()
        self._sound = threading.Lock()  # 알람 도착(on_ring)과 소리 끄기(handle_alarms) 사이 경합 방지
        self.stop = threading.Event()
        self.skip_final_save = False
        self._silencer: threading.Timer | None = None

    SILENCE_AFTER = 600  # 응답이 없으면 10분 뒤 소리만 끈다(알람은 화면에 남음)

    def _silence(self) -> None:
        with self._sound:
            self.player.stop()

    def _print_async(self, text: str) -> None:
        """엔진 스레드가 콘솔 출력(빠른 편집 모드로 멈출 수 있음)에 막히지 않게 따로 출력한다."""
        def out():
            with self._out:
                print(text)
                print(self._prompt, end="", flush=True)
        threading.Thread(target=out, daemon=True).start()

    # ----- 알람 처리 -----
    def _label(self, ring: Ring) -> tuple[str, str, str | None, int]:
        t = self.store.get(ring.template_id)
        if t is None:
            return "(삭제된 템플릿)", "", None, 5
        alarms = t.alarms()
        if ring.index >= len(alarms):
            return t.name, "", None, t.snooze_min
        _, label, sound, _ = alarms[ring.index]
        return t.name, label, sound, t.snooze_min

    def on_missed(self, rings: list[Ring]) -> None:  # 엔진 스레드(절전 복귀 등)
        lines = [f"\n\n  ! 놓친 알람 {len(rings)}개 (PC가 절전 상태였거나 응답이 늦었습니다):"]
        for r in rings[-20:]:
            name, label, _, _ = self._label(r)
            lines.append(f"    - {format_time(r.when)}  [{name}] {label}")
        self._print_async("\n".join(lines))

    def on_ring(self, ring: Ring) -> None:  # 엔진 스레드에서 호출
        name, label, sound, _ = self._label(ring)
        with self._sound:
            self.alarms.put(ring)
            self.player.play_loop(resolve(self.store.sounds_dir, sound))
            if self._silencer:
                self._silencer.cancel()
            self._silencer = threading.Timer(self.SILENCE_AFTER, self._silence)
            self._silencer.daemon = True
            self._silencer.start()
        self._print_async(f"\n\n  ****  알람!  [{name}] {label}  ({ring.when:%H:%M:%S})  ****\n"
                          "  Enter를 눌러 응답하세요.\n")
        _bring_to_front()

    def handle_alarms(self) -> None:
        while True:
            with self._sound:
                if self.alarms.empty():
                    self.player.stop()  # 큐가 빈 것을 확인한 같은 잠금 안에서 끈다
                    if self._silencer:
                        self._silencer.cancel()
                    return
                ring = self.alarms.get_nowait()
            try:
                self._respond(ring)
            except BaseException:
                # Ctrl+C 등으로 응답이 끊기면 알람을 큐 앞에 되돌려 다시 응답할 수 있게 한다
                with self._sound:
                    self.alarms.queue.appendleft(ring)
                raise

    def _respond(self, ring: Ring) -> None:
            name, label, _, snooze_default = self._label(ring)
            print(f"\n{LINE}\n  알람: [{name}] {label}\n  울린 시각: {format_time(ring.when)}")
            while True:
                before = self.alarms.qsize()
                c = self._raw(f"  1) 완료   2) 미루기 ({snooze_default}분)   [Enter=완료] > ").strip()
                if c == "" and self.alarms.qsize() > before:
                    # 질문 중에 새 알람이 와서 그 안내를 보고 누른 Enter일 수 있다: 이 알람을 완료하지 않고 다시 묻는다
                    print(f"\n  새 알람이 도착했습니다. 먼저 이 알람 [{name}] {label}에 응답하세요.")
                    continue
                if c in ("", "1"):
                    self.engine.complete(ring)
                    print("  완료 처리했습니다.")
                    break
                if c == "2":
                    m = self._raw(f"  몇 분 미룰까요? (1~30, Enter={snooze_default}) > ").strip()
                    try:
                        minutes = int(m) if m else snooze_default
                        self.engine.snooze(ring, minutes)
                        print(f"  {minutes}분 뒤에 다시 울립니다.")
                        break
                    except ValueError:
                        print("  1~30 사이 숫자를 입력하세요.")

    # ----- 입력 -----
    def _raw(self, prompt: str) -> str:
        self._prompt = prompt
        try:
            return input(prompt)
        except EOFError:
            raise Quit() from None

    def ask(self, prompt: str) -> str:
        """모든 입력의 관문. 울리는 알람이 있으면 먼저 처리하고 다시 묻는다."""
        while True:
            self._prompt = prompt
            s = self._raw(prompt)
            if self.alarms.empty():
                return s.strip()
            self.handle_alarms()

    def ask_yes(self, prompt: str, default: bool) -> bool:
        s = self.ask(prompt + (" (Y/n) > " if default else " (y/N) > ")).lower()
        return default if s == "" else s in ("y", "yes", "ㅛ", "예", "네")

    def ask_parse(self, prompt: str, fn, allow_empty: bool = False):
        while True:
            s = self.ask(prompt)
            if s == "" and allow_empty:
                return None
            try:
                return fn(s)
            except ValueError as e:
                print(f"  ! {e}")

    def pick_template(self) -> Template | None:
        if not self.store.templates:
            print("  템플릿이 없습니다.")
            return None
        self.print_list()
        n = self.ask_parse("  템플릿 번호 (Enter=취소) > ", parse_int, allow_empty=True)
        if n is None:
            return None
        if not 1 <= n <= len(self.store.templates):
            print("  없는 번호입니다.")
            return None
        return self.store.templates[n - 1]

    def pick_sound(self) -> str | None:
        sounds = [s for s in list_sounds(self.store.sounds_dir) if s != "default.wav"]
        if not sounds:
            return None
        print("  알람음: 0) 기본음  " + "  ".join(f"{i}) {s}" for i, s in enumerate(sounds, 1)))
        n = self.ask_parse("  알람음 번호 (Enter=기본음) > ", parse_int, allow_empty=True)
        return sounds[n - 1] if n and 1 <= n <= len(sounds) else None

    def ask_time(self, prompt: str) -> tuple[int, int]:
        def parse(s: str) -> tuple[int, int]:
            m = re.fullmatch(r"(\d{1,2})[:시]?(\d{2})?분?", s.replace(" ", ""))
            if not m:
                raise ValueError("HH:MM 형식으로 입력하세요. 예: 08:30")
            h, mi = int(m.group(1)), int(m.group(2) or 0)
            if h > 23 or mi > 59:
                raise ValueError("올바른 시각이 아닙니다.")
            return h, mi
        return self.ask_parse(prompt, parse)

    def ask_anchor(self) -> Anchor:
        h, m = self.ask_time("  알람 시각 (HH:MM) > ")
        days = self.ask_parse("  요일 (Enter=매일 / 평일 / 주말 / 월수금) > ", parse_days, allow_empty=True) or []
        repeat = self.ask_yes("  매주 반복할까요? (아니면 1번만 울림)", True)
        label = self.ask("  알람 이름 (Enter=템플릿 이름) > ")
        return Anchor(days=days, hour=h, minute=m, repeat=repeat, label=label, sound=self.pick_sound())

    def ask_step(self, n: int) -> Step | None:
        sec = self.ask_parse(f"  {n}번째 알람: 앞 알람으로부터 간격 (예: 30m, 1h30m, 90s / Enter=끝) > ",
                             parse_duration, allow_empty=True)
        if sec is None:
            return None
        label = self.ask(f"  {n}번째 알람 이름 > ")
        return Step(label=label, offset_sec=sec, sound=self.pick_sound())

    # ----- 화면 -----
    def describe(self, t: Template) -> str:
        if t.anchor:
            a = t.anchor
            when = f"{format_days(a.days)} {a.hour:02d}:{a.minute:02d}" + ("" if a.repeat else " (1회)")
        else:
            when = "활성화한 순간부터"
        return f"{TYPE_NAMES[t.type]} | 시작: {when} | 미루기 {t.snooze_min}분"

    def print_list(self) -> None:
        print(f"\n  {'#':>2}  상태  {'종류':<6}  이름")
        for i, t in enumerate(self.store.templates, 1):
            state = "[켜짐]" if t.enabled else "[꺼짐]"
            print(f"  {i:>2}  {state} {TYPE_NAMES[t.type]:<6}  {t.name}  ({len(t.alarms())}개 알람)")

    def print_detail(self, t: Template) -> None:
        print(f"\n  [{t.name}] {'켜짐' if t.enabled else '꺼짐'}\n  {self.describe(t)}")
        base = self.store.state["bases"].get(t.id)
        start = datetime.fromtimestamp(base) if base and uses_base(t) else None
        for i, (off, label, sound, enabled) in enumerate(t.alarms(), 1):
            at = f" → {format_time(start + timedelta(seconds=off))}" if start else ""
            flag = "" if enabled else " (꺼짐)"
            print(f"    {i}. +{format_duration(off) if off else '시작'}  {label}  "
                  f"[{sound or '기본음'}]{flag}{at}")

    def header(self) -> None:
        nxt = self.engine.next_ring_time()
        print(f"\n{LINE}\n  Chain Alarm v{__version__}")
        print(f"  다음 알람: {format_time(nxt) if nxt else '없음'}")
        if self.update:
            print(f"  * 새 버전 v{self.update.version}이 있습니다. (9번 메뉴)")
        print(LINE)
        print("  1 템플릿 목록   2 템플릿 추가   3 수정\n"
              "  4 켜기/끄기     5 삭제          6 알람음 추가\n"
              "  7 내보내기      8 가져오기      9 업데이트\n"
              "  0 종료")

    # ----- 메뉴 동작 -----
    def save(self) -> None:
        try:
            self.store.save()
        except OSError as e:
            print(f"  ! 저장 실패: {e} (디스크 공간이나 백신 프로그램을 확인하세요)")
        self.engine.wake()

    def cmd_list(self) -> None:
        t = self.pick_template()
        if t:
            self.print_detail(t)

    def cmd_add(self) -> None:
        kind = self.ask_parse("  종류: 1) 일반 알람  2) 정적 체인  3) 동적 체인 (Enter=취소) > ",
                              parse_int, allow_empty=True)
        if kind not in (1, 2, 3):
            return
        type_ = ("static", "static_chain", "dynamic_chain")[kind - 1]
        name = self.ask("  템플릿 이름 > ") or "이름 없음"
        anchor = self.ask_anchor() if type_ != "dynamic_chain" else None
        steps: list[Step] = []
        if type_ != "static":
            print("  체인 알람을 차례로 입력합니다. 각 간격은 '바로 앞 알람'부터 잽니다.")
            while (s := self.ask_step(len(steps) + (2 if anchor else 1))) is not None:
                steps.append(s)
            if type_ == "dynamic_chain" and not steps:
                print("  동적 체인에는 알람이 1개 이상 필요합니다. 취소했습니다.")
                return
        snooze = self.ask_parse("  미루기 기본 시간 (1~30분, Enter=5) > ", self._snooze, allow_empty=True) or 5
        t = Template(id=new_id(), name=name, type=type_, enabled=False, snooze_min=snooze,
                     anchor=anchor, steps=steps)
        self.store.add(t)
        self.save()
        if self.ask_yes("  바로 켤까요?", True):
            self.engine.set_enabled(t.id, True)
        print("  저장했습니다.")
        self.print_detail(t)

    @staticmethod
    def _snooze(s: str) -> int:
        n = parse_int(s)
        if not 1 <= n <= 30:
            raise ValueError("1~30 사이로 입력하세요.")
        return n

    def cmd_edit(self) -> None:
        t = self.pick_template()
        if not t:
            return
        while True:
            self.print_detail(t)
            menu = "  1 이름  2 미루기 시간"
            if t.anchor:
                menu += "  3 시작 시각"
            if t.type != "static":
                menu += "  4 알람 추가  5 알람 수정  6 알람 삭제  7 알람 켜기/끄기"
            c = self.ask(menu + "  0 완료 > ")
            if c in ("", "0"):
                break
            backup = t.to_dict()
            anchor_changed = False
            off = 1 if t.anchor else 0  # 화면 번호 -> steps 인덱스 보정
            try:
                if c == "1":
                    t.name = self.ask("  새 이름 > ") or t.name
                elif c == "2":
                    t.snooze_min = self.ask_parse("  미루기 시간 (1~30분) > ", self._snooze)
                elif c == "3" and t.anchor:
                    t.anchor = self.ask_anchor()
                    anchor_changed = True
                elif c == "4" and t.type != "static":
                    s = self.ask_step(len(t.alarms()) + 1)
                    if s:
                        pos = self.ask_parse("  몇 번 위치에 넣을까요? (Enter=맨 뒤) > ", parse_int, allow_empty=True)
                        idx = len(t.steps) if pos is None else max(0, min(len(t.steps), pos - 1 - off))
                        t.steps.insert(idx, s)
                elif c in ("5", "6", "7") and t.type != "static":
                    n = self.ask_parse("  알람 번호 (Enter=취소) > ", parse_int, allow_empty=True)
                    if n is None:
                        continue
                    i = n - 1 - off
                    if not 0 <= i < len(t.steps):
                        print("  수정할 수 있는 체인 알람 번호가 아닙니다. (시작 알람은 3번 메뉴)")
                        continue
                    if c == "5":
                        new = self.ask_step(n)
                        if new:
                            new.enabled = t.steps[i].enabled
                            t.steps[i] = new
                    elif c == "6":
                        del t.steps[i]
                    else:
                        t.steps[i].enabled = not t.steps[i].enabled
                Template.from_dict(t.to_dict())  # 유효성 확인
            except ValueError as e:
                print(f"  ! {e} 변경을 취소했습니다.")
                restored = Template.from_dict(backup)
                t.__dict__.update(restored.__dict__)
                continue
            if anchor_changed and t.enabled:  # 1회<->반복 전환 시 남은 base가 알람을 막지 않도록 다시 계산
                self.engine.set_enabled(t.id, True)
            self.save()

    def cmd_toggle(self) -> None:
        t = self.pick_template()
        if not t:
            return
        self.engine.set_enabled(t.id, not t.enabled)
        if t.enabled and t.type == "dynamic_chain":
            print(f"  [{t.name}] 지금부터 체인을 시작합니다.")
        else:
            print(f"  [{t.name}] {'켜짐' if t.enabled else '꺼짐'}")
        if t.enabled:
            self.print_detail(t)

    def cmd_delete(self) -> None:
        t = self.pick_template()
        if t and self.ask_yes(f"  [{t.name}]과 안의 알람을 모두 삭제할까요?", False):
            self.store.remove(t.id)
            self.save()
            print("  삭제했습니다.")

    @staticmethod
    def _path(s: str) -> Path:
        return Path(s.strip().strip('"').strip("'")).expanduser()

    def cmd_add_sound(self) -> None:
        s = self.ask("  알람음 파일 경로 (wav, mp3 등. 창에 파일을 끌어다 놓아도 됩니다) > ")
        if not s:
            return
        p = self._path(s)
        if not p.is_file():
            print("  파일을 찾을 수 없습니다.")
            return
        print(f"  추가했습니다: {add_sound(self.store.sounds_dir, p)}")

    def cmd_export(self) -> None:
        home = Path.home()
        default = (home / "Desktop" if (home / "Desktop").is_dir() else home) / \
            f"chainalarm_{datetime.now():%Y%m%d}.json"
        s = self.ask(f"  저장할 경로 (Enter={default}) > ")
        p = self._path(s) if s else default
        try:
            self.store.export_json(p)
            print(f"  내보냈습니다: {p}")
        except OSError as e:
            print(f"  ! 저장 실패: {e}")

    def cmd_import(self) -> None:
        s = self.ask("  가져올 JSON 파일 경로 > ")
        if not s:
            return
        try:
            n = self.store.import_json(self._path(s))
        except ValueError as e:
            print(f"  ! 가져오기 실패: {e}")
            return
        self.save()
        print(f"  {n}개를 가져왔습니다. 꺼진 상태로 추가되었으니 4번 메뉴로 켜 주세요.")

    def cmd_update(self) -> None:
        if not self.update:
            print("  업데이트를 확인하는 중...")
            self.update = updater.check(__version__)
        if not self.update:
            print(f"  최신 버전입니다. (v{__version__}) 또는 확인에 실패했습니다.")
            return
        if not updater.is_frozen():
            print(f"  새 버전 v{self.update.version}이 있습니다. 소스 실행 중입니다. git pull로 업데이트하세요.")
            return
        if not self.ask_yes(f"  v{self.update.version}으로 업데이트하고 다시 시작할까요?", True):
            return
        stopped = []

        def before_swap() -> None:
            # 새 버전과 동시에 돌지 않도록 교체 직전에 엔진을 멈추고 상태를 저장한다(내려받는 동안은 계속 울림)
            self.stop.set()
            self.engine.wake()
            stopped.append(True)
            self.store.save()

        try:
            print("  내려받는 중...")
            updater.apply(self.update, Path(sys.executable), before_swap=before_swap)
        except Exception as e:
            print(f"  ! 업데이트 실패: {e}")
            if stopped:
                self._start_engine()
            return
        print("  새 버전을 실행합니다.")
        self.skip_final_save = True
        raise Quit()

    def _start_engine(self) -> None:
        self.stop = threading.Event()
        threading.Thread(target=self.engine.run, args=(self.stop,), daemon=True).start()

    # ----- 실행 -----
    def _check_update_bg(self) -> None:
        self.update = updater.check(__version__)

    def run(self) -> None:
        ensure_default(self.store.sounds_dir)
        if updater.is_frozen():
            updater.cleanup_old(Path(sys.executable))
        for p in self.store.recovered:
            print(f"\n  ! 저장 파일이 손상되어 백업하고 새로 시작했습니다: {p}")
        if self.store.data_readonly:
            print(f"\n  ! 저장 파일이 손상되었고 백업도 만들 수 없어, 이번 실행의 템플릿 변경은 저장되지 않습니다: "
                  f"{self.store.dir / 'data.json'}")
        missed = self.engine.startup()
        if missed:
            print(f"\n  놓친 알람 {len(missed)}개 (꺼져 있었거나 응답 없이 종료됨):")
            for r in missed[-20:]:
                name, label, _, _ = self._label(r)
                print(f"    - {format_time(r.when)}  [{name}] {label}")
        for r in self.engine.unanswered():  # 응답 없이 종료된 알람은 다시 울린다(엔진 시작 전에 읽어 중복 방지)
            self.on_ring(r)
        self._start_engine()
        threading.Thread(target=self._check_update_bg, daemon=True).start()
        print("\n  이 창이 열려 있어야 알람이 울립니다. 최소화해 두세요.")
        cmds = {"1": self.cmd_list, "2": self.cmd_add, "3": self.cmd_edit, "4": self.cmd_toggle,
                "5": self.cmd_delete, "6": self.cmd_add_sound, "7": self.cmd_export,
                "8": self.cmd_import, "9": self.cmd_update}
        try:
            while True:
                try:
                    self.header()
                    c = self.ask("  선택 > ")
                    if c == "0":
                        if self.ask_yes("  종료하면 알람이 울리지 않습니다. 종료할까요?", False):
                            break
                    elif c in cmds:
                        cmds[c]()
                except KeyboardInterrupt:  # 실수로 누른 Ctrl+C로 알람이 꺼지지 않게 한 번 더 묻는다
                    print()
                    if self.ask_yes("  종료하면 알람이 울리지 않습니다. 종료할까요?", False):
                        break
        except (Quit, KeyboardInterrupt):
            pass
        finally:
            self.stop.set()
            self.engine.wake()
            self.player.stop()
            if not self.skip_final_save:
                try:
                    self.store.save()
                except OSError as e:
                    print(f"  ! 저장 실패: {e}")


def main() -> None:
    lock = SingleInstance(default_dir())
    if not lock.acquire(wait_sec=15):  # 업데이트 직후에는 이전 버전이 끝날 때까지 기다린다
        print("  Chain Alarm이 이미 실행 중입니다. 작업 표시줄에서 기존 창을 찾아 주세요.")
        input("  Enter를 누르면 닫힙니다.")
        return
    try:
        store = Store(default_dir())
        try:
            store.load()
        except StoreReadError as e:
            print(f"  ! {e}\n  다른 프로그램이 파일을 사용 중인지 확인한 뒤 다시 실행하세요.")
            input("  Enter를 누르면 닫힙니다.")
            return
        App(store).run()
    finally:
        lock.release()
