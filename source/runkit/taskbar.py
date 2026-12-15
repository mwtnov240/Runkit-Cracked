import ctypes
from ctypes import wintypes
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QWidget

APP_ID = 'RUNKIT.App'
WM_SYSCOMMAND = 274
SC_RESTORE = 61728
GA_ROOT = 2
TASKBAR_CLASSES = {'Shell_TrayWnd', 'Shell_SecondaryTrayWnd', 'TaskListThumbnailWnd'}


def mouse_on_taskbar():
    try:
        user32 = ctypes.windll.user32
        pt = wintypes.POINT()
        if not user32.GetCursorPos(ctypes.byref(pt)):
            return False
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.GetAncestor.restype = wintypes.HWND
        user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        hwnd = user32.GetAncestor(user32.WindowFromPoint(pt), GA_ROOT)
        if not hwnd:
            return False
        buf = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, buf, 64)
        return buf.value in TASKBAR_CLASSES
    except Exception:
        return False


def set_app_id(app_id=APP_ID):
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except Exception:
        pass


class TaskbarTab(QWidget):
    def __init__(self, on_click, on_close, title, log=None):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint)
        self.on_click = on_click
        self.on_close = on_close
        self.log = log or (lambda msg: None)
        self.quitting = False
        self.setWindowTitle(title)
        self.setWindowOpacity(0.0)
        self.setGeometry(-32000, -32000, 1, 1)

    def start(self):
        self.showMinimized()

    def nativeEvent(self, kind, message):
        if bytes(kind) == b'windows_generic_MSG':
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == WM_SYSCOMMAND and (msg.wParam & 65520) == SC_RESTORE:
                self.restored('restore')
                return (True, 0)
        return (False, 0)

    def changeEvent(self, e):
        if e.type() == QEvent.WindowStateChange and self.isVisible() and not self.isMinimized():
            QTimer.singleShot(0, self.showMinimized)
            self.restored('state change')
        super().changeEvent(e)

    def restored(self, how):
        if mouse_on_taskbar():
            QTimer.singleShot(0, self.on_click)
            return
        self.log(f'taskbar tab: {how} without a taskbar click (Alt+Tab?), menu left closed')

    def closeEvent(self, e):
        if self.quitting:
            return super().closeEvent(e)
        e.ignore()
        QTimer.singleShot(0, self.on_close)
