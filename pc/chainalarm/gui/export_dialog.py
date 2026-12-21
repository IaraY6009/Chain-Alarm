"""내보낼 템플릿을 고르는 창(모두 체크된 채로 시작)."""
from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..model import TYPE_NAMES, Template
from . import theme, widgets
from .common import center, modal


class ExportDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, templates: list[Template], on_export: Callable[[list[str]], None]):
        super().__init__(parent)
        self.withdraw()
        self.title("내보내기")
        self.on_export = on_export
        self.order = [t.id for t in templates]
        self.vars: dict[str, tk.BooleanVar] = {}
        self.checks: dict[str, widgets.CircleCheck] = {}
        self.geometry(f"{theme.px(self, 420)}x{theme.px(self, 520)}")

        page = widgets.Page(self)
        page.pack(fill="both", expand=True)
        page.add_text("내보낼 템플릿을 고르세요", 15, bold=True)
        bar = tk.Frame(page)
        self.all_btn = widgets.PillButton(bar, "전체 해제", self._toggle_all, kind="ghost")
        self.all_btn.pack(side="right")
        page.add_widget(bar)
        card = page.add_card()
        for i, t in enumerate(templates):
            if i:
                widgets.divider(card)
            var = tk.BooleanVar(master=self, value=True)
            self.vars[t.id] = var
            row = tk.Frame(card, bg=theme.CARD)
            row.pack(fill="x", pady=theme.d(6))
            chk = widgets.CircleCheck(row, True, lambda v, tid=t.id: self._set(tid, v))
            chk.pack(side="right")
            self.checks[t.id] = chk
            lab = widgets.label(row, t.name, 11, True)
            lab.pack(anchor="w")
            sub = widgets.label(row, TYPE_NAMES.get(t.type, t.type), 9, fg=theme.SUB)
            sub.pack(anchor="w")
            for w in (row, lab, sub):
                w.bind("<Button-1>", lambda _e, c=chk: c.set_and_notify(not c.get()))
            var.trace_add("write", lambda *_a, tid=t.id: self._sync(tid))
        btns = tk.Frame(page)
        widgets.PillButton(btns, "취소", self.destroy, kind="plain", width=theme.px(self, 120)).pack(side="left", expand=True)
        self.export_btn = widgets.PillButton(btns, "내보내기", self._export, width=theme.px(self, 120))
        self.export_btn.pack(side="left", expand=True)
        page.add_widget(btns)
        self._sync(None)
        center(self, parent)
        self.deiconify()
        modal(self, parent)

    def _set(self, tid: str, v: bool) -> None:
        self.vars[tid].set(v)

    def _sync(self, tid: str | None) -> None:
        if tid is not None:
            self.checks[tid].set(self.vars[tid].get())
        n = len(self.selected())
        self.export_btn.config_state(n > 0)
        self.export_btn.set_text(f"내보내기 ({n})" if n else "내보내기")
        self.all_btn.set_text("전체 해제" if n == len(self.vars) else "전체 선택")

    def selected(self) -> list[str]:
        return [i for i in self.order if self.vars[i].get()]

    def set_all(self, on: bool) -> None:
        for v in self.vars.values():
            v.set(on)

    def _toggle_all(self) -> None:
        self.set_all(len(self.selected()) != len(self.vars))

    def _export(self) -> None:
        ids = self.selected()
        if not ids:
            return
        self.destroy()
        self.on_export(ids)
