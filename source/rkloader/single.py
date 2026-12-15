"""One RUNKIT Loader at a time. The lock is a Windows named mutex (Windows drops it by itself if the loader dies); a
second loader asks the open one to come to the front, over a local socket, and quits. The lock is let go when the
loader hands over to RUNKIT, so opening the loader while RUNKIT runs still shows "RUNKIT is already running".
A loader restarting itself (--updated after a self-update, --stopped after RUNKIT stopped) waits for the old one."""

import ctypes
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

MUTEX = 'Local\\RUNKIT_Loader'
SOCKET = 'RUNKIT_loader'
ERROR_ALREADY_EXISTS = 183
ASFW_ANY = -1


def _mutex():
    """(handle, mine): mine is False when another loader holds the lock."""
    k = ctypes.windll.kernel32
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateMutexW(None, False, MUTEX)
    if not h:
        return None, True
    if k.GetLastError() == ERROR_ALREADY_EXISTS:
        k.CloseHandle(h)
        return None, False
    return h, True


def poke():
    """Ask the open loader to come to the front. True if it answered."""
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(ASFW_ANY)
    except Exception:
        pass
    s = QLocalSocket()
    s.connectToServer(SOCKET)
    if not s.waitForConnected(1500):
        return False
    s.write(b'show')
    s.flush()
    s.waitForBytesWritten(1000)
    s.disconnectFromServer()
    return True


class Guard(QObject):
    """Holds the lock and answers a second loader with `wake`."""
    wake = Signal()

    def __init__(self, handle):
        super().__init__()
        self.handle = handle
        self.server = QLocalServer(self)
        QLocalServer.removeServer(SOCKET)
        self.server.listen(SOCKET)
        self.server.newConnection.connect(self._conn)

    def _conn(self):
        while self.server.hasPendingConnections():
            c = self.server.nextPendingConnection()
            c.readyRead.connect(lambda c=c: (c.readAll(), self.wake.emit(), c.disconnectFromServer()))

    def release(self):
        if self.server.isListening():
            self.server.close()
        if self.handle:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(self.handle))
            self.handle = None


def acquire(argv):
    """A Guard if this is the only loader; None if another one is open (it was asked to come forward)."""
    restarting = '--updated' in argv or '--stopped' in argv
    end = time.monotonic() + (15 if restarting else 0)
    while True:
        h, mine = _mutex()
        if mine:
            return Guard(h)
        if time.monotonic() >= end:
            break
        time.sleep(0.25)
    if '--autostart' not in argv:
        poke()
    return None
