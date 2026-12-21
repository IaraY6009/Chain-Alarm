"""알람음: 기본음 생성, 사용자 알람음 추가, 반복 재생(표준 라이브러리만 사용)."""
from __future__ import annotations

import math
import shutil
import struct
import sys
import threading
import wave
from pathlib import Path

DEFAULT = "default.wav"
RATE = 22050


def ensure_default(sounds_dir: Path) -> Path:
    """880Hz 비프(0.15초 켜짐/0.1초 꺼짐) 1초짜리 기본 알람음을 만든다."""
    p = Path(sounds_dir) / DEFAULT
    if p.exists():
        return p
    Path(sounds_dir).mkdir(parents=True, exist_ok=True)
    frames = bytearray()
    for i in range(RATE):
        t = i / RATE
        on = (t % 0.25) < 0.15
        v = int(12000 * math.sin(2 * math.pi * 880 * t)) if on else 0
        frames += struct.pack("<h", v)
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(frames))
    return p


def add_sound(sounds_dir: Path, src: Path) -> str:
    src = Path(src)
    stem, suffix = src.stem, src.suffix
    name, n = src.name, 2
    while (Path(sounds_dir) / name).exists():
        name = f"{stem}({n}){suffix}"
        n += 1
    shutil.copyfile(src, Path(sounds_dir) / name)
    return name


def list_sounds(sounds_dir: Path) -> list[str]:
    return sorted(p.name for p in Path(sounds_dir).iterdir() if p.is_file())


def resolve(sounds_dir: Path, name: str | None) -> Path:
    default = Path(sounds_dir) / DEFAULT
    if not name or Path(name).name != name:
        return default
    p = Path(sounds_dir) / name
    return p if p.is_file() else default


def _mci_default(cmd: str):
    if sys.platform != "win32":
        return "" if cmd.startswith("status") else 1
    import ctypes
    buf = ctypes.create_unicode_buffer(64)
    r = ctypes.windll.winmm.mciSendStringW(cmd, buf, 64, None)
    return buf.value if cmd.startswith("status") else r


class Preview:
    """알람음 미리 듣기: 한 번만 재생. 알람용 Player와 겹치지 않게 별도 MCI 별칭을 쓴다(wav 포함)."""
    ALIAS = "chainalarm_preview"

    def __init__(self, mci=None):
        self._mci = mci or _mci_default
        self.playing: str | None = None

    def play(self, path: Path) -> None:
        self.stop()
        path = Path(path)
        if self._mci(f'open "{path}" type mpegvideo alias {self.ALIAS}') != 0:
            return
        self._mci(f"play {self.ALIAS}")
        self.playing = path.name

    def is_playing(self) -> bool:
        return self.playing is not None and self._mci(f"status {self.ALIAS} mode") == "playing"

    def stop(self) -> None:
        if self.playing is not None:
            self._mci(f"close {self.ALIAS}")
            self.playing = None


class Player:
    """한 번에 하나의 알람음을 반복 재생한다."""

    def __init__(self):
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._wav = False

    def play_loop(self, path: Path) -> None:
        self.stop()
        if sys.platform != "win32":
            return
        path = Path(path)
        if path.suffix.lower() == ".wav":
            import winsound
            self._wav = True
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._mci_loop, args=(path,), daemon=True)
        self._thread.start()

    def _mci_loop(self, path: Path) -> None:
        import ctypes
        mci = ctypes.windll.winmm.mciSendStringW
        buf = ctypes.create_unicode_buffer(64)
        if mci(f'open "{path}" type mpegvideo alias chainalarm', None, 0, None) != 0:
            import winsound  # 열 수 없는 파일이면 기본 경고음으로 대체
            while not self._stop.wait(1.0):
                winsound.MessageBeep()
            return
        try:
            mci("play chainalarm", None, 0, None)
            while not self._stop.wait(0.5):  # 울리는 동안에만 도는 반복 확인
                mci("status chainalarm mode", buf, 64, None)
                if buf.value != "playing":
                    mci("seek chainalarm to start", None, 0, None)
                    mci("play chainalarm", None, 0, None)
        finally:
            mci("close chainalarm", None, 0, None)

    def stop(self) -> None:
        if self._wav:
            import winsound
            winsound.PlaySound(None, 0)
            self._wav = False
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=2)
            self._thread = None
