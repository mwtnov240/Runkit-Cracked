import ctypes
import ctypes.wintypes as wt
import os
import sys
import threading
import winreg

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x80000
WS_EX_TRANSPARENT = 0x20
WS_EX_TOOLWINDOW = 0x80
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
SWP_NOSIZE = 0x1
SWP_NOMOVE = 0x2
SWP_NOACTIVATE = 0x10
CURSOR_SHOWING = 1
WM_HOTKEY = 0x0312
WM_APP = 0x8000
WM_QUIT = 18
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 1, 2, 4, 0x4000

VK_NAMES = {
    45: 'INSERT', 46: 'DELETE', 36: 'HOME', 35: 'END', 33: 'PAGEUP', 34: 'PAGEDOWN',
    19: 'PAUSE', 145: 'SCROLLLOCK', 20: 'CAPSLOCK', 32: 'SPACE', 9: 'TAB', 13: 'ENTER',
    8: 'BACKSPACE', 192: '`', 189: '-', 187: '=', 219: '[', 221: ']', 220: '\\',
    186: ';', 222: "'", 188: ',', 190: '.', 191: '/', 37: 'LEFT', 38: 'UP', 39: 'RIGHT',
    40: 'DOWN', 106: 'NUM*', 107: 'NUM+', 109: 'NUM-', 110: 'NUM.', 111: 'NUM/',
}
VK_NAMES.update({112 + i: f'F{i + 1}' for i in range(24)})
VK_NAMES.update({48 + i: str(i) for i in range(10)})
VK_NAMES.update({65 + i: chr(65 + i) for i in range(26)})
VK_NAMES.update({96 + i: f'NUM{i}' for i in range(10)})
NAME_VK = {v: k for k, v in VK_NAMES.items()}
MODIFIER_VKS = {16, 17, 18, 91, 92, 160, 161, 162, 163, 164, 165}


class CURSORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('flags', wt.DWORD), ('hCursor', wt.HANDLE), ('ptScreenPos', wt.POINT)]


def parse_bind(text):
    parts = [p.strip().upper() for p in (text or '').split('+') if p.strip()]
    mods = 0
    vk = None
    for p in parts:
        if p in ('CTRL', 'CONTROL'):
            mods |= MOD_CONTROL
            continue
        if p == 'ALT':
            mods |= MOD_ALT
            continue
        if p == 'SHIFT':
            mods |= MOD_SHIFT
            continue
        vk = NAME_VK.get(p)
    return (mods, vk)


def bind_text(mods, vk):
    out = []
    if mods & MOD_CONTROL:
        out.append('CTRL')
    if mods & MOD_ALT:
        out.append('ALT')
    if mods & MOD_SHIFT:
        out.append('SHIFT')
    out.append(VK_NAMES.get(vk, f'VK{vk:02X}'))
    return '+'.join(out)


def foreground():
    hwnd = user32.GetForegroundWindow()
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return (hwnd, buf.value)


def find_window(title):
    return user32.FindWindowW(None, title)


def usable_window(hwnd):
    if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
        return False
    left, top, right, bottom = window_rect(hwnd)
    return right - left >= 320 and bottom - top >= 240


def is_own_window(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return bool(hwnd) and pid.value == os.getpid()


def window_rect(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def cursor():
    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(CURSORINFO)
    if not user32.GetCursorInfo(ctypes.byref(ci)):
        p = wt.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return (p.x, p.y, True)
    return (ci.ptScreenPos.x, ci.ptScreenPos.y, bool(ci.flags & CURSOR_SHOWING))


gdi32 = ctypes.windll.gdi32


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG),
        ('biPlanes', wt.WORD), ('biBitCount', wt.WORD), ('biCompression', wt.DWORD),
        ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG),
        ('biClrUsed', wt.DWORD), ('biClrImportant', wt.DWORD),
    ]


def grab_small(x, y, w, h):
    dc = user32.GetDC(0)
    mem = gdi32.CreateCompatibleDC(dc)
    bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        gdi32.BitBlt(mem, 0, 0, w, h, dc, x, y, 13369376)
        bi = BITMAPINFOHEADER()
        bi.biSize, bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = (
            ctypes.sizeof(bi), w, -h, 1, 32)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
        return buf.raw
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(0, dc)


def client_rect(hwnd):
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    p = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(p))
    return (p.x, p.y, p.x + r.right, p.y + r.bottom)


def window_picture(hwnd, w, h):
    if not hwnd or user32.IsIconic(hwnd) or w <= 0 or h <= 0:
        return None
    dc = user32.GetDC(hwnd)
    mem = gdi32.CreateCompatibleDC(dc)
    bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem, 3):
            return None
        bi = BITMAPINFOHEADER()
        bi.biSize, bi.biWidth, bi.biHeight, bi.biPlanes, bi.biBitCount = (
            ctypes.sizeof(bi), w, -h, 1, 32)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
        return buf.raw
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(hwnd, dc)


class FLASHWINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.UINT), ('hwnd', wt.HWND), ('dwFlags', wt.DWORD),
                ('uCount', wt.UINT), ('dwTimeout', wt.DWORD)]


def flash_window(hwnd, times=6):
    if hwnd:
        fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 15, times, 0)
        user32.FlashWindowEx(ctypes.byref(fi))


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.UINT), ('dwTime', wt.DWORD)]


def idle_seconds():
    li = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    if not user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def keep_awake(on):
    ES_CONTINUOUS = 0x80000000
    ES_SYSTEM_REQUIRED = 1
    ES_DISPLAY_REQUIRED = 2
    flags = ES_CONTINUOUS | ((ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED) if on else 0)
    kernel32.SetThreadExecutionState(ctypes.c_uint(flags))


def make_overlay(hwnd):
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(
        hwnd, GWL_EXSTYLE,
        style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE)


def keep_topmost(hwnd):
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def set_foreground(hwnd):
    if hwnd and user32.IsWindow(hwnd):
        user32.SetForegroundWindow(hwnd)


def single_instance(name='RUNKIT_single_instance'):
    handle = kernel32.CreateMutexW(None, False, name)
    if kernel32.GetLastError() != 183:
        return handle
    return None


RUN_KEY = 'Software\\Microsoft\\Windows\\CurrentVersion\\Run'


def set_start_with_windows(enabled, command):
    name = 'RUNKIT'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, name)
            except FileNotFoundError:
                pass


def launch_command(app_path):
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), 'pythonw.exe')
    if os.path.exists(pyw):
        exe = pyw
    return f'"{exe}" "{app_path}"'


class MSG(ctypes.Structure):
    _fields_ = [('hwnd', wt.HWND), ('message', wt.UINT), ('wParam', wt.WPARAM),
                ('lParam', wt.LPARAM), ('time', wt.DWORD), ('pt', wt.POINT)]


class Hotkeys(threading.Thread):
    def __init__(self, on_hotkey):
        super().__init__(daemon=True)
        self.on_hotkey = on_hotkey
        self.lock = threading.Lock()
        self.wanted = {}
        self.active = False
        self.registered = set()
        self.failed = set()
        self.ready = threading.Event()
        self.tid = None

    def run(self):
        self.tid = kernel32.GetCurrentThreadId()
        msg = MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self.ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY:
                table = {hid: name for name, (hid, mods, vk) in self._table().items()}
                name = table.get(msg.wParam)
                if name:
                    self.on_hotkey(name)
            elif msg.message == WM_APP + 1:
                self._apply()
        for hid in list(self.registered):
            user32.UnregisterHotKey(None, hid)

    def _table(self):
        with self.lock:
            return {name: (i + 1, mods, vk)
                    for i, (name, (mods, vk)) in enumerate(sorted(self.wanted.items()))}

    def _apply(self):
        for hid in list(self.registered):
            user32.UnregisterHotKey(None, hid)
        self.registered.clear()
        self.failed.clear()
        if not self.active:
            return
        for name, (hid, mods, vk) in self._table().items():
            if vk is None:
                continue
            if user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, vk):
                self.registered.add(hid)
            else:
                self.failed.add(name)

    def configure(self, binds, active):
        with self.lock:
            self.wanted = {name: parse_bind(text) for name, text in binds.items()}
            self.active = active
        self.ready.wait(2)
        user32.PostThreadMessageW(self.tid, WM_APP + 1, 0, 0)

    def stop(self):
        if self.tid:
            user32.PostThreadMessageW(self.tid, WM_QUIT, 0, 0)


INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x1
KEYEVENTF_KEYUP = 0x2
KEYEVENTF_SCANCODE = 0x8
RUNKIT_TAG = 1380665684


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [('dx', wt.LONG), ('dy', wt.LONG), ('mouseData', wt.DWORD),
                ('dwFlags', wt.DWORD), ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', wt.WORD), ('wScan', wt.WORD), ('dwFlags', wt.DWORD),
                ('time', wt.DWORD), ('dwExtraInfo', ctypes.c_size_t)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [('uMsg', wt.DWORD), ('wParamL', wt.WORD), ('wParamH', wt.WORD)]


class _INPUTS(ctypes.Union):
    _fields_ = [('mi', MOUSEINPUT), ('ki', KEYBDINPUT), ('hi', HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', wt.DWORD), ('u', _INPUTS)]


user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT


def _send(inp):
    return user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def mouse_move(dx, dy):
    inp = INPUT(type=INPUT_MOUSE)
    inp.u.mi = MOUSEINPUT(int(dx), int(dy), 0, MOUSEEVENTF_MOVE, 0, RUNKIT_TAG)
    return _send(inp)


MOUSEEVENTF_WHEEL = 0x800


def mouse_wheel(clicks=-1):
    inp = INPUT(type=INPUT_MOUSE)
    inp.u.mi = MOUSEINPUT(0, 0, (int(clicks) * 120) & 0xFFFFFFFF, MOUSEEVENTF_WHEEL, 0, RUNKIT_TAG)
    return _send(inp)


def key_tap(scan, hold=0.08):
    import time
    down = INPUT(type=INPUT_KEYBOARD)
    down.u.ki = KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE, 0, RUNKIT_TAG)
    up = INPUT(type=INPUT_KEYBOARD)
    up.u.ki = KEYBDINPUT(0, scan, KEYEVENTF_SCANCODE | KEYEVENTF_KEYUP, 0, RUNKIT_TAG)
    ok = _send(down)
    time.sleep(hold)
    return _send(up) and ok


_k32 = ctypes.WinDLL('kernel32', use_last_error=True)


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wt.DWORD), ('cntUsage', wt.DWORD), ('th32ProcessID', wt.DWORD),
        ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wt.DWORD),
        ('cntThreads', wt.DWORD), ('th32ParentProcessID', wt.DWORD),
        ('pcPriClassBase', ctypes.c_long), ('dwFlags', wt.DWORD),
        ('szExeFile', ctypes.c_wchar * 260),
    ]


_k32.CreateToolhelp32Snapshot.argtypes = (wt.DWORD, wt.DWORD)
_k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
_k32.Process32FirstW.argtypes = (wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
_k32.Process32FirstW.restype = wt.BOOL
_k32.Process32NextW.argtypes = (wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W))
_k32.Process32NextW.restype = wt.BOOL
_k32.CloseHandle.argtypes = (wt.HANDLE,)


def process_running(names):
    targets = {n.lower() for n in names}
    snap = _k32.CreateToolhelp32Snapshot(2, 0)
    if snap in (None, 0, ctypes.c_void_p(-1).value):
        return False
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = _k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() in targets:
                return True
            ok = _k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        _k32.CloseHandle(snap)
    return False
