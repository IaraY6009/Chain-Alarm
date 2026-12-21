"""사용 설명(튜토리얼): 게임 튜토리얼처럼 한 장씩 넘기는 카드 5장. 그림은 Canvas로 그리고 보일 때만 움직인다."""
from __future__ import annotations

import math
import time
import tkinter as tk
from dataclasses import dataclass
from typing import Callable

from . import theme, widgets

PERIOD, MOVE = 4.0, 3.0  # 4초 주기: 3초 동안 점이 이동, 1초 멈춤
BELLS = (0.0, 0.6, 0.9)  # 종 위치(시간 막대 비율)
BELL_WINDOW = 0.12  # 점이 종을 지난 뒤 이만큼 종이 흔들린다
FRAME_MS = 33


@dataclass(frozen=True)
class TutorialPage:
    kind: str
    title: str
    body: str


PAGES = [
    TutorialPage("intro", "Chain Alarm에 오신 것을 환영합니다",
                 "알람 하나가 아니라 '차례로 울리는 알람 묶음'을 만들 수 있습니다.\n"
                 "일반 알람 · 정적 체인 · 동적 체인 세 가지를 알아볼까요?"),
    TutorialPage("dynamic", "동적 체인: 켠 순간부터",
                 "스위치를 켠 순간부터 정해 둔 간격마다 차례로 울립니다.\n"
                 "라면 3분, 공부 50분 → 휴식 10분처럼 바로 시작하는 일에 쓰세요."),
    TutorialPage("static", "정적 체인: 정해 둔 시각부터",
                 "정해 둔 시각(예: 평일 오전 7:00)에 시작해 간격마다 울립니다.\n"
                 "기상 → 세수 → 출발 준비처럼 매일 같은 순서에 쓰세요."),
    TutorialPage("ring", "알람이 울리면",
                 "[완료]를 누르거나 분·초를 정해 [미루기]를 누르세요.\n"
                 "응답하기 전에는 알람 창이 닫히지 않습니다."),
    TutorialPage("manage", "언제든 다시 보기",
                 "창을 닫아도 알림 영역(트레이)에서 계속 실행되며 알람이 울립니다.\n"
                 "⋮ 메뉴 > '사용 설명 보기'에서 이 설명을 다시 볼 수 있습니다."),
]


def timeline_state(t: float) -> tuple[float, int]:
    """애니메이션 시각 t(초) -> (점의 진행 비율 0~1, 흔들리는 종 번호 또는 -1)."""
    ph = t % PERIOD
    prog = min(1.0, ph / MOVE)
    bell = -1
    for i, pos in enumerate(BELLS):
        if pos <= prog < pos + BELL_WINDOW:
            bell = i
    return prog, bell


class TutorialWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, on_close: Callable[[], None]):
        super().__init__(parent)
        self.withdraw()
        self.title("사용 설명")
        self.resizable(False, False)
        self.on_close = on_close
        self.page = 0
        self.animating = False
        self._timer: str | None = None
        self._t0 = time.monotonic()
        self.protocol("WM_DELETE_WINDOW", self.skip)
        self.bind("<Escape>", lambda _e: self.skip())
        self.bind("<Right>", lambda _e: self.next())
        self.bind("<Left>", lambda _e: self.prev())
        W, H = theme.px(self, 500), theme.px(self, 600)
        self.geometry(f"{W}x{H}")

        bottom = tk.Frame(self, bg=theme.BG_BOTTOM)
        bottom.pack(side="bottom", fill="x")
        inner = tk.Frame(bottom, bg=theme.BG_BOTTOM)
        inner.pack(fill="x", padx=theme.px(self, 16), pady=theme.px(self, 12))
        self.skip_btn = widgets.PillButton(inner, "건너뛰기", self.skip, kind="ghost", bg=theme.BG_BOTTOM)
        self.skip_btn.pack(side="left")
        self.next_btn = widgets.PillButton(inner, "다음", self.next, bg=theme.BG_BOTTOM, width=theme.px(self, 120))
        self.next_btn.pack(side="right")
        self.prev_btn = widgets.PillButton(inner, "이전", self.prev, kind="plain", bg=theme.BG_BOTTOM,
                                           width=theme.px(self, 90))
        self.prev_btn.pack(side="right", padx=theme.px(self, 8))

        p = self.pg = widgets.Page(self)
        p.pack(fill="both", expand=True)
        p.add_space(8)
        card = p.add_card()
        self.art = tk.Canvas(card, width=W - theme.px(self, 70), height=theme.px(self, 250), bg=theme.CARD,
                             highlightthickness=0, bd=0)
        self.art.pack()
        self.dots = p.add_text("", 12, fill=theme.ACCENT)
        self.title_text = p.add_text("", 16, bold=True)
        self.body_text = p.add_text("", 11, fill=theme.SUB)
        self.bind("<Map>", lambda e: self._start() if e.widget is self else None)
        self.bind("<Unmap>", lambda e: self._stop() if e.widget is self else None)
        self._show_page()
        from .common import center
        center(self, parent)
        if parent.winfo_viewable():
            self.transient(parent)
        self.deiconify()
        self.lift()
        self._start()

    # ---- 장 넘기기 ----

    def next_btn_text(self) -> str:
        return "시작하기" if self.page == len(PAGES) - 1 else "다음"

    def _show_page(self) -> None:
        pg = PAGES[self.page]
        self.title_text.set(pg.title)
        self.body_text.set(pg.body)
        self.dots.set("  ".join("●" if i == self.page else "○" for i in range(len(PAGES))))
        self.next_btn.set_text(self.next_btn_text())
        self.prev_btn.config_state(self.page > 0)
        self._t0 = time.monotonic()
        self.draw(0.0)

    def next(self) -> None:
        if self.page == len(PAGES) - 1:
            self.skip()
            return
        self.page += 1
        self._show_page()

    def prev(self) -> None:
        if self.page > 0:
            self.page -= 1
            self._show_page()

    def skip(self) -> None:
        self._stop()
        if self.winfo_exists():
            self.destroy()
        self.on_close()

    # ---- 애니메이션(보일 때만) ----

    def _start(self) -> None:
        if not self.animating:
            self.animating = True
            self._tick()

    def _stop(self) -> None:
        self.animating = False
        if self._timer is not None:
            try:
                self.after_cancel(self._timer)
            except tk.TclError:
                pass
            self._timer = None

    def _tick(self) -> None:
        self._timer = None
        if not self.animating:
            return
        try:
            self.draw(time.monotonic() - self._t0)
            self._timer = self.after(FRAME_MS, self._tick)
        except tk.TclError:
            self.animating = False

    # ---- 그림 ----

    def draw(self, t: float) -> None:
        c = self.art
        c.delete("all")
        w, h = int(c.cget("width")), int(c.cget("height"))
        s = theme.scale(self)
        getattr(self, "_draw_" + PAGES[self.page].kind)(c, w, h, s, t)

    def _bell(self, c, x, y, r, color, shake=0.0) -> None:
        """종 아이콘(몸통 + 테두리 + 추). shake는 좌우 흔들림(라디안)."""
        dx = math.sin(shake) * r * 0.5
        pts = [x - r * 0.75 + dx, y + r * 0.55, x - r * 0.6 + dx * 0.5, y - r * 0.35, x, y - r * 0.85,
               x + r * 0.6 + dx * 0.5, y - r * 0.35, x + r * 0.75 + dx, y + r * 0.55]
        c.create_polygon(pts, fill=color, outline=color, smooth=True, width=2)
        c.create_rectangle(x - r * 0.85 + dx, y + r * 0.45, x + r * 0.85 + dx, y + r * 0.62, fill=color, outline="")
        c.create_oval(x - r * 0.18 + dx * 1.3, y + r * 0.62, x + r * 0.18 + dx * 1.3, y + r * 0.95, fill=color,
                      outline="")

    def _timeline(self, c, w, h, s, t, labels, start_icon) -> None:
        prog, bell = timeline_state(t)
        x0, x1, y = 50 * s, w - 40 * s, h * 0.62
        c.create_line(x0, y, x1, y, fill=theme.DIVIDER, width=max(4, 6 * s), capstyle="round")
        c.create_line(x0, y, x0 + (x1 - x0) * prog, y, fill=theme.ACCENT, width=max(4, 6 * s), capstyle="round")
        for i, pos in enumerate(BELLS):
            bx = x0 + (x1 - x0) * pos
            on = bell == i
            self._bell(c, bx, y - 34 * s, 15 * s * (1.15 if on else 1.0), theme.ACCENT if prog >= pos else theme.OFF,
                       math.sin(t * 30) * 0.6 if on else 0.0)
            c.create_text(bx, y + 22 * s, text=labels[i], font=theme.font(10, True),
                          fill=theme.TEXT if prog >= pos else theme.SUB)
            if on:
                c.create_text(bx, y - 62 * s, text="띠링!", font=theme.font(9, True), fill=theme.SUNDAY)
        dx = x0 + (x1 - x0) * prog
        c.create_oval(dx - 8 * s, y - 8 * s, dx + 8 * s, y + 8 * s, fill="#FFFFFF", outline=theme.ACCENT,
                      width=max(2, 3 * s))
        start_icon(c, x0, h * 0.2, s, t)

    def _draw_dynamic(self, c, w, h, s, t) -> None:
        def switch(c, x, y, s, t):
            on = (t % PERIOD) > 0.05 or t > PERIOD
            sw, sh = 46 * s, 26 * s
            c.create_rectangle(x - sw / 2 + sh / 2, y - sh / 2, x + sw / 2 - sh / 2, y + sh / 2,
                               fill=theme.ACCENT if on else theme.TRACK_OFF, outline="")
            for cx in (x - sw / 2 + sh / 2, x + sw / 2 - sh / 2):
                c.create_oval(cx - sh / 2, y - sh / 2, cx + sh / 2, y + sh / 2,
                              fill=theme.ACCENT if on else theme.TRACK_OFF, outline="")
            kx = x + sw / 2 - sh / 2 if on else x - sw / 2 + sh / 2
            c.create_oval(kx - sh / 2 + 3 * s, y - sh / 2 + 3 * s, kx + sh / 2 - 3 * s, y + sh / 2 - 3 * s,
                          fill="#FFFFFF", outline="")
            c.create_text(x + sw / 2 + 12 * s, y, text="스위치를 켠 순간 시작!", anchor="w",
                          font=theme.font(11, True), fill=theme.TEXT)
        self._timeline(c, w, h, s, t, ("켠 순간", "+10분", "+5분"), switch)

    def _draw_static(self, c, w, h, s, t) -> None:
        def clock(c, x, y, s, t):
            r = 14 * s
            c.create_oval(x - r, y - r, x + r, y + r, outline=theme.ACCENT, width=max(2, 3 * s))
            c.create_line(x, y, x, y - r * 0.6, fill=theme.ACCENT, width=max(2, 2 * s))
            a = t * 2
            c.create_line(x, y, x + math.sin(a) * r * 0.75, y - math.cos(a) * r * 0.75, fill=theme.ACCENT,
                          width=max(1, 2 * s))
            c.create_text(x + r + 10 * s, y, text="평일 오전 7:00에 시작", anchor="w", font=theme.font(11, True),
                          fill=theme.TEXT)
        self._timeline(c, w, h, s, t, ("오전 7:00", "+10분", "+5분"), clock)

    def _draw_intro(self, c, w, h, s, t) -> None:
        items = (("일반 알람", "정한 시각에 1번"), ("정적 체인", "정한 시각부터 차례로"), ("동적 체인", "켠 순간부터 차례로"))
        for i, (name, sub) in enumerate(items):
            x = w * (i + 0.5) / 3
            bob = math.sin(t * 3 + i) * 4 * s
            y = h * 0.38 + bob
            n = 1 if i == 0 else 3
            for k in range(n):
                off = (k - (n - 1) / 2) * 20 * s
                self._bell(c, x + off, y - k * 4 * s, 13 * s, theme.ACCENT if k == 0 else theme.mix(theme.ACCENT, "#FFFFFF", 0.4 * k))
            if i > 0:
                c.create_line(x - 20 * s, y + 18 * s, x + 20 * s, y + 18 * s, fill=theme.SUB, dash=(3, 2))
            c.create_text(x, h * 0.65, text=name, font=theme.font(12, True), fill=theme.TEXT)
            c.create_text(x, h * 0.65 + 22 * s, text=sub, font=theme.font(9), fill=theme.SUB)

    def _draw_ring(self, c, w, h, s, t) -> None:
        x0, x1 = w / 2 - 95 * s, w / 2 + 95 * s
        y0, y1 = 10 * s, h - 10 * s
        steps = 24
        for k in range(steps):
            yy = y0 + (y1 - y0) * k / steps
            c.create_rectangle(x0, yy, x1, yy + (y1 - y0) / steps + 1, outline="",
                               fill=theme.gradient_at(k / steps, theme.RING_GRADIENT))
        pulse = 1 + 0.06 * math.sin(t * 6)
        c.create_text(w / 2, y0 + 45 * s, text="오전 8:00", font=theme.font(int(20 * pulse), True), fill="#FFFFFF")
        c.create_text(w / 2, y0 + 78 * s, text="기상", font=theme.font(12, True), fill=theme.RING_NAME)
        c.create_text(w / 2, y0 + 112 * s, text="다시 울림  5 분  0 초", font=theme.font(9), fill="#FFFFFF")
        for label, yy, fill, fg in (("미루기", y0 + 148 * s, "#3A5578", "#FFFFFF"),
                                    ("완료", y0 + 190 * s, theme.RING_NAME, "#111111")):
            c.create_rectangle(x0 + 18 * s, yy - 14 * s, x1 - 18 * s, yy + 14 * s, fill=fill, outline="")
            c.create_text(w / 2, yy, text=label, font=theme.font(10, True), fill=fg)
        tap = int(t / 1.5) % 2
        ty = y0 + (190 if tap else 148) * s
        c.create_oval(x1 - 46 * s, ty - 6 * s, x1 - 34 * s, ty + 6 * s, fill=theme.SUNDAY, outline="")

    def _draw_manage(self, c, w, h, s, t) -> None:
        # 작업 표시줄과 알림 영역(트레이) 아이콘
        y = h * 0.72
        c.create_rectangle(20 * s, y, w - 20 * s, y + 40 * s, fill="#E9ECF3", outline="")
        ix = w - 70 * s
        glow = 0.5 + 0.5 * math.sin(t * 4)
        r = 14 * s * (1 + 0.15 * glow)
        c.create_oval(ix - r, y + 20 * s - r, ix + r, y + 20 * s + r, fill=theme.mix("#E9ECF3", theme.ACCENT, 0.3 * glow),
                      outline="")
        self._bell(c, ix, y + 20 * s, 9 * s, theme.ACCENT)
        c.create_text(ix - 24 * s, y + 20 * s, text="알림 영역", anchor="e", font=theme.font(9), fill=theme.SUB)
        # 말풍선
        bx0, by0, bx1, by1 = w * 0.18, h * 0.12, w * 0.92, h * 0.5
        c.create_rectangle(bx0, by0, bx1, by1, fill="#FFFFFF", outline=theme.DIVIDER, width=2)
        c.create_polygon(ix - 10 * s, by1, ix + 10 * s, by1, ix, y - 4 * s, fill="#FFFFFF", outline=theme.DIVIDER)
        c.create_text((bx0 + bx1) / 2, by0 + 26 * s, text="Chain Alarm", font=theme.font(11, True), fill=theme.TEXT)
        c.create_text((bx0 + bx1) / 2, by0 + 52 * s, text="창을 닫아도 계속 실행 중", font=theme.font(10), fill=theme.SUB)
        c.create_text((bx0 + bx1) / 2, by0 + 76 * s, text="⋮ > 사용 설명 보기", font=theme.font(10, True),
                      fill=theme.ACCENT)
