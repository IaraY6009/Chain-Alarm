"""알람음 화면(고르기 + 관리): 스크롤 목록, 미리 듣기, 추가, 이름 바꾸기, 삭제, 순서 바꾸기."""
from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog
from typing import Callable

from .. import soundlib
from ..sound import ensure_default
from ..store import Store
from . import theme, widgets

DEFAULT_NAME = "기본 알람음"


def display(name: str | None) -> str:
    return DEFAULT_NAME if name is None else name


class SoundScreen(widgets.DialogBase):
    def __init__(self, parent: tk.Misc, store: Store, preview, mode: str = "manage", selected: str | None = None,
                 on_pick: Callable[[str | None], None] | None = None, on_change: Callable[[], None] | None = None,
                 confirm: Callable[[str, str], bool] | None = None,
                 ask_name: Callable[[str, str], str | None] | None = None,
                 on_renamed: Callable[[str, str | None], None] | None = None):
        super().__init__(parent, "알람음", 440, 640)
        self.store, self.preview, self.mode = store, preview, mode
        self.selected, self.on_pick, self.on_change = selected, on_pick, on_change
        self.on_renamed = on_renamed  # (옛 이름, 새 이름 또는 삭제면 None): 저장 안 한 편집 내용도 따라가게
        self.confirm = confirm or (lambda title, text: messagebox.askyesno(title, text, parent=self))
        self.ask_name = ask_name or (lambda title, initial: simpledialog.askstring(
            title, "새 이름(확장자 제외):", initialvalue=initial, parent=self))
        self.edit_mode = False
        self._poll: str | None = None
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda _e: self.close())

        p = self.page
        head = tk.Frame(p)
        widgets.label(head, "알람음", 18, True, bg=theme.BG_TOP).pack(side="left")
        self.edit_btn = widgets.PillButton(head, "편집", self.toggle_edit, kind="ghost")
        self.edit_btn.pack(side="right")
        widgets.IconButton(head, "+", self.add_dialog, font_size=18).pack(side="right")
        p.add_widget(head)
        self.hint = p.add_text("", 9, fill=theme.SUB, align="left")
        self.card = p.add_card()
        self.error = p.add_text("", 10, fill=theme.ERROR)
        if mode == "pick":
            self.add_buttons("선택", lambda: self.choose(self.selected))
        else:
            inner = tk.Frame(self.bottom, bg=theme.BG_BOTTOM)
            inner.pack(fill="x", padx=theme.px(self, 16), pady=theme.px(self, 12))
            widgets.PillButton(inner, "닫기", self.close, kind="plain", bg=theme.BG_BOTTOM).pack(fill="x")
        self.refresh()
        self.finish_open(parent)

    # ---- 목록 ----

    def names(self) -> list[str | None]:
        return [None, *soundlib.ordered(self.store)]

    def refresh(self) -> None:
        for w in self.card.winfo_children():
            w.destroy()
        self.play_btns: dict[str | None, widgets.IconButton] = {}
        self.hint.set("▲▼로 순서를 바꾸고, 이름을 바꾸거나 지울 수 있습니다." if self.edit_mode
                      else ("알람음을 고른 뒤 [선택]을 누르세요. ▶로 미리 들을 수 있습니다." if self.mode == "pick"
                            else "+ 로 소리 파일(wav, mp3 등)을 추가합니다. ▶로 미리 들을 수 있습니다."))
        names = self.names()
        for i, n in enumerate(names):
            if i:
                widgets.divider(self.card)
            row = tk.Frame(self.card, bg=theme.CARD)
            row.pack(fill="x", pady=theme.d(4))
            if self.mode == "pick" and not self.edit_mode:
                r = widgets.Radio(row, n == self.selected, lambda _v, n=n: self._select(n))
                r.pack(side="left", padx=(theme.d(0), theme.d(8)))
            lab = widgets.label(row, display(n), 11, n is None)
            lab.pack(side="left")
            if self.edit_mode and n is not None:
                widgets.PillButton(row, "삭제", lambda n=n: self.do_delete_ask(n), kind="danger").pack(side="right")
                widgets.PillButton(row, "이름", lambda n=n: self.rename(n), kind="plain").pack(side="right", padx=theme.d(4))
                widgets.IconButton(row, "▼", lambda n=n: self.move(n, 1), size=30, font_size=10,
                                   fg=theme.SUB).pack(side="right")
                widgets.IconButton(row, "▲", lambda n=n: self.move(n, -1), size=30, font_size=10,
                                   fg=theme.SUB).pack(side="right")
            elif not self.edit_mode:
                b = widgets.IconButton(row, "▶", lambda n=n: self.toggle_preview(n), size=32, font_size=11,
                                       fg=theme.ACCENT)
                b.pack(side="right")
                self.play_btns[n] = b
                if self.mode == "pick":
                    for w in (row, lab):
                        w.bind("<Button-1>", lambda _e, n=n: self._select(n))
        if len(names) == 1:
            widgets.label(self.card, "추가한 알람음이 없습니다. 오른쪽 위 + 를 눌러 추가하세요.", 10,
                          fg=theme.SUB).pack(pady=theme.d(10))
        self._sync_play()

    def _select(self, name: str | None) -> None:
        self.selected = name
        self.refresh()

    def set_error(self, text: str) -> None:
        self.error.set(text)

    def error_text(self) -> str:
        return self.error.get()

    def toggle_edit(self) -> None:
        self.edit_mode = not self.edit_mode
        self.edit_btn.set_text("완료" if self.edit_mode else "편집")
        self.preview.stop()
        self.set_error("")
        self.refresh()

    def _changed(self) -> None:
        self.refresh()
        if self.on_change:
            self.on_change()

    # ---- 고르기 ----

    def choose(self, name: str | None) -> None:
        self.close()
        if self.on_pick:
            self.on_pick(name)

    def close(self) -> None:
        self.destroy()

    def destroy(self) -> None:
        """어떤 길로 닫혀도(X, Esc, 취소, 선택) 미리 듣기를 멈춘다."""
        self.preview.stop()
        if self._poll is not None:
            self.after_cancel(self._poll)
            self._poll = None
        super().destroy()

    # ---- 미리 듣기 ----

    def _path(self, name: str | None) -> Path:
        return ensure_default(self.store.sounds_dir) if name is None else self.store.sounds_dir / name

    def toggle_preview(self, name: str | None) -> None:
        fname = self._path(name).name
        if self.preview.playing == fname and self.preview.is_playing():
            self.preview.stop()
        else:
            self.preview.play(self._path(name))
        self._sync_play()

    def _sync_play(self) -> None:
        """재생 중인 줄은 ■, 나머지는 ▶. 재생 중일 때만 0.5초마다 끝났는지 본다."""
        if self._poll is not None:
            self.after_cancel(self._poll)
            self._poll = None
        playing = self.preview.playing if self.preview.is_playing() else None
        for n, b in self.play_btns.items():
            b.set_glyph("■" if playing is not None and self._path(n).name == playing else "▶")
        if playing is not None:
            self._poll = self.after(500, self._sync_play)

    # ---- 관리 ----

    def _retry(self, f: Callable[[], object]):
        """재생 중이라 파일을 못 바꾸면 미리 듣기를 멈추고 한 번 더 시도한다."""
        try:
            return f()
        except soundlib.SoundBusyError:
            self.preview.stop()
            return f()

    def rename(self, name: str) -> None:
        new = self.ask_name("이름 바꾸기", Path(name).stem)
        if new is not None:
            self.do_rename(name, new)

    def do_rename(self, name: str, stem: str) -> None:
        try:
            new = self._retry(lambda: soundlib.rename(self.store, name, stem))
        except ValueError as e:
            self.set_error(str(e))
            return
        if self.selected == name:
            self.selected = new
        self.set_error("")
        if self.on_renamed:
            self.on_renamed(name, new)
        self._changed()

    def do_delete_ask(self, name: str) -> None:
        self.do_delete(name)

    def do_delete(self, name: str) -> None:
        n = soundlib.uses(self.store, name)
        text = f"'{name}'을(를) 삭제할까요?"
        if n:
            text += f"\n이 알람음을 쓰는 알람 {n}개는 기본 알람음으로 바뀝니다."
        if not self.confirm("알람음 삭제", text):
            return
        try:
            self._retry(lambda: soundlib.delete(self.store, name))
        except ValueError as e:
            self.set_error(str(e))
            return
        if self.selected == name:
            self.selected = None
        self.set_error("")
        if self.on_renamed:
            self.on_renamed(name, None)
        self._changed()

    def move(self, name: str, delta: int) -> None:
        try:
            soundlib.move(self.store, name, delta)
        except (ValueError, OSError) as e:
            self.set_error(str(e))
            return
        self.refresh()

    def add_dialog(self) -> None:
        paths = filedialog.askopenfilenames(parent=self, title="알람음 파일",
                                            filetypes=[("소리 파일", "*.wav *.mp3 *.wma *.m4a"), ("모든 파일", "*.*")])
        if paths:
            self.add_files(list(paths))

    def add_files(self, paths: list[str]) -> None:
        errors = []
        for p in paths:
            try:
                soundlib.add(self.store, Path(p))
            except OSError as e:
                errors.append(f"{Path(p).name}: {e}")
        self.set_error("\n".join(errors))
        self._changed()
