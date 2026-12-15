import time
import winreg

import numpy as np

import winapi

REF_W, REF_H = 2560, 1440
MATCH = 0.3
REG = 'Software\\Kefir\\ROB RUN'
MODES = {0: 'fullscreen', 1: 'borderless', 2: 'maximized', 3: 'windowed'}
CHOICES = ['1280x720', '1280x960', '1280x1024', '1366x768', '1440x1080', '1600x900', '1680x1050', '1920x1080', '1920x1200', '2560x1080', '2560x1440', '2560x1600', '3440x1440', '3840x1600', '3840x2160']
choice = 'auto'
_saved = (0.0, None)
_bars = {}
last = {}


def set_choice(value):
    global choice
    choice = value if value in CHOICES else 'auto'


def ui_scale(w, h):
    if w <= 0 or h <= 0:
        return 1.0
    return (w / REF_W) ** (1 - MATCH) * (h / REF_H) ** MATCH


def k(rect):
    l, t, r, b = rect
    return ui_scale(r - l, b - t)


def saved_resolution():
    global _saved
    h = 'h'
    w = 'w'
    saved_t, saved = _saved
    if time.time() - saved_t < 5:
        return saved
    saved = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG) as key:
            values = {}
            i = 0
            while True:
                try:
                    name, value, _typ = winreg.EnumValue(key, i)
                except OSError:
                    break
                i += 1
                if 'Default' in name or not isinstance(value, int):
                    continue
                for suffix, field in (('Screenmanager Resolution Width_h', w), ('Screenmanager Resolution Height_h', h), ('Screenmanager Fullscreen mode_h', 'mode')):
                    if name.startswith(suffix):
                        values[field] = value
            if values.get(w, 0) > 0 and values.get(h, 0) > 0:
                saved = (values[w], values[h], values.get('mode', 1))
    except OSError:
        pass
    _saved = (time.time(), saved)
    return saved


def fit(rect, w, h):
    l, t, r, b = rect
    rw, rh = r - l, b - t
    if rw <= 0 or rh <= 0 or w <= 0 or h <= 0 or abs(rw / rh - w / h) < 0.01:
        return rect
    if rw / rh > w / h:
        nw = round(rh * w / h)
        x = l + (rw - nw) // 2
        return (x, t, x + nw, b)
    nh = round(rw * h / w)
    y = t + (rh - nh) // 2
    return (l, y, r, y + nh)


def _black(x, y, w, h):
    if w < 2 or h < 2:
        return True
    try:
        buf = np.frombuffer(winapi.grab_small(int(x), int(y), int(w), int(h)), np.uint8)
    except Exception:
        return False
    return buf.size > 0 and float((buf.reshape(-1, 4)[:, :3].max(1) < 12).mean()) >= 0.9


def _bars_black(client, pic):
    key = (client, pic)
    cached = _bars.get(key)
    if cached and time.time() - cached[0] < 10:
        return cached[1]
    F, J, K, L = client
    A, B, C, D = pic
    if A > F:
        black = _black(F + 1, B + (D - B) // 4, A - F - 2, (D - B) // 2) and _black(C + 1, B + (D - B) // 4, K - C - 2, (D - B) // 2)
    else:
        black = _black(A + (C - A) // 4, J + 1, (C - A) // 2, B - J - 2) and _black(A + (C - A) // 4, D + 1, (C - A) // 2, L - D - 2)
    _bars.clear()
    _bars[key] = (time.time(), black)
    return black


def picture(hwnd):
    client = winapi.client_rect(hwnd)
    F, G, H, I = client
    rect = client
    why = 'window'
    saved = saved_resolution()
    if choice != 'auto':
        cw, ch = (int(x) for x in choice.split('x'))
        rect, why = fit(client, cw, ch), 'you picked'
    elif saved and saved[2] == 1:
        fitted = fit(client, saved[0], saved[1])
        if fitted != client and _bars_black(client, fitted):
            rect, why = fitted, 'black bars'
    last.update(
        client=(H - F, I - G),
        picture=(rect[2] - rect[0], rect[3] - rect[1]),
        why=why,
        mode=MODES.get(saved[2]) if saved else None,
        k=k(rect),
    )
    return rect


def frame(rect, anchor='right'):
    top = 'topright'
    l, t, r, b = rect
    s = k(rect)
    w, h = REF_W * s, REF_H * s
    x = r - w if anchor in ('right', top) else l
    y = t if anchor in ('topleft', top) else (t + b) / 2 - h / 2
    return (int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h)))


def describe():
    if not last:
        return 'game not running'
    C, D = last['picture']
    text = f'{C}\u00d7{D}'
    if last.get('why') == 'black bars':
        text += ' (black bars)'
    elif last.get('why') == 'you picked':
        text += ' (your pick)'
    if last.get('mode') and choice == 'auto':
        text += f' {last["mode"]}'
    return text + f' \u00b7 UI {last["k"]:.2f}\u00d7'
