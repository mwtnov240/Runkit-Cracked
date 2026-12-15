"""Runs a RUNKIT build inside this process: its code from memory, its files in the app folder, and a heartbeat that
stops it when the server says so (switched off, VIP ended, blocked, signed out) or after GRACE without the server."""

import importlib
import json
import os
import subprocess
import sys
import threading
import time
import types
from . import VERSION, api, device

GRACE = 21600
RETRY = 120


def loader_command(*args):
    """The command line that starts the loader again (also what RUNKIT's Start with Windows should use)."""
    if getattr(sys, 'frozen', False):
        return [sys.executable, *args]
    exe = sys.executable
    w = os.path.join(os.path.dirname(exe), 'pythonw.exe')
    return [w if os.path.exists(w) else exe, '-m', 'rkloader', *args]


def reopen_loader(*args):
    root = None if getattr(sys, 'frozen', False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    from rkloader.selfupdate import fresh_env
    subprocess.Popen(loader_command(*args), cwd=root, close_fds=True, env=fresh_env(),
                     creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))


def quit_qt():
    from PySide6.QtCore import QMetaObject, Qt
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app is not None:
        QMetaObject.invokeMethod(app, 'quit', Qt.QueuedConnection)


class Heartbeat(threading.Thread):
    def __init__(self, ctx, on_stop=None):
        super().__init__(daemon=True, name='runkit-heartbeat')
        self.ctx = ctx
        self.last = {'state': 'ok'}
        self.halt = threading.Event()
        self.on_stop = on_stop or self.stop_runkit
        self.wait = ctx['check']
        self.last_ok = time.time()

    def beat(self):
        c = self.ctx
        try:
            r = api.heartbeat(c['refresh'], c['hwid'], c['build'], c['channel'])
            self.last_ok = time.time()
            self.last = r
            self.wait = max(60, int(r.get('check') or c['check']))
            state = r.get('state')
            if state in ('signed_out', 'blocked', 'killed', 'changed'):
                return state, r
            return None, None
        except api.ApiError as e:
            self.wait = RETRY
            if e.code != 'slow_down' and time.time() - self.last_ok > GRACE:
                return 'offline', {}
            return None, None

    def run(self):
        while not self.halt.wait(self.wait):
            state, r = self.beat()
            if state:
                self.on_stop(state, r)
                return

    def stop_runkit(self, state, r):
        try:
            os.makedirs(device.HOME, exist_ok=True)
            with open(device.STOPPED, 'w', encoding='utf-8') as f:
                json.dump({'reason': state, 'message': r.get('message', ''), 'tier': r.get('tier'),
                           'at': time.time()}, f)
            reopen_loader('--stopped')
        except Exception:
            pass
        quit_qt()
        threading.Timer(20, lambda: os._exit(0)).start()


def runtime_module(ctx, beat):
    rt = types.ModuleType('rk_runtime')
    rt.__doc__ = 'Set by the RUNKIT Loader. Absent when RUNKIT runs from source.'
    rt.EDITION = ctx['edition']
    rt.CHANNEL = ctx['channel']
    rt.VERSION = ctx['version']
    rt.BUILD = ctx['build']
    rt.USER = ctx.get('user') or ''
    rt.TESTER = bool(ctx.get('tester'))
    rt.LOADER = VERSION
    rt.APP_DIR = device.APP
    rt.status = lambda: dict(beat.last)
    rt.update_ready = lambda: bool(beat.last.get('update'))
    rt.start_command = lambda: subprocess.list2cmdline(loader_command('--autostart'))
    return rt


def run(build, ctx):
    """build: payload.Build (decrypted). ctx: build, version, edition, channel, refresh, hwid, check, user, tester.
Returns RUNKIT's exit code."""
    from .payload import MemoryImporter
    build.extract(device.APP)
    os.chdir(device.APP)
    MemoryImporter(build.code, device.APP).install()
    beat = Heartbeat(ctx)
    sys.modules['rk_runtime'] = runtime_module(ctx, beat)
    sys.argv = [sys.argv[0]]
    beat.start()
    entry = importlib.import_module(build.meta.get('entry', 'app'))
    try:
        entry.main()
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 0
    except Exception:
        import traceback
        log = getattr(sys.modules.get('engine'), 'log', None)
        if log:
            log('fatal ' + traceback.format_exc())
        raise
    finally:
        beat.halt.set()
    return 0
