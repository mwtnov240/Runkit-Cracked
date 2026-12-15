"""growwatch - GrowRecorder: log tap + result queue for the grow pipeline."""
import os
import queue

from PySide6.QtCore import QObject, Signal

import config


OUT = os.path.join(getattr(config, "HERE", os.getcwd()), "grow_samples")


class GrowRecorder(QObject):
    session_started = Signal(int)
    changed = Signal()

    def __init__(self, cfg=None):
        super().__init__()
        self.cfg = cfg if cfg is not None else {}
        self.role = None
        self.scanning = False
        self.results = queue.Queue()
        self._n = 0
        try:
            os.makedirs(OUT, exist_ok=True)
        except Exception:
            pass

    def on_event(self, ev):
        # The game-log format for grow events is not documented; scanning/timers work without it.
        return None

    def tick(self, hwnd=None, game_fg=False, picture=None):
        return None

    def emit_session(self):
        self._n += 1
        try:
            self.session_started.emit(self._n)
        except Exception:
            pass
