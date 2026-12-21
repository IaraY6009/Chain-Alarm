"""템플릿 추가/수정 창(갤럭시 알람 편집 화면 스타일). 값 해석과 저장 규칙은 editing.py가 맡는다."""
from __future__ import annotations

import tkinter as tk
from dataclasses import replace
from typing import Callable, Protocol

from ..editing import Draft, StepDraft, default_enable
from ..model import TYPE_NAMES, TYPES
from ..text import format_snooze, parse_duration
from . import theme, widgets
from .snooze_dialog import SnoozeDialog


class SoundsAccess(Protocol):
    def display(self, name: str | None) -> str: ...

    def pick(self, parent: tk.Misc, selected: str | None, on_pick: Callable[[str | None], None],
             on_renamed: Callable[[str, str | None], None] | None = None) -> None: ...


class StepDialog(widgets.DialogBase):
    """체인 알람 하나(간격, 이름, 알람음, 켜짐)를 고치는 창. 수정일 때는 위로/아래로/삭제도."""

    def __init__(self, parent: tk.Misc, step: StepDraft, sounds: SoundsAccess,
                 on_ok: Callable[[StepDraft], None], title: str,
                 on_move: Callable[[int], None] | None = None, on_delete: Callable[[], None] | None = None,
                 on_renamed: Callable[[str, str | None], None] | None = None):
        super().__init__(parent, title, 420, 520)
        self.step, self.on_ok, self.sounds, self.on_renamed = step, on_ok, sounds, on_renamed
        self.sound = step.sound
        p = self.page
        p.add_text(title, 15, bold=True)
        card = p.add_card()
        self.dur_var = tk.StringVar(master=self, value=step.duration)
        self.label_var = tk.StringVar(master=self, value=step.label)
        e = widgets.field_row(card, "앞 알람으로부터 간격", self.dur_var, "예: 10분, 1시간 30분, 90초, 1:30:00")
        widgets.field_row(card, "알람 이름", self.label_var)
        widgets.divider(card)
        self.sound_label = widgets.nav_row(card, "알람음", self._pick)
        self.enabled_switch = widgets.switch_row(card, "이 알람 울리기", step.enabled)
        self.error_label = widgets.label(card, "", 10, fg=theme.ERROR, wraplength=theme.px(self, 330), justify="left")
        self.error_label.pack(anchor="w")
        if on_move or on_delete:
            tools = tk.Frame(p)
            if on_move:
                widgets.PillButton(tools, "▲ 위로", lambda: self._do(lambda: on_move(-1)), kind="plain").pack(side="left", padx=theme.d(2))
                widgets.PillButton(tools, "▼ 아래로", lambda: self._do(lambda: on_move(1)), kind="plain").pack(side="left", padx=theme.d(2))
            if on_delete:
                widgets.PillButton(tools, "삭제", lambda: self._do(on_delete), kind="danger").pack(side="left", padx=theme.d(2))
            p.add_widget(tools, align="center")
        self._show_sound()
        self.add_buttons("확인", self.ok)
        self.bind("<Return>", lambda _e: self.ok())
        self.finish_open(parent)
        e.focus_set()

    def _do(self, f: Callable[[], None]) -> None:
        self.destroy()
        f()

    def _pick(self) -> None:
        def done(name: str | None) -> None:
            self.sound = name
            self._show_sound()
        self.sounds.pick(self, self.sound, done, self.sound_renamed)

    def sound_renamed(self, old: str, new: str | None) -> None:
        """알람음 화면에서 이름을 바꾸거나 지우면 이 창과 편집 창의 저장 전 내용도 따라간다."""
        if self.sound == old:
            self.sound = new
            self._show_sound()
        if self.on_renamed:
            self.on_renamed(old, new)

    def _show_sound(self) -> None:
        self.sound_label.config(text=self.sounds.display(self.sound) + " ›")

    def ok(self) -> None:
        dur = self.dur_var.get().strip()
        try:
            parse_duration(dur)
        except ValueError as e:
            self.error_label.config(text=str(e))
            return
        self.destroy()
        self.on_ok(replace(self.step, duration=dur, label=self.label_var.get(), sound=self.sound,
                           enabled=self.enabled_switch.get()))


class StepRow(tk.Frame):
    def __init__(self, parent, editor: "EditorDialog", i: int, s: StepDraft, number: int):
        super().__init__(parent, bg=theme.CARD, cursor="hand2")
        fg = theme.TEXT if s.enabled else theme.OFF
        left = tk.Frame(self, bg=theme.CARD)
        left.pack(side="left", fill="x", expand=True)
        a = widgets.label(left, f"+{s.duration}", 13, True, fg=fg)
        a.pack(anchor="w")
        b = widgets.label(left, f"{s.label or f'{number}번째 알람'} · {editor.sounds.display(s.sound)}", 9,
                          fg=theme.SUB)
        b.pack(anchor="w")
        self.switch = widgets.Switch(self, s.enabled, lambda on, i=i: editor.set_step_enabled(i, on))
        self.switch.pack(side="right")
        for w in (self, left, a, b):
            w.bind("<Button-1>", lambda _e, i=i: editor.edit_step(i))


class EditorDialog(widgets.DialogBase):
    def __init__(self, parent: tk.Misc, draft: Draft, sounds: SoundsAccess, is_new: bool,
                 on_save: Callable[[Draft, bool], None]):
        super().__init__(parent, "새 템플릿" if is_new else "템플릿 수정", 460, 780)
        self.parent, self.is_new, self.on_save, self.sounds = parent, is_new, on_save, sounds
        self.steps: list[StepDraft] = [replace(s) for s in draft.steps]
        self.anchor_sound = draft.anchor_sound
        self.snooze_sec = draft.snooze_sec
        self.step_rows: list[StepRow] = []
        p = self.page

        self.type_var = tk.StringVar(master=self, value=draft.type)
        p.add_widget(widgets.Segmented(p, [(t, TYPE_NAMES[t]) for t in TYPES], self.type_var))

        # 시작 알람: 큰 시각, 요일, 반복, 이름, 알람음
        a = self.anchor_frame = p.add_card()
        self.hour_var = tk.IntVar(master=self, value=draft.hour)
        self.minute_var = tk.IntVar(master=self, value=draft.minute)
        tm = tk.Frame(a, bg=theme.CARD)
        tm.pack(pady=(theme.d(6), theme.d(4)))
        self.ampm_btn = widgets.PillButton(tm, "오전", self.toggle_ampm, kind="ghost", width=theme.px(self, 64))
        self.ampm_btn.grid(row=1, column=0, padx=(theme.d(0), theme.d(6)))
        self.hour_label = self._spinner(tm, 1, self.step_hour)
        widgets.label(tm, ":", 30, True).grid(row=1, column=2, padx=theme.d(4))
        self.minute_label = self._spinner(tm, 3, self.step_minute)
        days = tk.Frame(a, bg=theme.CARD)
        days.pack(pady=(theme.d(6), theme.d(0)))
        self.day_buttons: dict[int, widgets.DayToggle] = {}
        for d in theme.DAY_ORDER:
            color = theme.SUNDAY if d == 6 else theme.SATURDAY if d == 5 else theme.TEXT
            b = widgets.DayToggle(days, theme.DAY_LETTERS[d], d in draft.days, color=color)
            b.pack(side="left", padx=theme.d(2))
            self.day_buttons[d] = b
        widgets.label(a, "요일을 고르지 않으면 매일 울립니다", 9, fg=theme.SUB).pack(pady=(theme.d(2), theme.d(6)))
        widgets.divider(a)
        self.repeat_switch = widgets.switch_row(a, "매주 반복 (끄면 한 번만)", draft.repeat)
        self.anchor_label_var = tk.StringVar(master=self, value=draft.anchor_label)
        widgets.field_row(a, "시작 알람 이름", self.anchor_label_var)
        self.sound_label = widgets.nav_row(a, "알람음", self.pick_anchor_sound)

        # 템플릿 공통
        c = p.add_card()
        self.name_var = tk.StringVar(master=self, value=draft.name)
        name_entry = widgets.field_row(c, "템플릿 이름", self.name_var)
        self.snooze_label = widgets.nav_row(c, "다시 울림", self.open_snooze)
        self.enable_var = tk.BooleanVar(master=self, value=default_enable(draft.type))
        self._enable_touched = False
        if is_new:
            self.enable_switch = widgets.switch_row(c, "저장하고 바로 켜기", self.enable_var.get(), self._touch_enable)
            self.enable_var.trace_add("write", lambda *_: self.enable_switch.set(self.enable_var.get()))

        # 체인 알람
        ch = self.chain_frame = p.add_card()
        head = tk.Frame(ch, bg=theme.CARD)
        head.pack(fill="x")
        widgets.label(head, "체인 알람", 12, True).pack(side="left")
        widgets.label(head, "앞 알람 기준 간격", 9, fg=theme.SUB).pack(side="left", padx=theme.d(6))
        widgets.IconButton(head, "+", self.add_step, font_size=16).pack(side="right")
        self.steps_box = tk.Frame(ch, bg=theme.CARD)
        self.steps_box.pack(fill="x")

        self.error = self.add_error()
        self.add_buttons("저장", self.save)

        self.type_var.trace_add("write", lambda *_: self._on_type())
        self._show_time()
        self._show_sound()
        self._show_snooze()
        self._apply_type()
        self._refresh_steps()
        self.finish_open(parent)
        name_entry.focus_set()

    # ---- 큰 시각 ----

    def _spinner(self, parent, col: int, step: Callable[[int], None]) -> tk.Label:
        widgets.IconButton(parent, "▲", lambda: step(1), size=30, font_size=10, fg=theme.SUB).grid(row=0, column=col)
        lab = widgets.label(parent, "", 30, True, cursor="sb_v_double_arrow")
        lab.grid(row=1, column=col)
        widgets.IconButton(parent, "▼", lambda: step(-1), size=30, font_size=10, fg=theme.SUB).grid(row=2, column=col)

        def wheel(e):
            step(1 if e.delta > 0 else -1)
            return "break"
        lab.bind("<MouseWheel>", wheel)
        return lab

    def step_hour(self, d: int) -> None:
        self.hour_var.set((self.hour_var.get() + d) % 24)
        self._show_time()

    def step_minute(self, d: int) -> None:
        self.minute_var.set((self.minute_var.get() + d) % 60)
        self._show_time()

    def toggle_ampm(self) -> None:
        self.step_hour(12)

    def _show_time(self) -> None:
        h = self.hour_var.get()
        self.ampm_btn.set_text("오전" if h < 12 else "오후")
        self.hour_label.config(text=str(h % 12 or 12))
        self.minute_label.config(text=f"{self.minute_var.get():02d}")

    # ---- 알람음·미루기 ----

    def pick_anchor_sound(self) -> None:
        def done(name: str | None) -> None:
            self.anchor_sound = name
            self._show_sound()
        self.sounds.pick(self, self.anchor_sound, done, self.sound_renamed)

    def sound_renamed(self, old: str, new: str | None) -> None:
        """알람음 화면에서 이름을 바꾸거나 지우면 저장 전 내용도 따라가게 한다(저장할 때 옛 이름으로 되돌리지 않게)."""
        if self.anchor_sound == old:
            self.anchor_sound = new
            self._show_sound()
        changed = False
        for i, s in enumerate(self.steps):
            if s.sound == old:
                self.steps[i] = replace(s, sound=new)
                changed = True
        if changed:
            self._refresh_steps()

    def _show_sound(self) -> None:
        self.sound_label.config(text=self.sounds.display(self.anchor_sound) + " ›")

    def open_snooze(self) -> None:
        SnoozeDialog(self, self.snooze_sec, self.set_snooze)

    def set_snooze(self, sec: int) -> None:
        self.snooze_sec = sec
        self._show_snooze()

    def _show_snooze(self) -> None:
        self.snooze_label.config(text=format_snooze(self.snooze_sec) + " ›")

    # ---- 종류 ----

    def _touch_enable(self, on: bool) -> None:
        self._enable_touched = True
        self.enable_var.set(on)

    def _on_type(self) -> None:
        if self.is_new and not self._enable_touched:
            self.enable_var.set(default_enable(self.type_var.get()))
        self._apply_type()
        self._refresh_steps()

    def _apply_type(self) -> None:
        t = self.type_var.get()
        self.page.set_visible(self.anchor_frame, t != "dynamic_chain")
        self.page.set_visible(self.chain_frame, t != "static")

    # ---- 체인 알람 ----

    def _refresh_steps(self) -> None:
        for w in self.steps_box.winfo_children():
            w.destroy()
        self.step_rows = []
        first = 2 if self.type_var.get() == "static_chain" else 1
        for i, s in enumerate(self.steps):
            widgets.divider(self.steps_box)
            row = StepRow(self.steps_box, self, i, s, i + first)
            row.pack(fill="x", pady=theme.d(6))
            self.step_rows.append(row)
        if not self.steps:
            widgets.label(self.steps_box, "+ 단추로 체인 알람을 추가하세요.", 10, fg=theme.SUB).pack(pady=theme.d(10))

    def add_step(self) -> None:
        def ok(s: StepDraft) -> None:
            self.steps.append(s)
            self._refresh_steps()
        StepDialog(self, StepDraft("", ""), self.sounds, ok, "체인 알람 추가", on_renamed=self.sound_renamed)

    def edit_step(self, i: int) -> None:
        def ok(s: StepDraft) -> None:
            self.steps[i] = s
            self._refresh_steps()

        def delete() -> None:
            del self.steps[i]
            self._refresh_steps()
        StepDialog(self, self.steps[i], self.sounds, ok, "체인 알람 수정",
                   on_move=lambda d: self.move_step(i, d), on_delete=delete, on_renamed=self.sound_renamed)

    def move_step(self, i: int, delta: int) -> None:
        j = i + delta
        if 0 <= i < len(self.steps) and 0 <= j < len(self.steps):
            self.steps[i], self.steps[j] = self.steps[j], self.steps[i]
            self._refresh_steps()

    def set_step_enabled(self, i: int, on: bool) -> None:
        self.steps[i] = replace(self.steps[i], enabled=on)
        self._refresh_steps()

    # ---- 저장 ----

    def read_draft(self) -> Draft:
        return Draft(
            type=self.type_var.get(), name=self.name_var.get(),
            hour=self.hour_var.get(), minute=self.minute_var.get(),
            days=sorted(d for d, b in self.day_buttons.items() if b.get()),
            repeat=self.repeat_switch.get(),
            anchor_label=self.anchor_label_var.get(),
            anchor_sound=self.anchor_sound,
            steps=[replace(s) for s in self.steps],
            snooze_sec=self.snooze_sec,
        )

    def set_error(self, msg: str) -> None:
        self.error.set(msg)

    def error_text(self) -> str:
        return self.error.get()

    def save(self) -> None:
        try:
            d = self.read_draft()
            self.on_save(d, bool(self.enable_var.get()) if self.is_new else False)
        except (ValueError, OSError) as e:
            self.set_error(str(e))
            return
        self.destroy()
