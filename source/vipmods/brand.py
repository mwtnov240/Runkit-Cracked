"""brand - change the RUNKIT menu wordmark in the top-left to 'RUNKIT (CRACKED)'."""
from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont, QFontMetricsF

TARGET = "RUNKIT (CRACKED)"
_done = False


def _patch_widgets():
    global _done
    if _done:
        return True
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is None:
        return False
    changed = False
    for w in app.allWidgets():
        try:
            if type(w).__name__ == "Wordmark" and getattr(w, "text", None) == "RUNKIT":
                base = float(getattr(w, "size_", 21) or 21)
                size = min(base, 15.0)
                f = QFont(w.f)
                try:
                    f.setPointSizeF(size * 0.75)
                except Exception:
                    pass
                fm = QFontMetricsF(f)
                width = int(fm.horizontalAdvance(TARGET) + 14)
                w.f = f
                w.size_ = size
                w.text = TARGET
                w.setFixedSize(width, int(round(size * 1.25)))
                w.update()
                changed = True
        except Exception:
            pass
    if changed:
        _done = True
    return _done


def _attempt(n=0):
    try:
        if _patch_widgets():
            return
    except Exception:
        pass
    if n < 40:
        QTimer.singleShot(250, lambda: _attempt(n + 1))


def schedule():
    try:
        QTimer.singleShot(200, _attempt)
    except Exception:
        pass
