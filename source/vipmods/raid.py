"""raid - raid shield watcher (red shield on the minimap) + raid state."""
import time

import numpy as np

import gamescreen
import winapi


def clock(ts=None):
    try:
        if ts is None:
            ts = time.time()
        return time.strftime("%H:%M:%S", time.localtime(float(ts)))
    except Exception:
        return "--:--:--"


def span(now, start):
    try:
        d = max(0.0, float(now) - float(start))
    except Exception:
        return "0s"
    d = int(round(d))
    if d < 60:
        return "%ds" % d
    m, s = divmod(d, 60)
    if m < 60:
        return "%dm %02ds" % (m, s) if s else "%dm" % m
    h, m = divmod(m, 60)
    if h < 24:
        return "%dh %02dm" % (h, m) if m else "%dh" % h
    days, h = divmod(h, 24)
    return "%dd %dh" % (days, h)


class Raids:
    """Tracks the current/previous raid. current() -> {'start', 'last', 'seen'} or None."""

    def __init__(self):
        self.active = False
        self._cur = None
        self._last_end = 0.0
        self.last_read = None

    def current(self):
        return self._cur

    def start(self, now=None):
        now = time.time() if now is None else float(now)
        self._cur = {"start": now, "last": now, "seen": now, "n": 1}
        self.active = True
        return self._cur

    def resume(self, now=None):
        now = time.time() if now is None else float(now)
        if self._cur is None:
            return self.start(now)
        self._cur["last"] = now
        self._cur["seen"] = now
        self._cur["n"] = int(self._cur.get("n") or 1) + 1
        self.active = True
        return self._cur

    def end(self, now=None):
        now = time.time() if now is None else float(now)
        self.active = False
        self._last_end = now
        if self._cur is not None:
            self._cur["end"] = now
        return self._cur


class RaidWatch:
    """Captures the game window and looks for the red raid shield near the minimap."""

    # tuning (BGR thresholds for a saturated red shield icon)
    RED_MIN = 140
    OTHER_MAX = 105
    MIN_PIXELS = 90
    FRAC_X0 = 0.55   # right 45% of the screen
    FRAC_Y1 = 0.50   # top half
    DEBOUNCE = 2

    def __init__(self, raids, cfg, log=None):
        self.raids = raids
        self.cfg = cfg if cfg is not None else {}
        self.log = log or (lambda *a: None)
        self._events = []
        self._on = False
        self._off_n = 0
        self._on_n = 0
        self._last_tick = 0.0
        self.raid_watch = True
        self.last_score = 0

    def events(self):
        out = list(self._events)
        self._events.clear()
        return out

    def is_on(self):
        return bool(self._on)

    def _grab(self, hwnd):
        pic = gamescreen.picture(hwnd)
        if not isinstance(pic, dict):
            return None
        frame = pic.get("picture")
        client = pic.get("client")
        if frame is None or not client:
            return None
        x0, y0, x1, y1 = [int(v) for v in client]
        w, h = x1 - x0, y1 - y0
        if w < 100 or h < 100:
            return None
        try:
            img = frame.grab_bgr(x0, y0, w, h)
        except Exception:
            try:
                img = frame.grab_bgr(0, 0, w, h)
            except Exception:
                return None
        return img

    def _shield(self, img):
        try:
            arr = np.asarray(img)
            if arr.ndim != 3 or arr.shape[2] < 3:
                return 0
            h, w = arr.shape[0], arr.shape[1]
            x0 = int(w * self.FRAC_X0)
            y1 = int(h * self.FRAC_Y1)
            reg = arr[0:y1, x0:w, :3]
            b = reg[:, :, 0].astype(np.int16)
            g = reg[:, :, 1].astype(np.int16)
            r = reg[:, :, 2].astype(np.int16)
            mask = (r >= self.RED_MIN) & (g <= self.OTHER_MAX) & (b <= self.OTHER_MAX)
            mask &= (r * 10 >= g * 18) & (r * 10 >= b * 18)
            cnt = int(mask.sum())
            area = int(reg.shape[0] * reg.shape[1]) or 1
            if cnt > area * 0.25:
                return 0  # whole area is red: menu / fade / not a shield icon
            self.last_score = cnt
            return cnt
        except Exception:
            return 0

    def tick(self, hwnd=None, game_fg=False):
        try:
            now = time.time()
            if now - self._last_tick < 0.15:
                return
            self._last_tick = now
            if not self.cfg.get("raid_watch", True):
                return
            if not hwnd:
                return
            try:
                if winapi.user32.IsIconic(hwnd):
                    # minimized: cannot see the minimap
                    return
            except Exception:
                pass
            if not game_fg and not self.cfg.get("raid_background", True):
                return
            img = self._grab(hwnd)
            if img is None:
                return
            cnt = self._shield(img)
            try:
                self.raids.last_read = (now, cnt)
            except Exception:
                pass
            seen = cnt >= self.MIN_PIXELS
            if seen:
                self._on_n += 1
                self._off_n = 0
            else:
                self._off_n += 1
                self._on_n = 0
            if not self._on and self._on_n >= self.DEBOUNCE:
                self._on = True
                was_active = bool(self.raids.active)
                cur = self.raids.current()
                if not was_active:
                    recent_end = cur.get("end") if isinstance(cur, dict) else None
                    if recent_end and now - float(recent_end) < 30.0:
                        self.raids.resume(now)
                        self._events.append("resume")
                    else:
                        self.raids.start(now)
                        self._events.append("alert")
                else:
                    self.raids.resume(now)
                    self._events.append("resume")
            elif self._on and self._off_n >= self.DEBOUNCE:
                self._on = False
                if self.raids.active:
                    self.raids.end(now)
                    self._events.append("end")
        except Exception as e:
            try:
                self.log("raid: watch error %r" % (e,))
            except Exception:
                pass
