"""The loader updates itself: download the new RUNKITLoader.exe, check its signature, swap it in, start it."""

import glob
import os
import shutil
import subprocess
import sys
from . import VERSION, api, device
from .payload import BuildError, sha256_file, verify_manifest
from .pubkey import PUBLIC_KEY


def cmp_version(a, b):
    def split(v):
        main, _, pre = str(v or '0').partition('-')
        return [int(x) if x.isdigit() else 0 for x in main.split('.')], pre

    an, ap = split(a)
    bn, bp = split(b)
    n = max(len(an), len(bn))
    an = an + [0] * (n - len(an))
    bn = bn + [0] * (n - len(bn))
    if an != bn:
        return 1 if an > bn else -1
    if ap == bp:
        return 0
    if not ap or not bp:
        return -1 if ap else 1
    return 1 if ap > bp else -1


def frozen():
    return bool(getattr(sys, 'frozen', False) and sys.executable.lower().endswith('.exe'))


def fresh_env():
    """Environment for starting another copy of the loader: PyInstaller unpacks it anew (see apply())."""
    return {**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1', 'RUNKIT_FRESH': '1'}


def newer(info):
    return bool(info and cmp_version(info.get('version'), VERSION) > 0)


def clean_old():
    if not frozen():
        return
    for p in glob.glob(sys.executable + '.old*') + glob.glob(sys.executable + '.new'):
        try:
            os.remove(p)
        except OSError:
            pass


def apply(info, progress=None):
    """Downloads and checks the new loader, swaps it in and starts it. The caller then quits."""
    import base64
    if not frozen():
        raise BuildError('Running from source: update with git, not the loader.')
    raw = base64.b64decode(info['manifest'])
    sig = base64.b64decode(info['sig'])
    m = verify_manifest(raw, sig, base64.b64decode(PUBLIC_KEY), kind='loader')
    os.makedirs(device.HOME, exist_ok=True)
    new = os.path.join(device.HOME, f'RUNKITLoader-{m["version"]}.exe')
    if not (os.path.exists(new) and os.path.getsize(new) == m['size'] and sha256_file(new) == m['sha256']):
        api.download(info['url'], None, new, m['size'], progress)
        if sha256_file(new) != m['sha256']:
            os.remove(new)
            raise BuildError('The new loader came down damaged. Try again.')
    exe = sys.executable
    staged = exe + '.new'
    old = exe + '.old'
    n = 0
    while os.path.exists(old):
        n += 1
        old = f'{exe}.old{n}'
    try:
        shutil.copyfile(new, staged)
        if sha256_file(staged) != m['sha256']:
            os.remove(staged)
            raise BuildError('The new loader came down damaged. Try again.')
        os.replace(exe, old)
        try:
            os.replace(staged, exe)
        except OSError:
            os.replace(old, exe)
            raise
        try:
            os.remove(new)
        except OSError:
            pass
    except OSError as e:
        raise BuildError(f"Couldn't update the loader in its folder ({e.strerror or e}). "
                         "Download it again from runkit.cc/download and open that one.")
    subprocess.Popen([exe, '--updated'], close_fds=True, env=fresh_env(),
                     creationflags=getattr(subprocess, 'DETACHED_PROCESS', 0))
