"""공용 화면 설정: 글꼴, ttk 스타일, 창 가운데 배치."""
from __future__ import annotations

import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

FONT = "맑은 고딕"
DEFAULT_SOUND = "기본음"  # 알람음 목록에서 '기본 알람음(None)'을 나타내는 표시 이름


def setup_style(root: tk.Misc) -> None:
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                 "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont", "TkFixedFont"):
        try:
            tkfont.nametofont(name, root=root).configure(family=FONT, size=10)
        except tk.TclError:
            pass
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    line = tkfont.nametofont("TkDefaultFont", root=root).metrics("linespace")
    style.configure("Treeview", rowheight=line + 8)
    style.configure("Error.TLabel", foreground="#C62828")
    style.configure("Hint.TLabel", foreground="#666666")
    style.configure("Banner.TFrame", background="#FFF3C4")
    style.configure("Banner.TLabel", background="#FFF3C4")
    style.configure("Next.TLabel", font=(FONT, 12, "bold"))
    style.configure("Time.TLabel", font=(FONT, 36, "bold"))
    style.configure("Title.TLabel", font=(FONT, 16, "bold"))
    style.configure("Big.TButton", font=(FONT, 14, "bold"), padding=(10, 8))


def center(win: tk.Toplevel | tk.Tk, parent: tk.Misc | None = None, size: tuple[int, int] | None = None) -> None:
    """부모(보이면) 또는 화면 가운데에 둔다. size가 있으면 그 크기(실제로 정한 창 크기)로 계산하고,
    창 아래쪽이 화면(작업 표시줄) 밖으로 나가지 않게 한다."""
    win.update_idletasks()
    w, h = size or (win.winfo_reqwidth(), win.winfo_reqheight())
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    if parent is not None and parent.winfo_viewable():
        x = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - h) // 3
    else:
        x = (sw - w) // 2
        y = (sh - h) // 3
    from .theme import px
    x = min(x, sw - w)
    y = min(y, sh - h - px(win, 88))
    win.geometry(f"+{max(0, x)}+{max(0, y)}")


def sound_to_display(name: str | None) -> str:
    return DEFAULT_SOUND if name is None else name


def display_to_sound(s: str) -> str | None:
    return None if s in ("", DEFAULT_SOUND) else s


def modal(win: tk.Toplevel, parent: tk.Misc) -> None:
    """부모가 보이면 그 위에 붙이고 입력을 잡는다(숨은 부모에 붙이면 창이 안 보이므로)."""
    if parent.winfo_viewable():
        win.transient(parent)
        win.deiconify()  # 보이는 창에 transient를 걸면 Windows에서 다시 숨겨지는 경우가 있어 다시 띄운다
    if _ring_visible(win):
        return  # 알람 창이 떠 있으면 입력을 잡지 않는다(완료/미루기 단추가 막히지 않게)
    prev = win.grab_current()  # 이 창을 연 대화상자(편집 창 등)가 잡고 있던 입력
    try:
        win.grab_set()
    except tk.TclError:
        return
    if prev is not None and prev is not win:
        def restore(e: tk.Event) -> None:
            # Tk의 입력 잡기는 하나뿐이라, 위에 뜬 창이 닫히면 아래 대화상자에 다시 걸어 준다.
            if e.widget is not win:
                return
            try:
                if prev.winfo_exists() and prev.winfo_viewable() and not _ring_visible(prev):
                    prev.grab_set()
            except tk.TclError:
                pass
        win.bind("<Destroy>", restore, add="+")


def _ring_visible(w: tk.Misc) -> bool:
    return any(getattr(c, "never_blocked", False) and c.winfo_viewable() for c in w._root().winfo_children())
