"""갤럭시 스타일 화면 부품: 그라데이션 페이지(둥근 카드를 세로로 쌓고 휠로 스크롤), 스위치, 체크, 알약 단추."""
from __future__ import annotations

import time
import tkinter as tk
import weakref
from typing import Callable

from . import theme
from .theme import ACCENT, CARD, DIVIDER, OFF, PLAIN, TEXT, px

MARGIN = 16
GAP = 12
RADIUS = 18


# ---------- 마우스 휠: 포인터 아래 위젯이 속한 가장 안쪽 Page를 스크롤 ----------

_pages: "weakref.WeakSet[Page]" = weakref.WeakSet()


def _on_wheel(e) -> None:
    path = e.widget if isinstance(e.widget, str) else str(e.widget)
    best, best_len = None, -1
    for p in list(_pages):
        try:
            pp = str(p)
            if not p.winfo_exists():
                continue
        except tk.TclError:
            continue
        if (path == pp or path.startswith(pp + ".")) and len(pp) > best_len:
            best, best_len = p, len(pp)
    if best is not None:
        best.wheel(e.delta)


def _install_wheel(root: tk.Misc) -> None:
    if not getattr(root, "_ca_wheel", False):
        root.bind_all("<MouseWheel>", _on_wheel, add="+")
        root._ca_wheel = True


def apply_bg(w: tk.Misc, color: str) -> None:
    """배경 위에 놓인 위젯(과 그 안의 프레임·단추)의 배경색을 맞춘다."""
    if hasattr(w, "set_bg"):
        w.set_bg(color)
        return
    if isinstance(w, tk.Entry):
        return  # 입력 칸은 자기 바탕색을 유지
    try:
        w.configure(bg=color)
    except tk.TclError:
        return
    for c in w.winfo_children():
        apply_bg(c, color)


class TextBlock:
    def __init__(self, page: "Page", item: int):
        self.page, self.item = page, item

    def set(self, text: str) -> None:
        if self.page.itemcget(self.item, "text") != text:
            self.page.itemconfigure(self.item, text=text)
            self.page.request_layout()

    def get(self) -> str:
        return self.page.itemcget(self.item, "text")

    def config(self, **kw) -> None:
        self.page.itemconfigure(self.item, **kw)
        if "text" in kw:
            self.page.request_layout()

    def cget(self, key: str) -> str:
        return self.page.itemcget(self.item, key)


class _Block:
    __slots__ = ("kind", "obj", "item", "align", "visible", "size", "bg", "pad")

    def __init__(self, kind, obj, item=None, align="fill", size=0, bg=CARD, pad=0):
        self.kind, self.obj, self.item, self.align = kind, obj, item, align
        self.visible, self.size, self.bg, self.pad = True, size, bg, pad


class Page(tk.Canvas):
    """세로로 블록(글자·카드·위젯·빈칸)을 쌓는 스크롤 화면. 배경은 세로 그라데이션."""

    def __init__(self, parent: tk.Misc, gradient: tuple[str, ...] = theme.PAGE_GRADIENT):
        super().__init__(parent, highlightthickness=0, bd=0, bg=gradient[0])
        self.gradient = gradient
        self._blocks: list[_Block] = []
        self._by_obj: dict[int, _Block] = {}
        self._pending: str | None = None
        self._bg_size = (0, 0)
        self._content_h = 0
        self.configure(yscrollincrement=px(self, 24))
        self.bind("<Configure>", lambda _e: self.request_layout())
        self.bind("<Destroy>", self._on_destroy, add="+")
        _pages.add(self)
        _install_wheel(self._root())

    def _on_destroy(self, e) -> None:
        if e.widget is self and self._pending is not None:
            try:
                self.after_cancel(self._pending)
            except tk.TclError:
                pass
            self._pending = None

    # ---- 블록 추가 ----

    def add_text(self, text: str, size: int, bold: bool = False, fill: str = TEXT,
                 align: str = "center") -> TextBlock:
        item = self.create_text(0, 0, text=text, font=theme.font(size, bold), fill=fill,
                                anchor="n" if align == "center" else "nw",
                                justify="center" if align == "center" else "left")
        b = _Block("text", None, item, align)
        tb = TextBlock(self, item)
        b.obj = tb
        self._add(b, tb)
        return tb

    def add_card(self, bg: str = CARD, pad: int = 10) -> tk.Frame:
        f = tk.Frame(self, bg=bg)
        item = self.create_window(0, 0, window=f, anchor="nw")
        self._add(_Block("card", f, item, bg=bg, pad=pad), f)
        f.bind("<Configure>", lambda _e: self.request_layout(), add="+")
        return f

    def add_widget(self, w: tk.Misc, align: str = "fill") -> tk.Misc:
        item = self.create_window(0, 0, window=w, anchor="nw")
        self._add(_Block("widget", w, item, align), w)
        w.bind("<Configure>", lambda _e: self.request_layout(), add="+")
        return w

    def add_space(self, n: int) -> None:
        self._add(_Block("space", None, size=n), None)

    def _add(self, b: _Block, key) -> None:
        self._blocks.append(b)
        if key is not None:
            self._by_obj[id(key)] = b
        self.request_layout()

    # ---- 보이기/숨기기 ----

    def set_visible(self, obj, visible: bool) -> None:
        b = self._by_obj[id(obj)]
        if b.visible != visible:
            b.visible = visible
            if b.item is not None:
                self.itemconfigure(b.item, state="normal" if visible else "hidden")
            self.request_layout()

    def is_visible(self, obj) -> bool:
        return self._by_obj[id(obj)].visible

    # ---- 배치 ----

    def request_layout(self) -> None:
        if self._pending is None:
            try:
                self._pending = self.after_idle(self.relayout)
            except tk.TclError:
                pass

    def relayout(self) -> None:
        self._pending = None
        if not self.winfo_exists():
            return
        W, H = self.winfo_width(), self.winfo_height()
        if W <= 1:
            return
        m, gap, r = px(self, MARGIN), px(self, GAP), px(self, RADIUS)
        self.delete("card")
        y = px(self, 14)
        for b in self._blocks:
            if not b.visible:
                continue
            if b.kind == "space":
                y += px(self, b.size)
            elif b.kind == "text":
                left = b.align != "center"
                self.coords(b.item, m + px(self, 4) if left else W / 2, y)
                self.itemconfigure(b.item, width=W - 2 * m)
                box = self.bbox(b.item)
                y += (box[3] - box[1] if box else 0) + px(self, 4)
            elif b.kind == "card":
                inset = max(px(self, b.pad), int(r * 0.45))
                f = b.obj
                h = f.winfo_reqheight()
                self.coords(b.item, m + inset, y + inset)
                self.itemconfigure(b.item, width=max(1, W - 2 * m - 2 * inset))
                self._round_rect(m, y, W - m, y + h + 2 * inset, r, b.bg)
                y += h + 2 * inset + gap
            else:
                w = b.obj
                h = w.winfo_reqheight()
                if b.align == "fill":
                    self.coords(b.item, m, y)
                    self.itemconfigure(b.item, width=W - 2 * m, anchor="nw")
                elif b.align == "right":
                    self.coords(b.item, W - m, y)
                    self.itemconfigure(b.item, anchor="ne")
                else:
                    self.coords(b.item, W / 2, y)
                    self.itemconfigure(b.item, anchor="n")
                self._match_bg(w, y + h / 2)
                y += h + gap
        self._content_h = y
        total = max(y, H)
        self.configure(scrollregion=(0, 0, W, total))
        if self._bg_size != (W, total):
            self._draw_bg(W, total)
        elif self.find_withtag("bg"):
            self.tag_lower("bg")
        # 배경 위의 위젯은 그라데이션 색에 맞춘다(크기 변경으로 위치가 바뀌었을 수 있음)
        if y <= H:
            self.yview_moveto(0)

    def _match_bg(self, w: tk.Misc, y: float) -> None:
        total = max(self._content_h, self.winfo_height(), 1)
        apply_bg(w, theme.gradient_at(y / total, self.gradient))

    def _round_rect(self, x0, y0, x1, y1, r, fill) -> None:
        r = min(r, int((x1 - x0) / 2), int((y1 - y0) / 2))
        tags = ("card",)
        self.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline="", tags=tags)
        self.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline="", tags=tags)
        for which, x, y in (("nw", x0, y0), ("ne", x1 - r, y0), ("sw", x0, y1 - r), ("se", x1 - r, y1 - r)):
            self.create_image(x, y, image=theme.corner(self, r, fill, which), anchor="nw", tags=tags)

    def _draw_bg(self, W: int, total: int) -> None:
        self.delete("bg")
        step = max(2, px(self, 2), -(-total // 400))  # 띠는 많아야 400개(긴 목록에서도 가볍게)
        for y in range(0, total, step):
            c = theme.gradient_at(y / total, self.gradient)
            self.create_rectangle(0, y, W, y + step, fill=c, outline="", tags=("bg",))
        self.tag_lower("bg")
        self._bg_size = (W, total)

    # ---- 스크롤 ----

    def wheel(self, delta: int) -> None:
        if self._content_h > self.winfo_height() + 1:
            self.yview_scroll(-1 if delta > 0 else 1, "units")

    def scroll_top(self) -> None:
        self.yview_moveto(0)


# ---------- 켜기/끄기 이미지 단추 ----------

class _ImageToggle(tk.Label):
    def _img(self, on: bool) -> tk.PhotoImage:
        raise NotImplementedError

    def __init__(self, parent, value: bool, command: Callable[[bool], None] | None = None, bg: str = CARD):
        super().__init__(parent, bd=0, bg=bg, cursor="hand2", highlightthickness=0)
        self._value, self.command, self.enabled = bool(value), command, True
        self._render()
        self.bind("<Button-1>", self._click)

    def _render(self) -> None:
        self._image = self._img(self._value)
        self.configure(image=self._image)

    def _click(self, _e=None) -> str:
        if self.enabled:
            self.set_and_notify(not self._value)
        return "break"

    def get(self) -> bool:
        return self._value

    def set(self, v: bool) -> None:
        if bool(v) != self._value:
            self._value = bool(v)
            self._render()

    def set_and_notify(self, v: bool) -> None:
        self.set(v)
        if self.command:
            self.command(self._value)

    def set_bg(self, color: str) -> None:
        self.configure(bg=color)


class Switch(_ImageToggle):
    def _img(self, on: bool) -> tk.PhotoImage:
        return theme.switch_img(self, on, self.enabled if hasattr(self, "enabled") else True)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "")
        self._render()


class CircleCheck(_ImageToggle):
    def _img(self, on: bool) -> tk.PhotoImage:
        return theme.check_img(self, on)


class Radio(_ImageToggle):
    def _img(self, on: bool) -> tk.PhotoImage:
        return theme.radio_img(self, on)


# ---------- 알약 단추 ----------

_KINDS = {
    "accent": (ACCENT, "#FFFFFF"),
    "plain": (PLAIN, TEXT),
    "danger": (theme.DANGER_BG, theme.ERROR),
    "ghost": (None, ACCENT),
    "yellow": (theme.RING_NAME, "#111111"),
    "glass": ("#3A5578", "#FFFFFF"),
}


class PillButton(tk.Canvas):
    def __init__(self, parent, text: str, command: Callable[[], None], kind: str = "accent",
                 big: bool = False, bg: str = CARD, width: int | None = None):
        self.big = big
        h = px(parent, 52 if big else 38)
        super().__init__(parent, height=h, bd=0, highlightthickness=0, bg=bg, cursor="hand2", takefocus=1)
        self.text, self.command, self.kind, self.enabled = text, command, kind, True
        self._hover = False
        self._focus = False
        self._pressed = False  # 이 단추 위에서 누른 경우에만 뗄 때 실행(다른 곳에서 누르고 여기서 떼면 무시)
        self._hold_until = 0.0
        f = theme.font(15 if big else 11, bold=True)
        self._font = f
        if width is None:
            import tkinter.font as tkfont
            width = tkfont.Font(root=self._root(), font=f).measure(text) + px(parent, 36)
        self.configure(width=width)
        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        # 키보드: Tab으로 옮겨 와서 Space/Enter로 누른다(알람 창도 마우스 없이 다룰 수 있게)
        self.bind("<KeyPress-space>", self._key)
        self.bind("<KeyPress-Return>", self._key)
        self.bind("<FocusIn>", lambda _e: self._set_focus(True))
        self.bind("<FocusOut>", lambda _e: self._set_focus(False))
        self._draw()

    def _set_hover(self, v: bool) -> None:
        self._hover = v
        self._draw()

    def _set_focus(self, v: bool) -> None:
        self._focus = v
        self._draw()

    def _key(self, _e) -> str:
        if time.monotonic() >= self._hold_until:
            self.invoke()
        return "break"  # 창의 Enter(확인) 바인딩까지 가지 않게

    def hold_clicks(self, sec: float) -> None:
        """지금부터 sec초 동안 마우스 클릭을 무시한다(창이 포인터 아래 갑자기 뜰 때 잘못 눌림 방지)."""
        self._hold_until = time.monotonic() + sec

    def _press(self, _e) -> None:
        self._pressed = time.monotonic() >= self._hold_until

    def _release(self, e) -> None:
        pressed, self._pressed = self._pressed, False
        if pressed and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height():
            self.invoke()

    def _draw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), int(self.cget("width")))
        h = int(self.cget("height"))
        fill, fg = _KINDS.get(self.kind, _KINDS["accent"])
        if not self.enabled:
            fg = OFF
            fill = None if fill is None else theme.mix(fill, "#FFFFFF", 0.5)
        elif self._hover:
            fill = theme.mix(self.cget("bg"), "#000000", 0.06) if fill is None else theme.mix(fill, "#000000", 0.08)
        if fill is not None and w > 2:
            # 너비를 4px 단위로 맞춰 그림을 나눠 쓴다(창 크기를 끌어 바꿀 때 그림을 덜 새로 만들게)
            step = max(1, px(self, 4))
            iw = w - w % step if w > step else w
            self._pill = theme.pill(self, iw, h, fill)
            self.create_image((w - iw) // 2, 0, image=self._pill, anchor="nw")
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self._font)
        if self._focus and self.enabled:  # 키보드 초점 표시: 글자 아래 밑줄
            import tkinter.font as tkfont
            tw = tkfont.Font(root=self._root(), font=self._font).measure(self.text)
            y = h / 2 + px(self, 11 if self.big else 9)
            self.create_line(w / 2 - tw / 2, y, w / 2 + tw / 2, y, fill=fg, width=max(1, px(self, 2)))

    def invoke(self) -> None:
        if self.enabled and self.command:
            self.command()

    def config_state(self, enabled: bool) -> None:
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "")
        self._draw()

    def set_text(self, text: str) -> None:
        self.text = text
        self._draw()

    def set_kind(self, kind: str) -> None:
        self.kind = kind
        self._draw()

    def set_bg(self, color: str) -> None:
        self.configure(bg=color)
        self._draw()


class IconButton(tk.Canvas):
    """동그란 투명 아이콘 단추(+, ⋮, ▶, ■, ▲, ▼ 등). 마우스를 올리면 옅은 원."""

    def __init__(self, parent, glyph: str, command: Callable[[], None], bg: str = CARD,
                 fg: str = TEXT, size: int = 36, font_size: int = 16):
        d = px(parent, size)
        super().__init__(parent, width=d, height=d, bd=0, highlightthickness=0, bg=bg, cursor="hand2")
        self.glyph, self.command, self.fg, self.d = glyph, command, fg, d
        self._font = theme.font(font_size, bold=True)
        self._hover = self._pressed = False
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", lambda _e: setattr(self, "_pressed", True))
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def _release(self, e) -> None:
        pressed, self._pressed = self._pressed, False
        if pressed and 0 <= e.x < self.d and 0 <= e.y < self.d:
            self.invoke()

    def _set_hover(self, v: bool) -> None:
        self._hover = v
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        if self._hover:
            self._circle = theme.circle(self, self.d, theme.mix(self.cget("bg"), "#000000", 0.08))
            self.create_image(0, 0, image=self._circle, anchor="nw")
        self.create_text(self.d / 2, self.d / 2, text=self.glyph, fill=self.fg, font=self._font)

    def set_glyph(self, glyph: str) -> None:
        self.glyph = glyph
        self._draw()

    def invoke(self) -> None:
        if self.command:
            self.command()

    def set_bg(self, color: str) -> None:
        self.configure(bg=color)
        self._draw()


class DayToggle(tk.Canvas):
    """동그란 요일 단추. 켜지면 강조색 원 + 흰 글자."""

    def __init__(self, parent, letter: str, value: bool, command: Callable[[bool], None] | None = None,
                 color: str = TEXT, bg: str = CARD):
        d = px(parent, 36)
        super().__init__(parent, width=d, height=d, bd=0, highlightthickness=0, bg=bg, cursor="hand2")
        self.letter, self._value, self.command, self.color, self.d = letter, bool(value), command, color, d
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self) -> None:
        self.delete("all")
        if self._value:
            self._circle = theme.circle(self, self.d, ACCENT)
            self.create_image(0, 0, image=self._circle, anchor="nw")
        self.create_text(self.d / 2, self.d / 2, text=self.letter, font=theme.font(11, bold=True),
                         fill="#FFFFFF" if self._value else self.color)

    def _click(self, _e=None) -> str:
        self._value = not self._value
        self._draw()
        if self.command:
            self.command(self._value)
        return "break"

    def get(self) -> bool:
        return self._value

    def set(self, v: bool) -> None:
        self._value = bool(v)
        self._draw()


class Segmented(tk.Frame):
    """알약 모양 단일 선택(예: 일반 알람 | 정적 체인 | 동적 체인)."""

    def __init__(self, parent, options: list[tuple[str, str]], var: tk.StringVar, bg: str = CARD):
        super().__init__(parent, bg=bg)
        self.var = var
        self.buttons: dict[str, PillButton] = {}
        for value, label in options:
            b = PillButton(self, label, lambda v=value: var.set(v), kind="plain", bg=bg)
            b.pack(side="left", expand=True, fill="x", padx=theme.d(2))
            self.buttons[value] = b
        var.trace_add("write", lambda *_: self._sync())
        self._sync()

    def _sync(self) -> None:
        for v, b in self.buttons.items():
            b.set_kind("accent" if v == self.var.get() else "plain")

    def set_bg(self, color: str) -> None:
        self.configure(bg=color)
        for b in self.buttons.values():
            b.set_bg(color)


def divider(parent: tk.Misc) -> tk.Frame:
    f = tk.Frame(parent, height=1, bg=DIVIDER)
    f.pack(fill="x")
    return f


def label(parent, text: str = "", size: int = 10, bold: bool = False, fg: str = TEXT, bg: str = CARD,
          **kw) -> tk.Label:
    return tk.Label(parent, text=text, font=theme.font(size, bold), fg=fg, bg=bg, bd=0, **kw)


def entry(parent, var: tk.StringVar, width: int = 20, size: int = 11, justify: str = "left") -> tk.Entry:
    """옅은 회색 바탕의 입력 칸(포커스 시 강조색 테두리)."""
    return tk.Entry(parent, textvariable=var, width=width, font=theme.font(size), relief="flat", bd=6,
                    bg="#F3F4F7", fg=TEXT, insertbackground=TEXT, highlightthickness=1,
                    highlightbackground=DIVIDER, highlightcolor=ACCENT, justify=justify)


def nav_row(parent, title: str, command: Callable[[], None]) -> tk.Label:
    """'알람음      기본 알람음 ›' 처럼 눌러서 들어가는 설정 줄. 값 표시 Label을 돌려준다."""
    row = tk.Frame(parent, bg=CARD, cursor="hand2")
    row.pack(fill="x", pady=theme.d(8))
    t = label(row, title, 11)
    t.pack(side="left")
    v = label(row, "", 10, fg=ACCENT, cursor="hand2")
    v.pack(side="right")
    for w in (row, t, v):
        w.bind("<Button-1>", lambda _e: command())
    return v


def switch_row(parent, title: str, value: bool, command: Callable[[bool], None] | None = None) -> "Switch":
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=theme.d(6))
    label(row, title, 11).pack(side="left")
    s = Switch(row, value, command)
    s.pack(side="right")
    return s


def field_row(parent, title: str, var: tk.StringVar, hint: str = "") -> tk.Entry:
    row = tk.Frame(parent, bg=CARD)
    row.pack(fill="x", pady=theme.d(6))
    label(row, title, 11).pack(anchor="w")
    e = entry(row, var)
    e.pack(fill="x", pady=(theme.d(4), theme.d(0)))
    if hint:
        label(row, hint, 9, fg=theme.SUB).pack(anchor="w", pady=(theme.d(2), theme.d(0)))
    return e


class DialogBase(tk.Toplevel):
    """갤럭시 스타일 대화상자: 스크롤 Page + 아래 고정 '취소 | 확인' 막대."""

    def __init__(self, parent: tk.Misc, title: str, width: int, height: int):
        super().__init__(parent)
        self.withdraw()
        self.title(title)
        self.size = theme.fit(self, width, height)
        self.geometry(f"{self.size[0]}x{self.size[1]}")
        self.minsize(min(px(self, 340), self.size[0]), min(px(self, 300), self.size[1]))
        self.bottom = tk.Frame(self, bg=theme.BG_BOTTOM)
        self.bottom.pack(side="bottom", fill="x")
        self.page = Page(self)
        self.page.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _e: self.destroy())

    def add_buttons(self, ok_text: str, on_ok: Callable[[], None], cancel_text: str = "취소") -> PillButton:
        inner = tk.Frame(self.bottom, bg=theme.BG_BOTTOM)
        inner.pack(fill="x", padx=px(self, 16), pady=px(self, 12))
        PillButton(inner, cancel_text, self.destroy, kind="plain", bg=theme.BG_BOTTOM).pack(
            side="left", expand=True, fill="x", padx=(0, px(self, 6)))
        ok = PillButton(inner, ok_text, on_ok, bg=theme.BG_BOTTOM)
        ok.pack(side="left", expand=True, fill="x", padx=(px(self, 6), 0))
        return ok

    def finish_open(self, parent: tk.Misc) -> None:
        from .common import center, modal
        center(self, parent, self.size)
        self.deiconify()
        modal(self, parent)

    def add_error(self) -> TextBlock:
        return self.page.add_text("", 10, fill=theme.ERROR)
