"""This PC: where the loader keeps things, its hardware id, and the saved sign-in (encrypted with Windows DPAPI, so
the file is useless on another PC or another Windows account)."""

import ctypes
import ctypes.wintypes as wt
import hashlib
import json
import os
import sys
import winreg

ROOT = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'RUNKIT')
if not getattr(sys, 'frozen', False) and os.environ.get('RUNKIT_LOADER_HOME'):
    ROOT = os.environ['RUNKIT_LOADER_HOME']
APP = os.path.join(ROOT, 'app')
BUILDS = os.path.join(ROOT, 'builds')
HOME = os.path.join(ROOT, 'loader')
SESSION = os.path.join(HOME, 'session.bin')
SETTINGS = os.path.join(HOME, 'settings.json')
STOPPED = os.path.join(HOME, 'stopped.json')
ENTROPY = b'RUNKIT-loader-session-v1'


def hwid():
    """A stable id for this PC: sha256 of Windows' MachineGuid and the system drive's serial. Only the hash leaves
the PC."""
    guid = ''
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, 'SOFTWARE\\Microsoft\\Cryptography', 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid = winreg.QueryValueEx(k, 'MachineGuid')[0]
    except OSError:
        pass
    serial = wt.DWORD(0)
    drive = (os.environ.get('SystemDrive') or 'C:') + '\\'
    ctypes.windll.kernel32.GetVolumeInformationW(drive, None, 0, ctypes.byref(serial), None, None, None, 0)
    return hashlib.sha256(f'RUNKIT-HWID-v1|{guid}|{serial.value:08X}'.encode()).hexdigest()


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', wt.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b))
    return _Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi(data, protect):
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    src, _a = _blob(data)
    ent, _b = _blob(ENTROPY)
    out = _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if protect:
        ok = fn(ctypes.byref(src), 'RUNKIT', ctypes.byref(ent), None, None, 1, ctypes.byref(out))
    else:
        ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 1, ctypes.byref(out))
    if not ok:
        raise OSError('DPAPI failed')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def save_session(refresh):
    os.makedirs(HOME, exist_ok=True)
    tmp = SESSION + '.new'
    with open(tmp, 'wb') as f:
        f.write(_dpapi(refresh.encode(), True))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, SESSION)


def load_session():
    try:
        return _dpapi(open(SESSION, 'rb').read(), False).decode()
    except Exception:
        return None


def forget_session():
    try:
        os.remove(SESSION)
    except OSError:
        pass


def settings():
    try:
        return json.load(open(SETTINGS, encoding='utf-8'))
    except Exception:
        return {}


def save_settings(s):
    os.makedirs(HOME, exist_ok=True)
    with open(SETTINGS + '.new', 'w', encoding='utf-8') as f:
        json.dump(s, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(SETTINGS + '.new', SETTINGS)


def runkit_running():
    """RUNKIT holds a named mutex while it runs (winapi.single_instance in RUNKIT)."""
    h = ctypes.windll.kernel32.OpenMutexW(0x100000, False, 'RUNKIT_single_instance')
    if h:
        ctypes.windll.kernel32.CloseHandle(h)
        return True
    return False
