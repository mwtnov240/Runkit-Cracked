"""afk - anti-AFK guard: nudges the game with configured keys while the user is idle."""
import time

import winapi


class AntiAfk:
    def __init__(self, cfg, log=None, pop=None, front=None, kicked=None):
        self.cfg = cfg if cfg is not None else {}
        self.log = log or (lambda *a: None)
        self.pop = pop
        self.front = front
        self.kicked = kicked
        self._last_real = time.time()
        self._last_inject = 0.0
        self._last_kick = 0.0
        self._history = []
        self._tick_n = 0

    # -- app integration -------------------------------------------------
    def prime(self, events=None):
        try:
            self._history = list(events or [])[-60:]
        except Exception:
            self._history = []

    def on_event(self, ev):
        try:
            if not isinstance(ev, dict):
                return
            kind = ev.get("kind")
            st = ev.get("state") or ""
            if kind == "state" and st in ("WaitStartMainMenuInput", "MainMenu"):
                now = time.time()
                if now - self._last_kick > 45 and self.real_idle() >= 15:
                    self._last_kick = now
                    if callable(self.kicked):
                        self.kicked(now)
        except Exception:
            pass

    def real_idle(self):
        return max(0.0, time.time() - self._last_real)

    def on(self):
        try:
            return bool(self.cfg.get("afk_guard", True))
        except Exception:
            return True

    # -- internals -------------------------------------------------------
    def _keys(self):
        raw = str(self.cfg.get("afk_keys", "ws") or "ws").lower()
        keys = [c for c in raw if c.isalnum() or c == " "]
        return keys or ["w"]

    def tick(self, hwnd=None, game_fg=False):
        try:
            now = time.time()
            self._tick_n += 1
            try:
                idle = float(winapi.idle_seconds())
            except Exception:
                idle = 999.0
            # genuine user activity: OS idle timer small and not caused by our own injection
            if now - self._last_inject > 2.5 and idle < 1.2:
                self._last_real = now
            if not self.on() or not hwnd:
                return
            try:
                every = float(self.cfg.get("afk_every", 60) or 60)
            except Exception:
                every = 60.0
            if every < 10:
                every = 10.0
            if self.real_idle() < every:
                return
            if self._last_inject and (now - self._last_inject) < every:
                return
            # only inject while the game is in front (SendInput goes to the foreground window)
            is_front = bool(game_fg)
            try:
                if callable(self.front):
                    is_front = bool(self.front())
            except Exception:
                pass
            if not is_front:
                return
            keys = self._keys()
            key = keys[int(now / max(1.0, every)) % len(keys)]
            try:
                winapi.key_tap(key)
            except TypeError:
                winapi.key_tap(key, 0.05)
            self._last_inject = now
            self.log("afk: nudged the game with %r" % (key,))
        except Exception as e:
            try:
                self.log("afk: tick failed %r" % (e,))
            except Exception:
                pass
