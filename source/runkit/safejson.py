import json
import os
import time

TRIES = 8

def _replace(src, dst):
    for i in range(TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if i == TRIES - 1:
                raise
            time.sleep(0.05 * (i + 1))

def write(path, data, indent=1):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=indent)
        f.flush()
        os.fsync(f.fileno())
    if os.path.exists(path):
        try:
            _replace(path, path + '.bak')
        except OSError:
            pass
    _replace(tmp, path)

def read(path):
    broken_suffix = '.broken'
    p = path
    restored = False
    for candidate in (p, p + '.bak'):
        try:
            with open(candidate, encoding='utf-8') as f:
                data = json.load(f)
        except FileNotFoundError:
            continue
        except (OSError, ValueError):
            restored = restored or candidate == p
            continue
        if restored:
            try:
                _replace(p, p + broken_suffix)
            except OSError:
                pass
        return data
    if restored:
        try:
            _replace(p, p + broken_suffix)
        except OSError:
            pass
    return None
