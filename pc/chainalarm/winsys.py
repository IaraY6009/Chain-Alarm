"""Windows 연동: 로그인 시 자동 시작, '창 보이기' 신호, 옛 프로세스 종료 대기, DPI.

표준 라이브러리(winreg, ctypes)만 쓴다.
"""
from __future__ import annotations

import ctypes
import threading
import time
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Callable

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "ChainAlarm"
SHOW_EVENT = "Local\\ChainAlarm.Show"

# ---- 자동 시작 (HKCU Run) ----


def run_value(exe: Path) -> str:
    return f'"{exe}" --tray'


def autostart_enabled(key: str = RUN_KEY) -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.QueryValueEx(k, VALUE)
            return True
    except OSError:
        return False


def set_autostart(on: bool, exe: Path, key: str = RUN_KEY) -> None:
    if on:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, run_value(exe))
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE)
    except FileNotFoundError:
        pass


def refresh_autostart(exe: Path, key: str = RUN_KEY) -> None:
    """켜져 있을 때만 현재 실행 파일 경로로 다시 쓴다(exe를 옮긴 경우 대비)."""
    if autostart_enabled(key):
        set_autostart(True, exe, key)


# ---- 창 보이기 신호 (이름 있는 이벤트) ----

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CreateEventW.restype = wintypes.HANDLE
_k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_k32.OpenEventW.restype = wintypes.HANDLE
_k32.SetEvent.argtypes = [wintypes.HANDLE]
_k32.SetEvent.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD]
_k32.WaitForMultipleObjects.restype = wintypes.DWORD

_EVENT_MODIFY_STATE = 0x0002
_INFINITE = 0xFFFFFFFF


def signal_show(name: str = SHOW_EVENT) -> bool:
    """이미 실행 중인 인스턴스에 창을 보이라고 알린다. 듣는 쪽이 없으면 False."""
    h = _k32.OpenEventW(_EVENT_MODIFY_STATE, False, name)
    if not h:
        return False
    try:
        return bool(_k32.SetEvent(h))
    finally:
        _k32.CloseHandle(h)


def listen_show(callback: Callable[[], None], name: str = SHOW_EVENT) -> Callable[[], None]:
    """신호마다 callback을 부르는 데몬 스레드를 띄운다(대기 중 CPU 0). 반환값은 정지 함수."""
    show = _k32.CreateEventW(None, False, False, name)  # 자동 리셋
    if not show:
        raise ctypes.WinError(ctypes.get_last_error())
    quit_ = _k32.CreateEventW(None, True, False, None)
    handles = (wintypes.HANDLE * 2)(show, quit_)

    def loop() -> None:
        try:
            while _k32.WaitForMultipleObjects(2, handles, False, _INFINITE) == 0:
                try:
                    callback()
                except Exception:  # noqa: BLE001 - 콜백 오류로 리스너가 죽지 않게
                    pass
        finally:
            _k32.CloseHandle(show)
            _k32.CloseHandle(quit_)

    th = threading.Thread(target=loop, name="show-listener", daemon=True)
    th.start()

    def stop() -> None:
        if th.is_alive():
            _k32.SetEvent(quit_)
            th.join(2)

    return stop


# ---- 업데이트 직후: 옛 프로세스 종료 대기 ----


def wait_for_old_exit(exe: Path, timeout: float = 15) -> bool:
    """exe.old를 지울 수 있을 때(=옛 프로세스가 끝났을 때)까지 기다린다."""
    old = Path(str(exe) + ".old")
    deadline = time.monotonic() + timeout
    while True:
        try:
            old.unlink()
            return True
        except FileNotFoundError:
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.5)


# ---- 고해상도 화면 ----


def enable_dpi() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # noqa: BLE001
        pass
