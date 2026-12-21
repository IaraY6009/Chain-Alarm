"""알람 창: 대기 중인 알람 중 가장 오래된 것을 맨 위에 띄운다. 응답(완료/미루기)해야 닫힌다."""
from __future__ import annotations

import ctypes
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk
from typing import Callable

from ..controller import AlarmController
from ..schedule import Ring
from .common import center


class FLASHWINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]


FLASHW_ALL, FLASHW_TIMERNOFG = 0x3, 0xC


def flash(win: tk.Misc) -> None:
    """작업 표시줄 단추를 창이 앞으로 올 때까지 깜박인다."""
    try:
        hwnd = int(win.wm_frame(), 16)
        info = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, FLASHW_ALL | FLASHW_TIMERNOFG, 0, 0)
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except (OSError, ValueError, AttributeError, tk.TclError):
        pass


class RingWindow(tk.Toplevel):
    never_blocked = True  # 모달 창이 이 창의 입력을 막지 않게 한다(common.modal 참고)

    def __init__(self, parent: tk.Misc, controller: AlarmController, on_change: Callable[[], None]):
        super().__init__(parent)
        self.withdraw()
        self.controller, self.on_change = controller, on_change
        self.ring: Ring | None = None
        self.title("알람")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        f = ttk.Frame(self, padding=(30, 18))
        f.pack(fill="both", expand=True)
        self.time_label = ttk.Label(f, text="", style="Time.TLabel", anchor="center")
        self.time_label.pack(fill="x")
        self.name_label = ttk.Label(f, text="", style="Title.TLabel", anchor="center")
        self.name_label.pack(fill="x", pady=(2, 0))
        self.label_label = ttk.Label(f, text="", anchor="center", font=("맑은 고딕", 13))
        self.label_label.pack(fill="x", pady=(4, 0))
        self.pending_label = ttk.Label(f, text="", style="Hint.TLabel", anchor="center")
        self.pending_label.pack(fill="x", pady=(6, 0))
        self.complete_btn = ttk.Button(f, text="완료", style="Big.TButton", command=self.complete)
        self.complete_btn.pack(fill="x", pady=(12, 8), ipady=4)
        sf = ttk.Frame(f)
        sf.pack()
        ttk.Label(sf, text="미루기").pack(side="left")
        self.snooze_var = tk.StringVar(value="5")
        ttk.Spinbox(sf, from_=1, to=30, width=4, textvariable=self.snooze_var).pack(side="left", padx=4)
        ttk.Label(sf, text="분").pack(side="left")
        self.snooze_btn = ttk.Button(sf, text="미루기", command=self.snooze)
        self.snooze_btn.pack(side="left", padx=(8, 0))
        self.hint_label = ttk.Label(f, text="", style="Error.TLabel", anchor="center")
        self.hint_label.pack(fill="x", pady=(8, 0))
        self.minsize(340, 0)

    def refresh(self) -> None:
        """현재 알람을 보여 준다. 대기 알람이 없으면 숨긴다."""
        r = self.controller.current()
        if r is None:
            self.ring = None
            self.withdraw()
            self._restore_grab()
            return
        self._release_grab()
        if r != self.ring:
            self.ring = r
            name, label, _, snooze = self.controller.label(r)
            self.time_label.config(text=r.when.strftime("%H:%M"))
            self.name_label.config(text=f"[{name}]")
            self.label_label.config(text=label)
            self.snooze_var.set(str(snooze // 60))
            self.hint_label.config(text="")
        more = self.controller.pending_count() - 1
        self.pending_label.config(text=f"대기 중인 알람 {more}개 더" if more > 0 else "")
        if self.state() != "normal":
            center(self)
            self.deiconify()
            flash(self)
        self.attributes("-topmost", True)
        self.lift()
        try:
            self.focus_force()
        except tk.TclError:
            pass

    def _release_grab(self) -> None:
        """편집 창 같은 모달 창이 입력을 잡고 있으면 알람 창 단추가 눌리지 않으므로 잠시 풀어 둔다."""
        g = self.grab_current()
        if g is not None and g is not self:
            self._grabbed = g
            g.grab_release()

    def _restore_grab(self) -> None:
        g, self._grabbed = getattr(self, "_grabbed", None), None
        if g is not None:
            try:
                if g.winfo_exists():
                    g.grab_set()
            except tk.TclError:
                pass

    def on_close(self) -> None:
        self.hint_label.config(text="완료 또는 미루기를 눌러 주세요.")

    def complete(self) -> None:
        if self.ring is not None:
            self.controller.complete(self.ring)
        self._after_answer()

    def snooze(self) -> None:
        if self.ring is None:
            return self._after_answer()
        try:
            minutes = int(self.snooze_var.get().strip())
            self.controller.snooze(self.ring, minutes * 60)
        except ValueError:
            self.hint_label.config(text="미루기 시간은 1~30분이어야 합니다.")
            return
        self._after_answer()

    def _after_answer(self) -> None:
        self.ring = None
        self.refresh()
        self.on_change()
