"""알림 영역(트레이) 아이콘 — ctypes Shell_NotifyIconW. 자기 스레드에서 메시지 루프를 돈다.

콜백(on_open, on_quit)은 트레이 스레드에서 불린다. GUI 작업은 호출하는 쪽이 메인 스레드로 넘긴다.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from pathlib import Path
from typing import Callable

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_shell = ctypes.WinDLL("shell32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

WM_DESTROY, WM_CLOSE, WM_NULL, WM_COMMAND = 0x0002, 0x0010, 0x0000, 0x0111
WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0203, 0x0205
WM_TRAY = 0x8000 + 1  # WM_APP + 1
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 0x1, 0x2, 0x4, 0x10
NIIF_INFO = 0x1
IMAGE_ICON, LR_LOADFROMFILE, LR_DEFAULTSIZE = 1, 0x10, 0x40
IDI_APPLICATION = 32512
TPM_RIGHTBUTTON, TPM_RETURNCMD, TPM_NONOTIFY = 0x2, 0x100, 0x80
MF_STRING, MF_SEPARATOR = 0x0, 0x800
CMD_OPEN, CMD_QUIT = 1, 2


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256), ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]


_u32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.DefWindowProcW.restype = LRESULT
_u32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
_u32.RegisterClassW.restype = wintypes.ATOM
_u32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
_u32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                 ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                 wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
_u32.CreateWindowExW.restype = wintypes.HWND
_u32.DestroyWindow.argtypes = [wintypes.HWND]
_u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_u32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
_u32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
_u32.DispatchMessageW.restype = LRESULT
_u32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_u32.RegisterWindowMessageW.restype = wintypes.UINT
_u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.LoadImageW.restype = wintypes.HANDLE
_u32.LoadIconW.argtypes = [wintypes.HINSTANCE, wintypes.LPVOID]
_u32.LoadIconW.restype = wintypes.HICON
_u32.DestroyIcon.argtypes = [wintypes.HICON]
_u32.CreatePopupMenu.restype = wintypes.HMENU
_u32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
_u32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                wintypes.HWND, wintypes.LPVOID]
_u32.TrackPopupMenu.restype = wintypes.BOOL
_u32.DestroyMenu.argtypes = [wintypes.HMENU]
_u32.SetForegroundWindow.argtypes = [wintypes.HWND]
_u32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_u32.GetSystemMetrics.argtypes = [ctypes.c_int]
_k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
_k32.GetModuleHandleW.restype = wintypes.HMODULE
_shell.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
_shell.Shell_NotifyIconW.restype = wintypes.BOOL


def icon_path() -> Path:
    base = Path(getattr(sys, "_MEIPASS", "")) / "chainalarm" if getattr(sys, "frozen", False) else Path(__file__).parent
    return base / "assets" / "chainalarm.ico"


class Tray:
    def __init__(self, on_open: Callable[[], None], on_quit: Callable[[], None], tooltip: str = "Chain Alarm"):
        self.on_open, self.on_quit = on_open, on_quit
        self.tooltip = tooltip
        self.hwnd = None
        self.thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._hicon = None
        self._proc = WNDPROC(self._wndproc)  # 참조를 붙잡아 둔다(GC 방지)
        self._cls = f"ChainAlarmTray{id(self)}"
        self._taskbar_created = _u32.RegisterWindowMessageW("TaskbarCreated")

    # ---- 공개 API (아무 스레드에서나) ----

    def start(self) -> None:
        self.thread = threading.Thread(target=self._run, name="tray", daemon=True)
        self.thread.start()
        self._ready.wait(5)

    def set_tooltip(self, text: str) -> None:
        self.tooltip = text
        self._notify(NIM_MODIFY, NIF_TIP)

    def balloon(self, title: str, text: str) -> None:
        self._notify(NIM_MODIFY, NIF_INFO, title=title, text=text)

    def stop(self) -> None:
        hwnd = self.hwnd
        if hwnd:
            _u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        if self.thread is not None:
            self.thread.join(5)

    # ---- 내부 ----

    def _data(self, flags: int) -> NOTIFYICONDATAW:
        d = NOTIFYICONDATAW()
        d.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        d.hWnd = self.hwnd
        d.uID = 1
        d.uFlags = flags
        d.uCallbackMessage = WM_TRAY
        d.hIcon = self._hicon
        d.szTip = self.tooltip[:127]
        return d

    def _notify(self, msg: int, flags: int, title: str = "", text: str = "") -> bool:
        with self._lock:
            if not self.hwnd:
                return False
            d = self._data(flags)
            if flags & NIF_INFO:
                d.szInfoTitle = title[:63]
                d.szInfo = text[:255]
                d.dwInfoFlags = NIIF_INFO
            return bool(_shell.Shell_NotifyIconW(msg, ctypes.byref(d)))

    def _load_icon(self):
        size = _u32.GetSystemMetrics(49)  # SM_CXSMICON
        try:
            h = _u32.LoadImageW(None, str(icon_path()), IMAGE_ICON, size, size, LR_LOADFROMFILE)
        except OSError:
            h = None
        return h or _u32.LoadIconW(None, ctypes.c_void_p(IDI_APPLICATION))

    def _run(self) -> None:
        hinst = _k32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = hinst
        wc.lpszClassName = self._cls
        _u32.RegisterClassW(ctypes.byref(wc))
        # 메시지 전용 창은 TaskbarCreated 방송을 못 받으므로 보이지 않는 일반 창을 쓴다
        hwnd = _u32.CreateWindowExW(0, self._cls, "Chain Alarm Tray", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._hicon = self._load_icon()
        with self._lock:
            self.hwnd = hwnd
        self._notify(NIM_ADD, NIF_MESSAGE | NIF_ICON | NIF_TIP)
        self._ready.set()
        msg = wintypes.MSG()
        while _u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            _u32.TranslateMessage(ctypes.byref(msg))
            _u32.DispatchMessageW(ctypes.byref(msg))
        _u32.UnregisterClassW(self._cls, hinst)
        if self._hicon:
            _u32.DestroyIcon(self._hicon)

    def _menu(self, hwnd) -> None:
        menu = _u32.CreatePopupMenu()
        _u32.AppendMenuW(menu, MF_STRING, CMD_OPEN, "열기")
        _u32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        _u32.AppendMenuW(menu, MF_STRING, CMD_QUIT, "종료")
        pt = wintypes.POINT()
        _u32.GetCursorPos(ctypes.byref(pt))
        _u32.SetForegroundWindow(hwnd)  # 메뉴 밖을 누르면 닫히게
        cmd = _u32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY, pt.x, pt.y, 0, hwnd, None)
        _u32.PostMessageW(hwnd, WM_NULL, 0, 0)
        _u32.DestroyMenu(menu)
        if cmd == CMD_OPEN:
            self.on_open()
        elif cmd == CMD_QUIT:
            self.on_quit()

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                if lparam == WM_LBUTTONDBLCLK:
                    self.on_open()
                elif lparam == WM_RBUTTONUP:
                    self._menu(hwnd)
                return 0
            if msg == self._taskbar_created and self._taskbar_created:
                self._notify(NIM_ADD, NIF_MESSAGE | NIF_ICON | NIF_TIP)  # 탐색기 재시작
                return 0
            if msg == WM_CLOSE:
                self._notify(NIM_DELETE, 0)
                with self._lock:
                    self.hwnd = None
                _u32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                _u32.PostQuitMessage(0)
                return 0
        except Exception:  # noqa: BLE001 - 콜백 예외가 C 경계를 넘지 않게
            return 0
        return _u32.DefWindowProcW(hwnd, msg, wparam, lparam)
