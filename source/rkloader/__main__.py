"""python -m rkloader (from source) or RUNKITLoader.exe. --selftest checks the bundle has what RUNKIT needs."""

import gc
import os
import subprocess
import sys


def selftest():
    """Imports everything RUNKIT needs and writes the result to the path after --selftest (a windowed exe has no
console to print to)."""
    import importlib
    import json
    from rkloader import _provides
    bad = []
    for name in _provides.MODULES:
        try:
            importlib.import_module(name)
        except Exception as e:
            bad.append(f'{name}: {e}')
    try:
        from rkloader import discord_app
        sdk = discord_app.loadable()
    except Exception:
        sdk = False
    try:
        from rkloader import trust
        roots = trust.bundled()
    except Exception:
        roots = False
    i = sys.argv.index('--selftest')
    if len(sys.argv) > i + 1:
        with open(sys.argv[i + 1], 'w', encoding='utf-8') as f:
            json.dump({'ok': not bad, 'checked': len(_provides.MODULES), 'missing': bad,
                       'discord_sdk': sdk, 'roots': roots}, f)
    return 1 if bad else 0


def smoke(out):
    """--smoke <file>: opens the real loader windows invisibly (offscreen), runs them for 6 s, writes what happened to
<file>, and exits without ever starting RUNKIT. Errors go to the file, never to a dialog on the screen."""
    import json
    import traceback
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
    os.environ.setdefault('QT_QPA_FONTDIR', 'C:/Windows/Fonts')
    res = {'ok': False}
    try:
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QApplication
        from rkloader.app import Controller
        from rkloader.ui import app_icon
        app = QApplication(sys.argv[:1])
        app.setWindowIcon(app_icon())
        ctl = Controller(app, sys.argv[:1])
        ctl.result = None
        ctl.start()
        seen = {}

        def look():
            seen.update({
                'state': getattr(ctl, 'state', None),
                'signin_shown': ctl.signin.isVisible(),
                'main_shown': ctl.main.isVisible(),
                'title': (ctl.signin if ctl.signin.isVisible() else ctl.main).windowTitle(),
            })
            app.quit()

        QTimer.singleShot(6000, look)
        app.exec()
        res = {'ok': bool(seen.get('signin_shown') or seen.get('main_shown')),
               'icon': not app_icon().isNull(), **seen}
    except Exception:
        res['error'] = traceback.format_exc()
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(res, f)
    os._exit(0 if res['ok'] else 1)


def fresh_start():
    """A loader started by an older one (after a self-update, or reopened when RUNKIT stopped) without a fresh unpack
is running from that loader's temp folder, which disappears when it exits: start again, unpacked anew."""
    if (getattr(sys, 'frozen', False)
            and ('--updated' in sys.argv or '--stopped' in sys.argv)
            and not os.environ.get('RUNKIT_FRESH')):
        subprocess.Popen([sys.executable, *sys.argv[1:]], close_fds=True,
                         env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1', 'RUNKIT_FRESH': '1'},
                         creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
        os._exit(0)


def main():
    fresh_start()
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if '--smoke' in sys.argv[:-1]:
        smoke(sys.argv[sys.argv.index('--smoke') + 1])
    from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle
    import shiboken6

    class QuickTips(QProxyStyle):
        def styleHint(self, hint, opt=None, widget=None, ret=None):
            if hint == QStyle.SH_ToolTip_WakeUpDelay:
                return 300
            return super().styleHint(hint, opt, widget, ret)

    from rkloader.app import Controller
    from rkloader.ui import app_icon
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p('RUNKIT.Loader'))
    except Exception:
        pass
    app = QApplication(sys.argv)
    from rkloader import single
    guard = single.acquire(sys.argv)
    if guard is None:
        sys.exit(0)
    app.setApplicationName('RUNKIT Loader')
    app.setStyle(QuickTips(app.style()))
    app.setWindowIcon(app_icon())
    ctl = Controller(app, list(sys.argv))
    guard.wake.connect(ctl.bring_front)
    ctl.start()
    app.exec()
    guard.release()
    result = ctl.result
    for w in (ctl.signin, ctl.main):
        w.close()
        w.deleteLater()
    del ctl
    app.processEvents()
    shiboken6.delete(app)
    del app
    gc.collect()
    if result:
        from rkloader import runner
        build, ctx = result
        sys.exit(runner.run(build, ctx))


if __name__ == '__main__':
    main()
