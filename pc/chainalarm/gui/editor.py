"""템플릿 추가/수정 창(모달). 값 해석과 저장 규칙은 editing.py가 맡는다."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from tkinter import ttk
from typing import Callable

from ..editing import Draft, StepDraft, default_enable
from ..model import TYPE_NAMES, TYPES
from ..text import DAY_NAMES, parse_duration
from .common import center, display_to_sound, modal, sound_to_display


def _int_field(s: str, lo: int, hi: int, what: str) -> int:
    try:
        v = int(s.strip())
    except ValueError:
        v = None
    if v is None or not lo <= v <= hi:
        raise ValueError(f"{what}은(는) {lo}~{hi} 사이 숫자로 입력하세요.")
    return v


class StepDialog(tk.Toplevel):
    """체인 알람 하나(간격, 이름, 알람음)를 입력받는 작은 창."""

    def __init__(self, parent: tk.Misc, step: StepDraft, sound_values: list[str],
                 on_ok: Callable[[StepDraft], None], title: str):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self.step, self.on_ok = step, on_ok
        f = ttk.Frame(self, padding=14)
        f.pack(fill="both", expand=True)
        self.dur_var = tk.StringVar(value=step.duration)
        self.label_var = tk.StringVar(value=step.label)
        self.sound_var = tk.StringVar(value=sound_to_display(step.sound))
        ttk.Label(f, text="간격").grid(row=0, column=0, sticky="w", pady=3)
        e = ttk.Entry(f, textvariable=self.dur_var, width=18)
        e.grid(row=0, column=1, sticky="we", pady=3)
        ttk.Label(f, text="예: 30m, 1h30m, 90s, 1:30:00", style="Hint.TLabel").grid(row=1, column=1, sticky="w")
        ttk.Label(f, text="알람 이름").grid(row=2, column=0, sticky="w", pady=3)
        ttk.Entry(f, textvariable=self.label_var, width=24).grid(row=2, column=1, sticky="we", pady=3)
        ttk.Label(f, text="알람음").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Combobox(f, textvariable=self.sound_var, values=sound_values, state="readonly",
                     width=22).grid(row=3, column=1, sticky="we", pady=3)
        self.error_label = ttk.Label(f, text="", style="Error.TLabel")
        self.error_label.grid(row=4, column=0, columnspan=2, sticky="w")
        b = ttk.Frame(f)
        b.grid(row=5, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(b, text="확인", command=self.ok).pack(side="left", padx=3)
        ttk.Button(b, text="취소", command=self.destroy).pack(side="left")
        self.bind("<Return>", lambda _e: self.ok())
        self.bind("<Escape>", lambda _e: self.destroy())
        center(self, parent)
        self.deiconify()
        modal(self, parent)
        e.focus_set()

    def ok(self) -> None:
        dur = self.dur_var.get().strip()
        try:
            parse_duration(dur)
        except ValueError as e:
            self.error_label.config(text=str(e))
            return
        self.on_ok(replace(self.step, duration=dur, label=self.label_var.get(),
                           sound=display_to_sound(self.sound_var.get())))
        self.destroy()


class EditorDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, draft: Draft, sounds: list[str], is_new: bool,
                 on_save: Callable[[Draft, bool], None]):
        super().__init__(parent)
        self.withdraw()
        self.parent, self.is_new, self.on_save = parent, is_new, on_save
        self.title("새 템플릿" if is_new else "템플릿 수정")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        extra = [s for s in [draft.anchor_sound, *(s.sound for s in draft.steps)] if s and s not in sounds]
        self.sound_values = [sound_to_display(None), *sounds, *dict.fromkeys(extra)]
        self.steps: list[StepDraft] = [replace(s) for s in draft.steps]

        body = ttk.Frame(self, padding=14)
        body.pack(fill="both", expand=True)
        body.columnconfigure(1, weight=1)

        # 종류, 이름
        self.type_var = tk.StringVar(value=draft.type)
        ttk.Label(body, text="종류").grid(row=0, column=0, sticky="w", pady=3)
        tf = ttk.Frame(body)
        tf.grid(row=0, column=1, sticky="w", pady=3)
        for t in TYPES:
            ttk.Radiobutton(tf, text=TYPE_NAMES[t], value=t, variable=self.type_var).pack(side="left", padx=(0, 10))
        self.name_var = tk.StringVar(value=draft.name)
        ttk.Label(body, text="이름").grid(row=1, column=0, sticky="w", pady=3)
        name_entry = ttk.Entry(body, textvariable=self.name_var, width=36)
        name_entry.grid(row=1, column=1, sticky="we", pady=3)

        # 시작 알람
        a = self.anchor_frame = ttk.LabelFrame(body, text="시작 알람", padding=10)
        a.grid(row=2, column=0, columnspan=2, sticky="we", pady=(8, 0))
        self.hour_var = tk.StringVar(value=f"{draft.hour:02d}")
        self.minute_var = tk.StringVar(value=f"{draft.minute:02d}")
        ttk.Label(a, text="시각").grid(row=0, column=0, sticky="w", pady=3)
        tm = ttk.Frame(a)
        tm.grid(row=0, column=1, sticky="w", pady=3)
        ttk.Spinbox(tm, from_=0, to=23, wrap=True, width=4, format="%02.0f",
                    textvariable=self.hour_var).pack(side="left")
        ttk.Label(tm, text=" 시 ").pack(side="left")
        ttk.Spinbox(tm, from_=0, to=59, wrap=True, width=4, format="%02.0f",
                    textvariable=self.minute_var).pack(side="left")
        ttk.Label(tm, text=" 분").pack(side="left")
        ttk.Label(a, text="요일").grid(row=1, column=0, sticky="w", pady=3)
        df = ttk.Frame(a)
        df.grid(row=1, column=1, sticky="w", pady=3)
        self.day_vars = [tk.BooleanVar(value=i in draft.days) for i in range(7)]
        for i, ch in enumerate(DAY_NAMES):
            ttk.Checkbutton(df, text=ch, variable=self.day_vars[i], style="Toolbutton",
                            width=3).pack(side="left", padx=1)
        ttk.Label(df, text="  (안 고르면 매일)", style="Hint.TLabel").pack(side="left")
        self.repeat_var = tk.BooleanVar(value=draft.repeat)
        ttk.Checkbutton(a, text="매주 반복 (끄면 한 번만)", variable=self.repeat_var).grid(
            row=2, column=1, sticky="w", pady=3)
        self.anchor_label_var = tk.StringVar(value=draft.anchor_label)
        ttk.Label(a, text="알람 이름").grid(row=3, column=0, sticky="w", pady=3)
        ttk.Entry(a, textvariable=self.anchor_label_var, width=30).grid(row=3, column=1, sticky="we", pady=3)
        self.anchor_sound_var = tk.StringVar(value=sound_to_display(draft.anchor_sound))
        ttk.Label(a, text="알람음").grid(row=4, column=0, sticky="w", pady=3)
        ttk.Combobox(a, textvariable=self.anchor_sound_var, values=self.sound_values, state="readonly",
                     width=28).grid(row=4, column=1, sticky="w", pady=3)

        # 체인 알람
        c = self.chain_frame = ttk.LabelFrame(body, text="체인 알람 (앞 알람 기준 간격)", padding=10)
        c.grid(row=3, column=0, columnspan=2, sticky="we", pady=(8, 0))
        cols = ("no", "dur", "label", "sound", "on")
        self.steps_tree = ttk.Treeview(c, columns=cols, show="headings", height=6, selectmode="browse")
        for col, text, w in zip(cols, ("번호", "간격", "이름", "알람음", "켜짐"), (50, 110, 160, 110, 60)):
            self.steps_tree.heading(col, text=text)
            self.steps_tree.column(col, width=w, anchor="center" if col in ("no", "on") else "w")
        self.steps_tree.grid(row=0, column=0, sticky="we")
        self.steps_tree.bind("<Double-1>", lambda _e: self.edit_step())
        sb = ttk.Frame(c)
        sb.grid(row=1, column=0, sticky="w", pady=(6, 0))
        for text, cmd in (("추가", self.add_step), ("수정", self.edit_step), ("삭제", self.delete_step),
                          ("위로", lambda: self.move_step(-1)), ("아래로", lambda: self.move_step(1)),
                          ("켜기/끄기", self.toggle_step)):
            ttk.Button(sb, text=text, command=cmd, width=8).pack(side="left", padx=(0, 4))

        # 미루기, 바로 켜기
        self.snooze_var = tk.StringVar(value=str(draft.snooze_sec // 60))
        sf = ttk.Frame(body)
        sf.grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Label(sf, text="미루기 기본 시간").pack(side="left")
        ttk.Spinbox(sf, from_=1, to=30, width=4, textvariable=self.snooze_var).pack(side="left", padx=4)
        ttk.Label(sf, text="분").pack(side="left")
        self.enable_var = tk.BooleanVar(value=default_enable(draft.type))
        self._enable_touched = False
        if is_new:
            ttk.Checkbutton(body, text="저장하고 바로 켜기", variable=self.enable_var,
                            command=self._touch_enable).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.error_label = ttk.Label(body, text="", style="Error.TLabel", wraplength=520)
        self.error_label.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        bf = ttk.Frame(body)
        bf.grid(row=7, column=0, columnspan=2, sticky="e", pady=(8, 0))
        ttk.Button(bf, text="저장", command=self.save).pack(side="left", padx=3)
        ttk.Button(bf, text="취소", command=self.destroy).pack(side="left")
        self.bind("<Escape>", lambda _e: self.destroy())

        self.type_var.trace_add("write", lambda *_: self._on_type())
        self._apply_type()
        self._refresh_steps()
        center(self, parent)
        self.deiconify()
        modal(self, parent)
        name_entry.focus_set()

    # ---- 종류 ----

    def _touch_enable(self) -> None:
        self._enable_touched = True

    def _on_type(self) -> None:
        if self.is_new and not self._enable_touched:
            self.enable_var.set(default_enable(self.type_var.get()))
        self._apply_type()
        self._refresh_steps()

    def _apply_type(self) -> None:
        t = self.type_var.get()
        if t == "dynamic_chain":
            self.anchor_frame.grid_remove()
        else:
            self.anchor_frame.grid()
        if t == "static":
            self.chain_frame.grid_remove()
        else:
            self.chain_frame.grid()

    # ---- 체인 표 ----

    def _refresh_steps(self, select: int | None = None) -> None:
        tree = self.steps_tree
        tree.delete(*tree.get_children())
        first = 2 if self.type_var.get() == "static_chain" else 1
        for i, s in enumerate(self.steps):
            tree.insert("", "end", iid=str(i), values=(
                i + first, s.duration, s.label, sound_to_display(s.sound), "켜짐" if s.enabled else "꺼짐"))
        if select is not None and 0 <= select < len(self.steps):
            tree.selection_set(str(select))
            tree.see(str(select))

    def _selected(self) -> int | None:
        sel = self.steps_tree.selection()
        return int(sel[0]) if sel else None

    def add_step(self) -> None:
        def ok(s: StepDraft) -> None:
            self.steps.append(s)
            self._refresh_steps(len(self.steps) - 1)
        StepDialog(self, StepDraft("", ""), self.sound_values, ok, "체인 알람 추가")

    def edit_step(self) -> None:
        i = self._selected()
        if i is None:
            return

        def ok(s: StepDraft) -> None:
            self.steps[i] = s
            self._refresh_steps(i)
        StepDialog(self, self.steps[i], self.sound_values, ok, "체인 알람 수정")

    def delete_step(self) -> None:
        i = self._selected()
        if i is not None:
            del self.steps[i]
            self._refresh_steps(min(i, len(self.steps) - 1))

    def move_step(self, delta: int) -> None:
        i = self._selected()
        if i is None or not 0 <= i + delta < len(self.steps):
            return
        self.steps[i], self.steps[i + delta] = self.steps[i + delta], self.steps[i]
        self._refresh_steps(i + delta)

    def toggle_step(self) -> None:
        i = self._selected()
        if i is not None:
            self.steps[i] = replace(self.steps[i], enabled=not self.steps[i].enabled)
            self._refresh_steps(i)

    # ---- 저장 ----

    def read_draft(self) -> Draft:
        return Draft(
            type=self.type_var.get(), name=self.name_var.get(),
            hour=_int_field(self.hour_var.get(), 0, 23, "시"),
            minute=_int_field(self.minute_var.get(), 0, 59, "분"),
            days=[i for i, v in enumerate(self.day_vars) if v.get()],
            repeat=self.repeat_var.get(),
            anchor_label=self.anchor_label_var.get(),
            anchor_sound=display_to_sound(self.anchor_sound_var.get()),
            steps=[replace(s) for s in self.steps],
            snooze_sec=_int_field(self.snooze_var.get(), 1, 30, "미루기 시간") * 60,
        )

    def set_error(self, msg: str) -> None:
        self.error_label.config(text=msg)

    def save(self) -> None:
        try:
            d = self.read_draft()
            self.on_save(d, bool(self.enable_var.get()) if self.is_new else False)
        except (ValueError, OSError) as e:
            self.set_error(str(e))
            return
        self.destroy()
