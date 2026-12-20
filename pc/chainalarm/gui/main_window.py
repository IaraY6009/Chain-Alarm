"""메인 창: 템플릿 목록과 메뉴. 루트 창(tk.Tk) 위에 그린다."""
from __future__ import annotations

import gc
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import TYPE_CHECKING

from .. import __version__, editing
from ..model import TYPE_NAMES
from ..schedule import Ring
from ..sound import DEFAULT, add_sound, list_sounds
from ..text import describe_start, format_time
from .common import center
from .editor import EditorDialog

if TYPE_CHECKING:
    from .app import GuiApp

AUTO_REFRESH_MS = 30_000  # 창이 보일 때만: 체인이 끝나 자동으로 꺼진 것 등을 반영


def short_time(t: datetime | None) -> str:
    return t.strftime("%m/%d %H:%M") if t else "-"


class MainWindow:
    def __init__(self, root: tk.Tk, app: "GuiApp"):
        self.root, self.app = root, app
        self.store, self.controller = app.store, app.controller
        self.engine = app.controller.engine
        self.missed: list[Ring] = []
        self._timer: str | None = None
        root.title(f"Chain Alarm v{__version__}")
        root.minsize(620, 380)
        self._build_menu()

        body = ttk.Frame(root, padding=12)
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        self.next_label = ttk.Label(top, text="", style="Next.TLabel")
        self.next_label.pack(side="left")
        self.update_btn = ttk.Button(top, text="", command=app.start_update)

        self.banner = ttk.Frame(body, style="Banner.TFrame", padding=(10, 6))
        self.banner_label = ttk.Label(self.banner, text="", style="Banner.TLabel")
        self.banner_label.pack(side="left")
        ttk.Button(self.banner, text="닫기", command=self.hide_banner).pack(side="right")
        ttk.Button(self.banner, text="보기", command=self.show_missed).pack(side="right", padx=4)
        self._banner_before = ttk.Frame(body, height=8)
        self._banner_before.pack(fill="x")

        cols = ("on", "name", "type", "start", "next")
        tf = ttk.Frame(body)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", selectmode="browse", height=10)
        for col, text, w, anchor in (("on", "켜짐", 50, "center"), ("name", "이름", 170, "w"),
                                     ("type", "종류", 90, "center"), ("start", "시작", 160, "w"),
                                     ("next", "다음", 110, "center")):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anchor, stretch=col in ("name", "start"))
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self._on_double)
        self.tree.bind("<Button-1>", self._on_click, add="+")
        self.tree.bind("<Delete>", lambda _e: self.delete_selected())
        self.tree.bind("<Return>", lambda _e: self.edit_selected())

        bf = ttk.Frame(body)
        bf.pack(fill="x", pady=(8, 0))
        for text, cmd in (("추가", self.add), ("수정", self.edit_selected), ("삭제", self.delete_selected),
                          ("켜기/끄기", self.toggle_selected)):
            ttk.Button(bf, text=text, command=cmd, width=10).pack(side="left", padx=(0, 6))
        self.status_label = ttk.Label(body, text="", style="Hint.TLabel")
        self.status_label.pack(fill="x", pady=(8, 0))
        self.set_status("")

    # ---- 메뉴 ----

    def _build_menu(self) -> None:
        m = tk.Menu(self.root)
        f = tk.Menu(m, tearoff=False)
        f.add_command(label="가져오기...", command=self.import_json)
        f.add_command(label="내보내기...", command=self.export_json)
        f.add_command(label="알람음 추가...", command=self.add_sound)
        f.add_separator()
        f.add_command(label="종료", command=self.app.confirm_quit)
        m.add_cascade(label="파일", menu=f)
        s = tk.Menu(m, tearoff=False)
        self.autostart_var = tk.BooleanVar(value=self.app.autostart_enabled())
        s.add_checkbutton(label="Windows 시작 시 실행", variable=self.autostart_var,
                          command=lambda: self.app.set_autostart(self.autostart_var.get()),
                          state="normal" if self.app.can_autostart() else "disabled")
        m.add_cascade(label="설정", menu=s)
        h = tk.Menu(m, tearoff=False)
        h.add_command(label="업데이트 확인", command=self.app.check_update_manual)
        h.add_command(label="정보", command=self.about)
        m.add_cascade(label="도움말", menu=h)
        self.root.config(menu=m)

    # ---- 표시 ----

    def visible(self) -> bool:
        return self.root.state() in ("normal", "zoomed")

    def set_status(self, text: str) -> None:
        self.status_label.config(text=text or "창을 닫아도 알림 영역(트레이)에서 계속 실행되며 알람이 울립니다.")

    def refresh(self) -> None:
        """보일 때만 다시 그린다(숨어 있을 때는 CPU를 쓰지 않음)."""
        if self._timer is not None:
            self.root.after_cancel(self._timer)
            self._timer = None
        if not self.visible():
            return
        nxt = self.engine.next_ring_time()
        self.next_label.config(text=f"다음 알람: {format_time(nxt) if nxt else '없음'}")
        rel = self.app.update_rel
        if rel is not None:
            self.update_btn.config(text=f"새 버전 v{rel.version} ▶")
            if not self.update_btn.winfo_manager():
                self.update_btn.pack(side="right")
        elif self.update_btn.winfo_manager():
            self.update_btn.pack_forget()
        self.autostart_var.set(self.app.autostart_enabled())
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for t in list(self.store.templates):
            nxt_t = self.engine.next_ring_time(t.id) if t.enabled else None
            self.tree.insert("", "end", iid=t.id, values=(
                "☑" if t.enabled else "☐", t.name, TYPE_NAMES.get(t.type, t.type),
                describe_start(t), short_time(nxt_t)))
        keep = [i for i in sel if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)
        self._timer = self.root.after(AUTO_REFRESH_MS, self.refresh)

    def add_missed(self, rings: list[Ring]) -> None:
        self.missed.extend(rings)
        del self.missed[:-200]
        self.banner_label.config(text=f"놓친 알람 {len(self.missed)}개 (PC가 꺼져 있었거나 절전 상태였습니다)")
        if not self.banner.winfo_manager():
            self.banner.pack(fill="x", pady=(8, 0), after=self._banner_before)

    def hide_banner(self) -> None:
        self.missed.clear()
        self.banner.pack_forget()

    def show_missed(self) -> None:
        w = tk.Toplevel(self.root)
        w.title("놓친 알람")
        w.transient(self.root)
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        tree = ttk.Treeview(f, columns=("when", "name", "label"), show="headings", height=12)
        for col, text, width in (("when", "시각", 170), ("name", "템플릿", 160), ("label", "알람", 160)):
            tree.heading(col, text=text)
            tree.column(col, width=width)
        tree.pack(fill="both", expand=True)
        for r in self.missed:
            name, label, _, _ = self.controller.label(r)
            tree.insert("", "end", values=(format_time(r.when), name, label))
        ttk.Button(f, text="닫기", command=lambda: (w.destroy(), self.hide_banner())).pack(anchor="e", pady=(8, 0))
        center(w, self.root)

    # ---- 목록 동작 ----

    def selected_id(self) -> str | None:
        sel = self.tree.selection()
        return sel[0] if sel else None

    def _on_double(self, e) -> str | None:
        if self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) != "#1":
            self.edit_selected()
            return "break"
        return None

    def _on_click(self, e) -> str | None:
        row = self.tree.identify_row(e.y)
        if row and self.tree.identify_region(e.x, e.y) == "cell" and self.tree.identify_column(e.x) == "#1":
            self.tree.selection_set(row)
            self.toggle_selected()
            return "break"
        return None

    def _sounds(self) -> list[str]:
        try:
            return [s for s in list_sounds(self.store.sounds_dir) if s != DEFAULT]
        except OSError:
            return []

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

        dlg = EditorDialog(self.root, editing.draft_from(t), self._sounds(), tid is None, on_save)
        self.root.wait_window(dlg)
        gc.collect()  # 닫힌 창의 tk 변수가 다른 스레드의 GC에서 정리되지 않게 메인 스레드에서 정리

    def add(self) -> None:
        self._open_editor(None)

    def edit_selected(self) -> None:
        tid = self.selected_id()
        if tid:
            self._open_editor(tid)

    def toggle_selected(self) -> None:
        tid = self.selected_id()
        t = self.store.get(tid) if tid else None
        if t is None:
            return
        on = not t.enabled
        self.engine.set_enabled(tid, on)
        if on and t.type == "dynamic_chain":
            self.set_status(f"'{t.name}' 체인을 지금부터 시작합니다.")
        else:
            self.set_status(f"'{t.name}'을(를) {'켰' if on else '껐'}습니다.")
        self.app.data_changed()

    def delete_selected(self) -> None:
        tid = self.selected_id()
        t = self.store.get(tid) if tid else None
        if t is None:
            return
        if not messagebox.askyesno("삭제", f"'{t.name}'과(와) 안의 알람을 모두 삭제할까요?", parent=self.root):
            return
        self.store.remove(tid)
        self.app.save()
        self.set_status(f"'{t.name}'을(를) 삭제했습니다.")
        self.app.data_changed()

    # ---- 파일 메뉴 ----

    def import_json(self) -> None:
        p = filedialog.askopenfilename(parent=self.root, title="가져올 파일",
                                       filetypes=[("JSON 파일", "*.json"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            n = self.store.import_json(Path(p))
        except ValueError as e:
            messagebox.showerror("가져오기 실패", str(e), parent=self.root)
            return
        self.app.save()
        self.app.data_changed()
        messagebox.showinfo("가져오기", f"{n}개를 가져왔습니다.\n꺼진 상태로 추가되었으니 목록에서 켜 주세요.",
                            parent=self.root)

    def export_json(self) -> None:
        home = Path.home()
        folder = home / "Desktop" if (home / "Desktop").is_dir() else home
        p = filedialog.asksaveasfilename(parent=self.root, title="내보내기", initialdir=str(folder),
                                         initialfile=f"chainalarm_{datetime.now():%Y%m%d}.json",
                                         defaultextension=".json", filetypes=[("JSON 파일", "*.json")])
        if not p:
            return
        try:
            self.store.export_json(Path(p))
        except OSError as e:
            messagebox.showerror("내보내기 실패", str(e), parent=self.root)
            return
        messagebox.showinfo("내보내기", f"내보냈습니다.\n{p}", parent=self.root)

    def add_sound(self) -> None:
        p = filedialog.askopenfilename(parent=self.root, title="알람음 파일",
                                       filetypes=[("소리 파일", "*.wav *.mp3 *.wma *.m4a"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            name = add_sound(self.store.sounds_dir, Path(p))
        except OSError as e:
            messagebox.showerror("알람음 추가 실패", str(e), parent=self.root)
            return
        messagebox.showinfo("알람음 추가", f"추가했습니다: {name}\n편집 창의 알람음 목록에서 고를 수 있습니다.",
                            parent=self.root)

    def about(self) -> None:
        messagebox.showinfo("정보", f"Chain Alarm v{__version__}\n\n팀 SST\n"
                            f"데이터 위치: {self.store.dir}", parent=self.root)
