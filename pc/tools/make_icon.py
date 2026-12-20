"""앱/트레이 아이콘(ICO) 생성기 — 표준 라이브러리만 사용.

Android 아이콘(ic_launcher_foreground.xml)과 같은 구성: 남색 원 배경, 흰 시계와 종, 노란 체인 고리.
사용: python tools/make_icon.py chainalarm/assets/chainalarm.ico
"""
from __future__ import annotations

import math
import struct
import sys
import zlib
from pathlib import Path

NAVY = (0x1F, 0x4E, 0x79)
WHITE = (0xFF, 0xFF, 0xFF)
GOLD = (0xFF, 0xD1, 0x66)
SIZES = (16, 32, 48, 256)
# 108x108 벡터 좌표계에서 (18,18)~(90,90) 영역을 그린다
VIEW_X, VIEW_Y, VIEW_W = 18.0, 18.0, 72.0
R2 = math.sqrt(2)


def _seg(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def _layers(x, y):
    """(sdf, 색) 목록. sdf<0 이면 안쪽(단위: 벡터 좌표)."""
    bg = math.hypot(x - 54, y - 54) - 36
    ring = abs(math.hypot(x - 54, y - 50) - 20) - 2.5
    hands = min(_seg(x, y, 54, 38, 54, 50), _seg(x, y, 54, 50, 62, 56)) - 2
    bell_l = max(math.hypot(x - 38.41, y - 30.41) - 6, (x + y - 66) / R2)
    bell_r = max(math.hypot(x - 69.59, y - 30.41) - 6, (42 - (x - y)) / R2)
    white = min(ring, hands, bell_l, bell_r)
    link1 = abs(_seg(x, y, 38, 75, 48, 75) - 5) - 2
    link2 = abs(_seg(x, y, 60, 75, 70, 75) - 5) - 2
    bar = _seg(x, y, 47, 75, 61, 75) - 2
    gold = min(link1, link2, bar)
    return [(bg, NAVY), (white, WHITE), (gold, GOLD)]


def render(size: int) -> bytes:
    """RGBA 픽셀(행 순서 위->아래)."""
    unit = VIEW_W / size  # 픽셀 하나의 벡터 좌표 크기
    out = bytearray()
    for j in range(size):
        y = VIEW_Y + (j + 0.5) * unit
        for i in range(size):
            x = VIEW_X + (i + 0.5) * unit
            r = g = b = a = 0.0
            for sdf, col in _layers(x, y):
                cov = max(0.0, min(1.0, 0.5 - sdf / unit))
                if cov <= 0:
                    continue
                # "over" 합성(미리 곱한 알파)
                r = col[0] * cov + r * (1 - cov)
                g = col[1] * cov + g * (1 - cov)
                b = col[2] * cov + b * (1 - cov)
                a = cov + a * (1 - cov)
            if a > 0:
                out += bytes((round(r / a), round(g / a), round(b / a), round(a * 255)))
            else:
                out += b"\0\0\0\0"
    return bytes(out)


def png(size: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    stride = size * 4
    raw = b"".join(b"\0" + rgba[y * stride:(y + 1) * stride] for y in range(size))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def ico(images: list[tuple[int, bytes]]) -> bytes:
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        s = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return head + entries + blobs


def main(argv: list[str]) -> int:
    dest = Path(argv[1] if len(argv) > 1 else "chainalarm/assets/chainalarm.ico")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(ico([(s, png(s, render(s))) for s in SIZES]))
    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
