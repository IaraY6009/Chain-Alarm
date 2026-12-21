"""메인 창(갤럭시 알람 스타일): 큰 '○시간 후에 알람' 머리말과 둥근 카드 한 장 안의 템플릿 목록."""
from __future__ import annotations

import gc
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog
from typing import TYPE_CHECKING

from .. import __version__, editing
from ..model import TYPE_NAMES, Template
from ..schedule import Ring, chain_length, first_occurrence_after
from ..text import format_duration, format_time, format_when, remaining_text
from . import theme, widgets
from .editor import EditorDialog
from .export_dialog import ExportDialog

if TYPE_CHECKING:
    from .app import GuiApp

AUTO_REFRESH_MS = 30_000  # 창이 보일 때만: 남은 시간 문구, 체인이 끝나 자동으로 꺼진 것 등을 반영
HINT = "창을 닫아도 알림 영역(트레이)에서 계속 실행되며 알람이 울립니다."


def short_next(t: datetime) -> str:
    a, hm = theme.ampm(t.hour, t.minute)
    return f"다음 {t.month}/{t.day}({'월화수목금토일'[t.weekday()]}) {a} {hm}"


class Row(tk.Frame):
    """템플릿 한 줄: 이름·종류, 큰 시각, 요일, 다음 알람, 스위치."""

    def __init__(self, parent: tk.Misc, win: "MainWindow", tid: str):
        super().__init__(parent, bg=theme.CARD, cursor="hand2")
        self.win, self.tid = win, tid
        top = tk.Frame(self, bg=theme.CARD)
        top.grid(row=0, column=0, sticky="w")
        self.title_label = widgets.label(top, "", 10, True)
        self.title_label.pack(side="left")
        self.meta_label = widgets.label(top, "", 9, fg=theme.SUB)
        self.meta_label.pack(side="left", padx=(theme.d(6), theme.d(0)))
        mid = tk.Frame(self, bg=theme.CARD)
        mid.grid(row=1, column=0, sticky="w")
        self.ampm_label = widgets.label(mid, "", 12)
        self.time_label = widgets.label(mid, "", 26, True)
        self.ampm_label.pack(side="left", anchor="s", pady=(theme.d(0), theme.d(6)), padx=(theme.d(0), theme.d(4)))
        self.time_label.pack(side="left")
        self.days = tk.Frame(self, bg=theme.CARD)
        self.days.grid(row=2, column=0, sticky="w")
        self.day_labels = {d: widgets.label(self.days, theme.DAY_LETTERS[d], 9, True) for d in theme.DAY_ORDER}
        for d in theme.DAY_ORDER:
            self.day_labels[d].pack(side="left", padx=(theme.d(0), theme.d(6)))
        self.detail_label = widgets.label(self, "", 9, fg=theme.SUB)
        self.next_label = widgets.label(self, "", 9, fg=theme.ACCENT)
        self.next_label.grid(row=4, column=0, sticky="w")
        self.switch = widgets.Switch(self, False, lambda on: win.toggle(tid, on))
        self.switch.grid(row=0, column=1, rowspan=5, sticky="e", padx=(theme.d(8), theme.d(0)))
        self.columnconfigure(0, weight=1)
        for w in (self, top, mid, self.days, self.title_label, self.meta_label, self.ampm_label, self.time_label,
                  self.detail_label, self.next_label, *self.day_labels.values()):
            w.bind("<Button-1>", lambda _e: win.edit(tid))
            w.bind("<Button-3>", lambda e: win.row_menu(tid, e))

    def show(self, t: Template, nxt: datetime | None) -> None:
        on = t.enabled
        main = theme.TEXT if on else theme.OFF
        self.title_label.config(text=t.name, fg=main)
        n = len(t.alarms())
        meta = TYPE_NAMES.get(t.type, t.type) + (f" · 알람 {n}개" if t.type != "static" else "")
        self.meta_label.config(text=meta)
        a = t.anchor
        if a is None:
            self.ampm_label.pack_forget()
            self.time_label.config(text="켠 순간부터", fg=main, font=theme.font(18, True))
            self.days.grid_remove()
            self.detail_label.config(text=f"총 {format_duration(chain_length(t))}")
            self.detail_label.grid(row=3, column=0, sticky="w")
        else:
            ap, hm = theme.ampm(a.hour, a.minute)
            self.ampm_label.config(text=ap, fg=main)
            if not self.ampm_label.winfo_manager():
                self.ampm_label.pack(side="left", anchor="s", pady=(theme.d(0), theme.d(6)), padx=(theme.d(0), theme.d(4)), before=self.time_label)
            self.time_label.config(text=hm, fg=main, font=theme.font(26, True))
            if a.repeat:
                self.days.grid()
                self.detail_label.grid_remove()
                for d, lab in self.day_labels.items():
                    lit = on and (not a.days or d in a.days)
                    lab.config(fg=theme.ACCENT if lit else (theme.OFF if (a.days and d not in a.days) else main))
            else:
                self.days.grid_remove()
                when = nxt or first_occurrence_after(a, datetime.now())
                self.detail_label.config(text=f"1회 · {format_when(when).rsplit(' ', 2)[0]}")
                self.detail_label.grid(row=3, column=0, sticky="w")
        self.next_label.config(text=short_next(nxt) if (on and nxt and t.type != "static") else "")
        if not self.next_label.cget("text"):
            self.next_label.grid_remove()
        else:
            self.next_label.grid()
        self.switch.set(on)


class MainWindow:
    def __init__(self, root: tk.Tk, app: "GuiApp"):
        self.root, self.app = root, app
        self.store, self.controller = app.store, app.controller
        self.engine = app.controller.engine
        self.missed: list[Ring] = []
        self._timer: str | None = None
        self._ids: tuple[str, ...] | None = None
        self.rows: dict[str, Row] = {}
        root.title("Chain Alarm")
        w, h = theme.fit(root, 460, 760)
        root.geometry(f"{w}x{h}")
        root.minsize(min(theme.px(root, 380), w), min(theme.px(root, 520), h))

        p = self.page = widgets.Page(root)
        p.pack(fill="both", expand=True)
        p.add_space(26)
        self.header = p.add_text("", 21, bold=True)
        self.subheader = p.add_text("", 11, fill=theme.SUB)
        bar = tk.Frame(p)
        widgets.IconButton(bar, "+", self.add, bg=theme.BG_TOP, font_size=18).pack(side="left")
        self.menu_btn = widgets.IconButton(bar, "⋮", self.open_menu, bg=theme.BG_TOP)
        self.menu_btn.pack(side="left")
        p.add_widget(bar, align="right")

        # 안내 카드(업데이트·놓친 알람)
        self.update_card = p.add_card(bg=theme.BANNER)
        self.update_label = widgets.label(self.update_card, "", 10, bg=theme.BANNER)
        self.update_label.pack(side="left")
        self.update_btn = widgets.PillButton(self.update_card, "업데이트", app.start_update, bg=theme.BANNER)
        self.update_btn.pack(side="right")
        p.set_visible(self.update_card, False)
        self.banner = p.add_card(bg=theme.BANNER)
        self.banner_label = widgets.label(self.banner, "", 10, bg=theme.BANNER, wraplength=theme.px(root, 220),
                                          justify="left")
        self.banner_label.pack(side="left")
        widgets.PillButton(self.banner, "닫기", self.hide_banner, kind="ghost", bg=theme.BANNER).pack(side="right")
        widgets.PillButton(self.banner, "보기", self.show_missed, kind="ghost", bg=theme.BANNER).pack(side="right")
        p.set_visible(self.banner, False)

        self.list_card = p.add_card()
        self.empty_label = widgets.label(self.list_card, "+ 버튼으로 템플릿을 추가하세요.", 11, fg=theme.SUB)
        self.status = p.add_text("", 9, fill=theme.SUB)
        self._status = ""
        self.set_status("")
        self._build_menu()

    # ---- 메뉴 ----

    def _build_menu(self) -> None:
        m = self.menu = tk.Menu(self.root, tearoff=False)
        m.add_command(label="가져오기...", command=self.import_json)
        m.add_command(label="내보내기...", command=self.export_json)
        m.add_command(label="알람음 관리", command=self.app.open_sounds)
        m.add_command(label="사용 설명 보기", command=self.app.open_tutorial)
        m.add_separator()
        m.add_command(label=f"업데이트 확인 (현재 v{__version__})", command=self.app.check_update_manual)
        self.autostart_var = tk.BooleanVar(master=self.root, value=self.app.autostart_enabled())
        m.add_checkbutton(label="Windows 시작 시 실행", variable=self.autostart_var,
                          command=lambda: self.app.request_autostart(self.autostart_var.get()),
                          state="normal" if self.app.can_autostart() else "disabled")
        m.add_command(label="정보", command=self.about)
        m.add_separator()
        m.add_command(label="종료", command=self.app.confirm_quit)

    def open_menu(self) -> None:
        b = self.menu_btn
        self.autostart_var.set(self.app.autostart_enabled())
        try:
            self.menu.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())
        finally:
            self.menu.grab_release()

    def row_menu(self, tid: str, e) -> None:
        t = self.store.get(tid)
        if t is None:
            return
        m = tk.Menu(self.root, tearoff=False)
        m.add_command(label="수정", command=lambda: self.edit(tid))
        m.add_command(label="끄기" if t.enabled else "켜기", command=lambda: self.toggle(tid, not t.enabled))
        m.add_command(label="삭제", command=lambda: self.delete(tid))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ---- 표시 ----

    def visible(self) -> bool:
        return self.root.state() in ("normal", "zoomed")

    def header_text(self) -> str:
        return self.header.get()

    def status_text(self) -> str:
        return self._status

    def set_status(self, text: str) -> None:
        self._status = text
        self.status.set(text or HINT)

    def set_update_busy(self, busy: bool) -> None:
        self.update_btn.config_state(not busy)

    def refresh(self) -> None:
        """보일 때만 다시 그린다(숨어 있을 때는 CPU를 쓰지 않음)."""
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        if not self.visible():
            return
        now = datetime.now()
        nxt = self.engine.next_ring_time()
        self.header.set(remaining_text(now, nxt))
        self.subheader.set(format_when(nxt) if nxt else "스위치를 켜면 알람이 울립니다")
        rel = self.app.update_rel
        if rel is not None:
            self.update_label.config(text=f"새 버전 v{rel.version}이 있습니다.")
        self.page.set_visible(self.update_card, rel is not None)
        self.autostart_var.set(self.app.autostart_enabled())
        templates = list(self.store.templates)
        ids = tuple(t.id for t in templates)
        if ids != self._ids:
            self._rebuild(ids)
        for t in templates:
            self.rows[t.id].show(t, self.engine.next_ring_time(t.id) if t.enabled else None)
        self._timer = self.root.after(AUTO_REFRESH_MS, self.refresh)

    def _rebuild(self, ids: tuple[str, ...]) -> None:
        for w in self.list_card.winfo_children():
            w.pack_forget()
            if w is not self.empty_label:
                w.destroy()
        self.rows = {}
        for i, tid in enumerate(ids):
            if i:
                widgets.divider(self.list_card)
            row = Row(self.list_card, self, tid)
            row.pack(fill="x", pady=theme.d(8))
            self.rows[tid] = row
        if not ids:
            self.empty_label.pack(pady=theme.d(18))
        self._ids = ids

    def add_missed(self, rings: list[Ring]) -> None:
        self.missed.extend(rings)
        del self.missed[:-200]
        self.banner_label.config(text=f"놓친 알람 {len(self.missed)}개\n(PC가 꺼져 있었거나 절전 상태였습니다)")
        self.page.set_visible(self.banner, True)

    def hide_banner(self) -> None:
        self.missed.clear()
        self.page.set_visible(self.banner, False)

    def show_missed(self) -> None:
        w = tk.Toplevel(self.root)
        w.title("놓친 알람")
        w.transient(self.root)
        w.geometry(f"{theme.px(w, 420)}x{theme.px(w, 480)}")
        pg = widgets.Page(w)
        pg.pack(fill="both", expand=True)
        pg.add_text("놓친 알람", 15, bold=True)
        card = pg.add_card()
        for i, r in enumerate(self.missed):
            if i:
                widgets.divider(card)
            name, label, _, _ = self.controller.label(r)
            widgets.label(card, format_time(r.when), 9, fg=theme.SUB).pack(anchor="w", pady=(theme.d(6), theme.d(0)))
            widgets.label(card, f"{name} · {label}", 10, True).pack(anchor="w", pady=(theme.d(0), theme.d(6)))
        pg.add_widget(widgets.PillButton(pg, "닫기", lambda: (w.destroy(), self.hide_banner()), kind="plain"),
                      align="center")

    # ---- 템플릿 동작 ----

    def _open_editor(self, tid: str | None) -> None:
        t = self.store.get(tid) if tid else None
        if tid and t is None:
            return

        def on_save(d: editing.Draft, enable_now: bool) -> None:
            saved = editing.save_draft(self.store, self.engine, d, tid, enable_now)
            self.engine.wake()
            self.app.data_changed()
            if saved.enabled and saved.type == "dynamic_chain" and tid is None:
                self.set_status(f"'{saved.name}' 체인을 지금부터 시작합니다.")

        dlg = EditorDialog(self.root, editing.draft_from(t), self.app.sounds_access(), tid is None, on_save)
        self.root.wait_window(dlg)
        gc.collect()  # 닫힌 창의 tk 변수가 다른 스레드의 GC에서 정리되지 않게 메인 스레드에서 정리

    def add(self) -> None:
        self._open_editor(None)

    def edit(self, tid: str) -> None:
        self._open_editor(tid)

    def toggle(self, tid: str, on: bool) -> None:
        t = self.store.get(tid)
        if t is None:
            return
        self.engine.set_enabled(tid, on)
        if on and t.type == "dynamic_chain":
            self.set_status(f"'{t.name}' 체인을 지금부터 시작합니다.")
        else:
            self.set_status(f"'{t.name}'을(를) {'켰' if on else '껐'}습니다.")
        self.app.data_changed()

    def delete(self, tid: str) -> None:
        t = self.store.get(tid)
        if t is None:
            return
        if not self.app.confirm("삭제", f"'{t.name}'과(와) 안의 알람을 모두 삭제할까요?"):
            return
        self.store.remove(tid)
        self.app.save()
        self.set_status(f"'{t.name}'을(를) 삭제했습니다.")
        self.app.data_changed()

    # ---- 파일 ----

    def import_json(self) -> None:
        p = filedialog.askopenfilename(parent=self.root, title="가져올 파일",
                                       filetypes=[("JSON 파일", "*.json"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            n = self.store.import_json(Path(p))
        except ValueError as e:
            self.app.error("가져오기 실패", str(e))
            return
        self.app.save()
        self.app.data_changed()
        self.app.info("가져오기", f"{n}개를 가져왔습니다.\n꺼진 상태로 추가되었으니 스위치로 켜 주세요.")

    def export_json(self) -> None:
        templates = list(self.store.templates)
        if not templates:
            self.app.info("내보내기", "내보낼 템플릿이 없습니다.")
            return
        ExportDialog(self.root, templates, self._export_ids)

    def _export_ids(self, ids: list[str]) -> None:
        home = Path.home()
        folder = home / "Desktop" if (home / "Desktop").is_dir() else home
        p = filedialog.asksaveasfilename(parent=self.root, title="내보내기", initialdir=str(folder),
                                         initialfile=f"chainalarm_{datetime.now():%Y%m%d}.json",
                                         defaultextension=".json", filetypes=[("JSON 파일", "*.json")])
        if not p:
            return
        try:
            self.store.export_json(Path(p), ids)
        except OSError as e:
            self.app.error("내보내기 실패", str(e))
            return
        self.app.info("내보내기", f"{len(ids)}개를 내보냈습니다.\n{p}")

    def about(self) -> None:
        self.app.info("정보", f"Chain Alarm v{__version__}\n\n팀 SST\n데이터 위치: {self.store.dir}")
