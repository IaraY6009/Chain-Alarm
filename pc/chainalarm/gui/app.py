"""GUI 앱 연결: 루트 창, 알람 창, 트레이, 업데이트, 시작/종료 순서.

다른 스레드(엔진, 트레이, 창 보이기 신호, 업데이트)는 tk를 직접 만지지 않고 notify()로 메인 스레드를 깨운다.
메인 스레드의 처리기는 컨트롤러와 요청 플래그를 읽어 화면을 맞춘다(폴링 없음).
"""
from __future__ import annotations

import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import messagebox

from .. import __version__, errlog, settings, updater, winsys
from ..controller import AlarmController
from ..instance import SingleInstance
from ..sound import Preview
from ..store import Store, StoreReadError, default_dir
from ..text import format_time
from ..tray import Tray, icon_path
from .common import setup_style
from .main_window import MainWindow
from .ring_window import RingWindow
from .sound_screen import SoundScreen
from .tutorial import TutorialWindow
from .sound_screen import display as sound_display

EVENT = "<<ChainAlarm>>"


class GuiApp:
    def __init__(self, store: Store, start_hidden: bool, player=None, use_tray: bool = True,
                 check_updates: bool = True):
        self.store = store
        self.start_hidden = start_hidden
        self.check_updates = check_updates
        self.update_rel: updater.Release | None = None
        self._flags: set[str] = set()
        self._flag_lock = threading.Lock()
        self._update_error: str | None = None
        self._updating = False
        self._closed = False
        self._prompted = False  # 첫 표시 안내(튜토리얼·시작 프로그램 고지)를 이번 실행에서 처리했는지
        self.tutorial: TutorialWindow | None = None
        self.settings = settings.load(store.dir)

        self.root = tk.Tk()
        self.root.withdraw()
        setup_style(self.root)
        try:
            self.root.iconbitmap(default=str(icon_path()))
        except tk.TclError:
            pass
        self.root.report_callback_exception = self._report
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.bind(EVENT, lambda _e: self._handle())
        self.root.bind("<Map>", self._on_map)

        # 확인/안내 창(테스트에서 바꿔 끼울 수 있게 속성으로 둔다)
        self.confirm = lambda title, text: messagebox.askyesno(title, text, parent=self._dialog_parent())
        self.info = lambda title, text: messagebox.showinfo(title, text, parent=self._dialog_parent())
        self.error = lambda title, text: messagebox.showerror(title, text, parent=self._dialog_parent())

        self.controller = AlarmController(store, self.notify, player=player)
        self.preview = Preview()
        self.main = MainWindow(self.root, self)
        self.ring = RingWindow(self.root, self.controller, self.data_changed)
        self.tray = Tray(lambda: self._request("show"), lambda: self._request("quit"),
                         "Chain Alarm") if use_tray else None

    # ---- 스레드 사이 ----

    def notify(self) -> None:
        """아무 스레드에서나: 메인 스레드에 처리할 일이 있다고 알린다."""
        if self._closed:
            return
        try:
            self.root.event_generate(EVENT, when="tail")
        except (RuntimeError, tk.TclError):
            pass  # mainloop 시작 전/종료 중: start()가 예약한 첫 처리 또는 종료로 정리된다

    def _request(self, flag: str) -> None:
        with self._flag_lock:
            self._flags.add(flag)
        self.notify()

    def _take_flags(self) -> set[str]:
        with self._flag_lock:
            out, self._flags = self._flags, set()
        return out

    def _handle(self) -> None:
        """메인 스레드: 알림을 처리한다."""
        if self._closed:
            return
        flags = self._take_flags()
        if "update_done" in flags:
            self._finish_update()
            return
        if "show" in flags:
            self.show()
        self.ring.refresh()
        missed = self.controller.take_missed()
        if missed:
            self.main.add_missed(missed)
            if self.tray:
                self.tray.balloon("Chain Alarm", f"놓친 알람 {len(missed)}개")
        if "update_checked" in flags:
            self._after_check(manual="manual_check" in flags)
        self.data_changed()
        if "quit" in flags:
            self.confirm_quit()

    # ---- 시작/표시 ----

    def start(self) -> None:
        if self.tray:
            self.tray.start()
        self.controller.start()
        if self.check_updates:
            threading.Thread(target=self._check_update, args=(False,), daemon=True).start()
        if not self.start_hidden:
            self.show()
        for p in self.store.recovered:
            messagebox.showwarning("Chain Alarm", f"저장 파일이 손상되어 백업하고 새로 시작했습니다:\n{p}")
        if self.store.data_readonly:
            messagebox.showwarning("Chain Alarm", "저장 파일이 손상되었고 백업도 만들 수 없어, 이번 실행의 "
                                   f"템플릿 변경은 저장되지 않습니다:\n{self.store.dir / 'data.json'}")
        self.root.after_idle(self._handle)  # mainloop 전에 도착한 알림(응답 없이 끝난 알람 등)을 처리
        self.data_changed()

    def run(self) -> None:
        self.start()
        self.root.mainloop()

    def show(self) -> None:
        self.root.deiconify()
        if self.root.state() == "iconic":
            self.root.state("normal")
        self.root.lift()
        try:
            self.root.focus_force()
        except tk.TclError:
            pass
        self.main.refresh()
        if not self._prompted:
            self._prompted = True
            self.root.after_idle(self._first_show_prompts)

    def _first_show_prompts(self) -> None:
        """처음 창이 보일 때 한 번: 튜토리얼(본 적 없으면) -> 시작 프로그램 고지(아직 안 했으면)."""
        if self._closed:
            return
        if not self.settings.get("tutorial_shown"):
            self.open_tutorial(after=self._autostart_notice)
        else:
            self._autostart_notice()

    def _autostart_notice(self) -> None:
        if self._closed or self.settings.get("autostart_notice_shown"):
            return
        if not (self.can_autostart() and self.autostart_enabled()):
            return
        self.settings["autostart_notice_shown"] = True
        self._save_settings()
        self.info("시작 프로그램", "Chain Alarm은 PC를 켤 때 자동으로 실행되도록 Windows 시작 프로그램에 "
                  "등록되었습니다.\n알람이 제때 울리려면 켜 두는 것을 권장합니다.\n\n"
                  "⋮ 메뉴 > 'Windows 시작 시 실행'에서 끌 수 있습니다.")

    def _on_map(self, e) -> None:
        if e.widget is self.root:
            self.main.refresh()

    def on_close(self) -> None:
        """창 닫기 = 숨기기. 알람은 계속 울린다."""
        self.root.withdraw()
        self.main.refresh()  # 숨었으므로 자동 갱신 타이머만 정리된다
        if self.tray and not self.settings.get("tray_hint_shown"):
            self.tray.balloon("Chain Alarm", "알림 영역에서 계속 실행 중입니다. 아이콘을 두 번 누르면 창이 열립니다.")
            self.settings["tray_hint_shown"] = True
            self._save_settings()

    def _dialog_parent(self):
        return self.root if self.main.visible() else None

    def sounds_access(self) -> "_ScreenSounds":
        return _ScreenSounds(self)

    def open_sounds(self) -> None:
        SoundScreen(self.root, self.store, self.preview, mode="manage", on_change=self.data_changed)

    def open_tutorial(self, after=None) -> None:
        if self.tutorial is not None and self.tutorial.winfo_exists():
            self.tutorial.lift()
            return

        def closed() -> None:
            self.tutorial = None
            if not self.settings.get("tutorial_shown"):
                self.settings["tutorial_shown"] = True
                self._save_settings()
            if after:
                after()
        self.tutorial = TutorialWindow(self.root, closed)

    def request_autostart(self, on: bool) -> None:
        """끌 때는 경고하고 동의를 받는다. 켤 때는 바로."""
        if not on and self.autostart_enabled():
            if not self.confirm("시작 프로그램", "시작 프로그램에서 빼면 PC를 켠 뒤 Chain Alarm을 직접 실행하기 "
                                "전까지 알람이 울리지 않습니다.\n그래도 끌까요?"):
                self.main.autostart_var.set(True)
                return
        self.set_autostart(on)

    def data_changed(self) -> None:
        self.main.refresh()
        if self.tray:
            nxt = self.controller.engine.next_ring_time()
            self.tray.set_tooltip(f"Chain Alarm - 다음 알람 {format_time(nxt) if nxt else '없음'}")

    def save(self) -> None:
        try:
            self.store.save()
        except OSError as e:
            messagebox.showerror("저장 실패", f"{e}\n디스크 공간이나 백신 프로그램을 확인하세요.", parent=self.root)
        self.controller.engine.wake()

    def _save_settings(self) -> None:
        try:
            settings.save(self.store.dir, self.settings)
        except OSError:
            pass

    # ---- 자동 시작 ----

    def can_autostart(self) -> bool:
        return updater.is_frozen()

    def autostart_enabled(self) -> bool:
        return self.can_autostart() and winsys.autostart_enabled()

    def set_autostart(self, on: bool) -> None:
        if not self.can_autostart():
            return
        try:
            winsys.set_autostart(on, Path(sys.executable))
        except OSError as e:
            messagebox.showerror("설정 실패", str(e), parent=self.root)
        self.main.refresh()

    # ---- 업데이트 ----

    def _check_update(self, manual: bool) -> None:
        rel = updater.check(__version__)
        if rel is not None:
            self.update_rel = rel
        if manual:
            with self._flag_lock:
                self._flags.add("manual_check")
        self._request("update_checked")

    def check_update_manual(self) -> None:
        self.main.set_status("업데이트를 확인하는 중...")
        threading.Thread(target=self._check_update, args=(True,), daemon=True).start()

    def _after_check(self, manual: bool) -> None:
        if not manual:
            return
        self.main.set_status("")
        if self.update_rel is None:
            messagebox.showinfo("업데이트", f"최신 버전입니다. (v{__version__})\n또는 확인에 실패했습니다.",
                                parent=self.root)
        else:
            self.start_update()

    def start_update(self) -> None:
        rel = self.update_rel
        if rel is None or self._updating:
            return
        if not updater.is_frozen():
            messagebox.showinfo("업데이트", f"새 버전 v{rel.version}이 있습니다.\n"
                                "소스로 실행 중이므로 git pull로 업데이트하세요.", parent=self.root)
            return
        if not messagebox.askyesno("업데이트", f"v{rel.version}으로 업데이트하고 다시 시작할까요?", parent=self.root):
            return
        self._updating = True
        self.main.set_update_busy(True)
        self.main.set_status("내려받는 중... (내려받는 동안에도 알람은 울립니다)")
        threading.Thread(target=self._do_update, args=(rel,), daemon=True).start()

    def _do_update(self, rel: updater.Release) -> None:
        try:
            self.controller.apply_update(rel, Path(sys.executable))
            self._update_error = None
        except Exception as e:  # noqa: BLE001 - 실패를 화면에 알리고 계속 실행
            self._update_error = str(e) or e.__class__.__name__
        self._request("update_done")

    def _finish_update(self) -> None:
        self._updating = False
        if self._update_error is None:
            # 새 버전이 이미 실행됐다. 엔진은 멈췄고 저장도 끝났으므로 저장 없이 바로 끝낸다
            self.shutdown(save=False)
            return
        self.main.set_update_busy(False)
        self.main.set_status("")
        messagebox.showerror("업데이트 실패", self._update_error, parent=self.root)

    # ---- 종료 ----

    def confirm_quit(self) -> None:
        if self._closed:
            return
        parent = self.root if self.main.visible() else None
        if messagebox.askyesno("종료", "종료하면 알람이 울리지 않습니다. 종료할까요?", parent=parent):
            self.shutdown()

    def shutdown(self, save: bool = True) -> None:
        """엔진 정지 -> 소리 정지 -> 트레이 제거 -> 저장 -> 창 닫기."""
        if self._closed:
            return
        self._closed = True
        self.controller.stop()
        self.preview.stop()
        if self.tray:
            self.tray.stop()
        if save:
            try:
                self.store.save()
            except OSError as e:
                messagebox.showerror("저장 실패", f"{e}\n디스크 공간이나 백신 프로그램을 확인하세요.")
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _report(self, exc, val, tb) -> None:
        text = "".join(traceback.format_exception(exc, val, tb))
        errlog.append(self.store.dir, text)
        try:
            messagebox.showerror("오류", f"문제가 발생했습니다: {val}\n자세한 내용은 error.log에 기록했습니다.\n"
                                 f"{self.store.dir / 'error.log'}", parent=self.root)
        except tk.TclError:
            pass


class _ScreenSounds:
    """편집 창이 쓰는 알람음 표시·고르기(알람음 화면을 고르기 모드로 연다)."""

    def __init__(self, app: GuiApp):
        self.app = app

    def display(self, name: str | None) -> str:
        return sound_display(name)

    def pick(self, parent: tk.Misc, selected: str | None, on_pick, on_renamed=None) -> None:
        SoundScreen(parent, self.app.store, self.app.preview, mode="pick", selected=selected, on_pick=on_pick,
                    on_change=self.app.data_changed, on_renamed=on_renamed)


def _error_box(text: str) -> None:
    r = tk.Tk()
    r.withdraw()
    messagebox.showerror("Chain Alarm", text, parent=r)
    r.destroy()


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    winsys.enable_dpi()
    frozen = updater.is_frozen()
    exe = Path(sys.executable)
    if frozen:
        winsys.wait_for_old_exit(exe)  # v1.0.0에서 업데이트 직후: 옛 프로세스의 마지막 저장이 끝날 때까지
        updater.cleanup_old(exe)
    dir = default_dir()
    dir.mkdir(parents=True, exist_ok=True)
    lock = SingleInstance(dir)
    if not lock.acquire(0):
        winsys.signal_show()  # 이미 실행 중이면 그 창을 앞으로
        if not lock.acquire(15):  # 업데이트 직후라면 옛 버전이 끝날 때까지 기다린다
            return
    stop_listen = None
    try:
        store = Store(dir)
        try:
            store.load()
        except StoreReadError as e:
            _error_box(f"{e}\n다른 프로그램이 파일을 사용 중인지 확인한 뒤 다시 실행하세요.")
            return
        if frozen:
            st = settings.load(dir)
            try:
                if not st.get("autostart_initialized"):
                    winsys.set_autostart(True, exe)
                    st["autostart_initialized"] = True
                    settings.save(dir, st)
                else:
                    winsys.refresh_autostart(exe)
            except OSError as e:
                errlog.append(dir, f"자동 시작 설정 실패: {e}")
        app = GuiApp(store, start_hidden="--tray" in argv)
        try:
            stop_listen = winsys.listen_show(lambda: app._request("show"))
        except OSError as e:
            errlog.append(dir, f"창 보이기 신호 대기 실패: {e}")
        app.run()
        app.shutdown()  # 창이 다른 이유로 닫힌 경우에도 정리(이미 끝났으면 아무것도 안 함)
    finally:
        if stop_listen:
            stop_listen()
        lock.release()
