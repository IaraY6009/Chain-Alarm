"""알람 창: 대기 중인 알람 중 가장 오래된 것을 맨 위에 띄운다. 응답(완료/미루기)해야 닫힌다."""
from __future__ import annotations

import ctypes
import tkinter as tk
from ctypes import wintypes
from typing import Callable

from ..controller import AlarmController
from ..schedule import Ring
from ..model import SNOOZE_MAX_SEC, SNOOZE_MIN_SEC
from ..text import ampm, parse_snooze
from . import theme, widgets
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
    CLICK_HOLD = 0.8  # 창이 뜨거나 알람이 바뀐 직후 이 시간(초) 동안의 클릭은 무시(다른 일을 하다 잘못 눌러 끄지 않게)

    def __init__(self, parent: tk.Misc, controller: AlarmController, on_change: Callable[[], None]):
        super().__init__(parent)
        self.withdraw()
        self.controller, self.on_change = controller, on_change
        self.ring: Ring | None = None
        self._default_sec = 300
        self.title("알람")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.geometry(f"{theme.px(self, 400)}x{theme.px(self, 560)}")

        p = self.page = widgets.Page(self, gradient=theme.RING_GRADIENT)
        p.pack(fill="both", expand=True)
        p.add_space(34)
        self.time_label = p.add_text("", 40, bold=True, fill="#FFFFFF")
        p.add_space(6)
        self.name_label = p.add_text("", 15, bold=True, fill=theme.RING_NAME)
        self.label_label = p.add_text("", 21, bold=True, fill="#FFFFFF")
        self.pending_label = p.add_text("", 10, fill="#C9D6EA")
        p.add_space(18)

        sf = tk.Frame(p)
        white = "#FFFFFF"
        widgets.label(sf, "다시 울림", 11, fg=white).pack(side="left", padx=(theme.d(0), theme.d(6)))
        self.minus_btn = widgets.IconButton(sf, "−", lambda: self.adjust(-60), fg=white, size=34)
        self.minus_btn.pack(side="left")
        self.min_var = tk.StringVar(master=self, value="5")
        self.sec_var = tk.StringVar(master=self, value="0")
        widgets.entry(sf, self.min_var, width=3, size=14, justify="center").pack(side="left")
        widgets.label(sf, "분", 11, fg=white).pack(side="left", padx=(theme.d(3), theme.d(6)))
        widgets.entry(sf, self.sec_var, width=3, size=14, justify="center").pack(side="left")
        widgets.label(sf, "초", 11, fg=white).pack(side="left", padx=(theme.d(3), theme.d(0)))
        self.plus_btn = widgets.IconButton(sf, "+", lambda: self.adjust(60), fg=white, size=34)
        self.plus_btn.pack(side="left")
        p.add_widget(sf, align="center")
        self.snooze_btn = widgets.PillButton(p, "미루기", self.snooze, kind="glass", big=True)
        p.add_widget(self.snooze_btn)
        self.complete_btn = widgets.PillButton(p, "완료", self.complete, kind="yellow", big=True)
        p.add_widget(self.complete_btn)
        self.hint_label = self.error_label = p.add_text("", 10, bold=True, fill="#FF9E9E")

    def refresh(self) -> None:
        """현재 알람을 보여 준다. 대기 알람이 없으면 숨긴다."""
        r = self.controller.current()
        if r is None:
            self.ring = None
            self.withdraw()
            self._restore_grab()
            return
        self._release_grab()
        if r != self.ring or self.state() != "normal":
            for b in (self.snooze_btn, self.complete_btn):
                b.hold_clicks(self.CLICK_HOLD)
        if r != self.ring:
            self.ring = r
            name, label, _, snooze = self.controller.label(r)
            a, hm = ampm(r.when.hour, r.when.minute)
            self.time_label.set(f"{a} {hm}")
            self.name_label.set(name)
            self.label_label.set(label)
            self._default_sec = snooze
            self._set_fields(snooze)
            self.hint_label.set("")
        more = self.controller.pending_count() - 1
        self.pending_label.set(f"대기 중인 알람 {more}개 더" if more > 0 else "")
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

    def _set_fields(self, sec: int) -> None:
        self.min_var.set(str(sec // 60))
        self.sec_var.set(str(sec % 60))

    def adjust(self, delta: int) -> None:
        """−/+: 1분씩, 1분~30분 안에서만."""
        try:
            cur = parse_snooze(self.min_var.get(), self.sec_var.get())
        except ValueError:
            cur = self._default_sec
        self._set_fields(min(SNOOZE_MAX_SEC, max(SNOOZE_MIN_SEC, cur + delta)))
        self.hint_label.set("")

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
        self.hint_label.set("완료 또는 미루기를 눌러 주세요.")

    def complete(self) -> None:
        if self.ring is not None:
            self.controller.complete(self.ring)
        self._after_answer()

    def snooze(self) -> None:
        if self.ring is None:
            return self._after_answer()
        try:
            sec = parse_snooze(self.min_var.get(), self.sec_var.get())
            self.controller.snooze(self.ring, sec)
        except ValueError as e:
            self.hint_label.set(str(e))
            return
        self._after_answer()

    def _after_answer(self) -> None:
        self.ring = None
        self.refresh()
        self.on_change()
