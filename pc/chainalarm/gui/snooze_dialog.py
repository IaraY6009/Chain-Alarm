"""다시 울림(미루기) 시간 창: 분·초 직접 입력 + 빠른 단추."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..text import parse_snooze
from . import theme, widgets

PRESETS = (60, 300, 600, 900, 1800)


class SnoozeDialog(widgets.DialogBase):
    def __init__(self, parent: tk.Misc, sec: int, on_ok: Callable[[int], None]):
        super().__init__(parent, "다시 울림", 400, 360)
        self.on_ok = on_ok
        p = self.page
        p.add_text("다시 울림 간격", 15, bold=True)
        p.add_text("1분~30분 사이로 정하세요. 직접 입력할 수 있습니다.", 9, fill=theme.SUB)
        card = p.add_card()
        row = tk.Frame(card, bg=theme.CARD)
        row.pack(pady=theme.d(8))
        self.min_var = tk.StringVar(master=self, value=str(sec // 60))
        self.sec_var = tk.StringVar(master=self, value=str(sec % 60))
        e = widgets.entry(row, self.min_var, width=4, size=18, justify="center")
        e.pack(side="left")
        widgets.label(row, "분", 14).pack(side="left", padx=(theme.d(4), theme.d(14)))
        widgets.entry(row, self.sec_var, width=4, size=18, justify="center").pack(side="left")
        widgets.label(row, "초", 14).pack(side="left", padx=(theme.d(4), theme.d(0)))
        pr = tk.Frame(card, bg=theme.CARD)
        pr.pack(pady=(theme.d(4), theme.d(8)))
        for s in PRESETS:
            widgets.PillButton(pr, f"{s // 60}분", lambda s=s: self.preset(s), kind="plain").pack(side="left", padx=theme.d(2))
        self.error_label = widgets.label(card, "", 10, fg=theme.ERROR)
        self.error_label.pack()
        self.add_buttons("확인", self.ok)
        self.bind("<Return>", lambda _e: self.ok())
        self.finish_open(parent)
        e.focus_set()
        e.select_range(0, "end")

    def preset(self, sec: int) -> None:
        self.min_var.set(str(sec // 60))
        self.sec_var.set(str(sec % 60))
        self.error_label.config(text="")

    def ok(self) -> None:
        try:
            sec = parse_snooze(self.min_var.get(), self.sec_var.get())
        except ValueError as e:
            self.error_label.config(text=str(e))
            return
        self.destroy()
        self.on_ok(sec)
