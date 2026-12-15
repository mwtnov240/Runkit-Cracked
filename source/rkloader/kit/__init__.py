"""RUNKIT's look, for the loader: the RUNKIT brand theme, and the RK mark from kit/mark.py (the loader has no
assets folder, so theme.mark() reads it from there)."""

from . import theme as _theme

_theme.set_menu({'menu_theme': 'runkit'})


def _mark():
    if _theme._mark is None:
        import base64
        from PySide6.QtGui import QPixmap
        from . import mark
        pm = QPixmap()
        pm.loadFromData(base64.b64decode(mark.PNG), 'PNG')
        _theme._mark = pm
    return _theme._mark


_theme.mark = _mark
