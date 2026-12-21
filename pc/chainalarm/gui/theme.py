"""갤럭시(One UI) 스타일 색·글꼴과, 매끄러운 도형 이미지(PNG)를 실행 중에 만드는 도구. 표준 라이브러리만 쓴다."""
from __future__ import annotations

import math
import struct
import tkinter as tk
import zlib

from ..text import ampm  # noqa: F401 - 화면 코드에서 theme.ampm으로 쓴다

FONT = "맑은 고딕"

BG_TOP, BG_MID, BG_BOTTOM = "#DCEBFF", "#ECE6FB", "#F8E6EF"
CARD = "#FFFFFF"
ACCENT = "#3E7BFA"
TEXT = "#111111"
SUB = "#6B6B6B"
OFF = "#A6A6A6"
DIVIDER = "#ECECEF"
ERROR = "#D93025"
BANNER = "#FFF3C4"
RING_TOP, RING_BOTTOM = "#0E1F3D", "#1F4E79"
RING_NAME = "#FFD166"
SUNDAY, SATURDAY = "#E5484D", "#3E7BFA"
TRACK_OFF = "#C9CBD3"
PLAIN = "#EEF0F5"
DANGER_BG = "#FDECEC"

PAGE_GRADIENT = (BG_TOP, BG_MID, BG_BOTTOM)
RING_GRADIENT = (RING_TOP, RING_TOP, RING_BOTTOM)

# 화면 표시 순서: 일 월 화 수 목 금 토 (내부 값 0=월 … 6=일)
DAY_ORDER = [6, 0, 1, 2, 3, 4, 5]
DAY_LETTERS = "월화수목금토일"  # 내부 값으로 찾는다


def font(size: int, bold: bool = False) -> tuple:
    return (FONT, size, "bold") if bold else (FONT, size)


# ---------- 배율 ----------

def scale(widget: tk.Misc) -> float:
    """96 DPI = 1.0. 고DPI(125%/150%)에서 이미지·여백을 키운다."""
    try:
        return max(1.0, widget.winfo_fpixels("1i") / 96.0)
    except tk.TclError:
        return 1.0


def px(widget: tk.Misc, n: float) -> int:
    return int(round(n * scale(widget)))


def d(n: float) -> str:
    """pack/grid 여백용 거리. 96 DPI 기준 n픽셀을 포인트로 적어, 화면 배율에 맞춰 Tk가 키운다(px와 같은 크기)."""
    return f"{n * 0.75:g}p"


def fit(widget: tk.Misc, w: float, h: float) -> tuple[int, int]:
    """배율을 곱한 창 크기를 화면(작업 표시줄·제목 표시줄 몫을 뺀 높이) 안으로 줄인다."""
    sw, sh = widget.winfo_screenwidth(), widget.winfo_screenheight()
    return min(px(widget, w), sw - px(widget, 16)), min(px(widget, h), sh - px(widget, 96))


# ---------- 색 ----------

def _rgb(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _hex(r: float, g: float, b: float) -> str:
    return "#%02X%02X%02X" % (round(r), round(g), round(b))


def mix(a: str, b: str, t: float) -> str:
    ra, rb = _rgb(a), _rgb(b)
    return _hex(*(x + (y - x) * t for x, y in zip(ra, rb)))


def gradient_at(t: float, stops: tuple[str, ...]) -> str:
    t = min(1.0, max(0.0, t))
    seg = (len(stops) - 1) * t
    i = min(int(seg), len(stops) - 2)
    return mix(stops[i], stops[i + 1], seg - i)


# ---------- PNG ----------

def png(w: int, h: int, rgba_fn) -> bytes:
    """rgba_fn(x, y) -> (r, g, b, a) 로 RGBA PNG 바이트를 만든다."""
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.extend(rgba_fn(x, y))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def _cov(d: float) -> float:
    """부호 있는 거리(px, 안쪽 음수) -> 덮임 비율(안티앨리어싱)."""
    return min(1.0, max(0.0, 0.5 - d))


def _rrect_d(x: float, y: float, w: float, h: float, r: float) -> float:
    dx = max(abs(x - w / 2) - (w / 2 - r), 0.0)
    dy = max(abs(y - h / 2) - (h / 2 - r), 0.0)
    inside = min(max(abs(x - w / 2) - (w / 2 - r), abs(y - h / 2) - (h / 2 - r)), 0.0)
    return math.hypot(dx, dy) + inside - r


def _layers(w: int, h: int, layers) -> bytes:
    """layers: [(dist_fn(x, y), color)] 를 아래부터 겹쳐 그린다."""
    cols = [(_rgb(c), fn) for fn, c in layers]

    def px_fn(x, y):
        cx, cy = x + 0.5, y + 0.5
        r = g = b = a = 0.0
        for (cr, cg, cb), fn in cols:
            k = _cov(fn(cx, cy))
            if k <= 0:
                continue
            na = k + a * (1 - k)  # 'over' 합성
            r = (cr * k + r * a * (1 - k)) / na
            g = (cg * k + g * a * (1 - k)) / na
            b = (cb * k + b * a * (1 - k)) / na
            a = na
        if a <= 0:
            return (0, 0, 0, 0)
        return (round(r), round(g), round(b), round(a * 255))

    return png(w, h, px_fn)


def _cache(widget: tk.Misc) -> dict:
    root = widget._root()
    c = getattr(root, "_ca_images", None)
    if c is None:
        c = {}
        root._ca_images = c
    return c


PILL_CACHE_MAX = 64  # 너비마다 새로 생기는 알약 그림만 최근 것 몇 개로 제한(나머지 모양은 종류가 몇 개뿐)


def _image(widget: tk.Misc, key: tuple, make) -> tk.PhotoImage:
    """같은 모양은 한 번만 그린다. 알약 그림은 최근에 쓴 것부터 PILL_CACHE_MAX개만 남긴다
    (캐시에서 빠져도 그 그림을 쓰는 단추가 직접 들고 있으므로 화면에서 사라지지 않는다)."""
    c = _cache(widget)
    img = c.pop(key, None)
    if img is None:
        img = tk.PhotoImage(master=widget._root(), data=make())
    c[key] = img  # 맨 뒤 = 가장 최근
    if key[0] == "pill":
        pills = [k for k in c if k[0] == "pill"]
        for k in pills[:-PILL_CACHE_MAX]:
            del c[k]
    return img


# ---------- 도형 이미지 ----------

def corner(widget: tk.Misc, r: int, fill: str, which: str) -> tk.PhotoImage:
    """둥근 모서리 1/4 원(r x r). which: nw/ne/sw/se."""
    cx = r if which in ("nw", "sw") else 0
    cy = r if which in ("nw", "ne") else 0
    return _image(widget, ("corner", r, fill, which),
                  lambda: _layers(r, r, [(lambda x, y: math.hypot(x - cx, y - cy) - r, fill)]))


def pill(widget: tk.Misc, w: int, h: int, fill: str, r: int | None = None) -> tk.PhotoImage:
    rr = h / 2 if r is None else r
    return _image(widget, ("pill", w, h, fill, rr), lambda: _layers(w, h, [(lambda x, y: _rrect_d(x, y, w, h, rr), fill)]))


def switch_img(widget: tk.Misc, on: bool, enabled: bool = True) -> tk.PhotoImage:
    s = scale(widget)
    w, h = round(46 * s), round(26 * s)
    track = (ACCENT if on else TRACK_OFF) if enabled else mix(ACCENT if on else TRACK_OFF, CARD, 0.55)
    kr = h / 2 - 3 * s
    kx = w - h / 2 if on else h / 2

    def make():
        return _layers(w, h, [(lambda x, y: _rrect_d(x, y, w, h, h / 2), track),
                              (lambda x, y: math.hypot(x - kx, y - h / 2) - kr, CARD)])
    return _image(widget, ("switch", w, h, on, enabled), make)


def _seg_d(x, y, ax, ay, bx, by, t):
    vx, vy = bx - ax, by - ay
    k = max(0.0, min(1.0, ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy)))
    return math.hypot(x - ax - vx * k, y - ay - vy * k) - t


def check_img(widget: tk.Misc, on: bool) -> tk.PhotoImage:
    s = scale(widget)
    n = round(24 * s)
    c, r = n / 2, n / 2 - 1.5 * s

    def make():
        if on:
            t = 1.2 * s
            return _layers(n, n, [
                (lambda x, y: math.hypot(x - c, y - c) - r, ACCENT),
                (lambda x, y: min(_seg_d(x, y, 0.29 * n, 0.52 * n, 0.44 * n, 0.67 * n, t),
                                  _seg_d(x, y, 0.44 * n, 0.67 * n, 0.72 * n, 0.36 * n, t)), CARD)])
        return _layers(n, n, [(lambda x, y: abs(math.hypot(x - c, y - c) - r) - 0.8 * s, OFF)])
    return _image(widget, ("check", n, on), make)


def radio_img(widget: tk.Misc, on: bool) -> tk.PhotoImage:
    s = scale(widget)
    n = round(24 * s)
    c, r = n / 2, n / 2 - 1.5 * s

    def make():
        ring = (lambda x, y: abs(math.hypot(x - c, y - c) - r) - 0.9 * s, ACCENT if on else OFF)
        if on:
            return _layers(n, n, [ring, (lambda x, y: math.hypot(x - c, y - c) - r * 0.5, ACCENT)])
        return _layers(n, n, [ring])
    return _image(widget, ("radio", n, on), make)


def circle(widget: tk.Misc, d: int, fill: str) -> tk.PhotoImage:
    return _image(widget, ("circle", d, fill),
                  lambda: _layers(d, d, [(lambda x, y: math.hypot(x - d / 2, y - d / 2) - d / 2 + 0.5, fill)]))
