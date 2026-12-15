import os
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GROW = os.path.join(HERE, 'samples', 'grow')
UNSURE = os.path.join(HERE, 'samples', 'unsure')
LOG = os.path.join(HERE, 'logs', 'app.log')
GROW_MAX_MB = 150
GROW_MAX_DAYS = 3
UNSURE_KEEP = 150
LOG_MAX_KB = 1024
LOG_KEEP_KB = 256

def _size(path):
    total = 0
    for root, dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total

def prune_grow(keep=None):
    if not os.path.isdir(GROW):
        return (0, 0.0)
    keep = os.path.abspath(keep) if keep else None
    entries = []
    for name in os.listdir(GROW):
        path = os.path.join(GROW, name)
        if not os.path.isdir(path):
            continue
        if os.path.abspath(path) == keep:
            continue
        entries.append((os.path.getmtime(path), path, _size(path)))
    entries.sort()
    total = sum(size for _, _, size in entries) + (_size(keep) if keep and os.path.isdir(keep) else 0)
    cutoff = time.time() - GROW_MAX_DAYS * 86400
    removed = 0
    freed = 0
    for mtime, path, size in entries:
        if mtime >= cutoff and total <= GROW_MAX_MB * 1024 * 1024:
            break
        shutil.rmtree(path, ignore_errors=True)
        total -= size
        freed += size
        removed += 1
    return (removed, freed / 1024 / 1024)

def prune_unsure():
    if not os.path.isdir(UNSURE):
        return 0
    files = sorted(
        (os.path.getmtime(os.path.join(UNSURE, name)), os.path.join(UNSURE, name))
        for name in os.listdir(UNSURE)
        if name.endswith('.png')
    )
    old = files[:-UNSURE_KEEP] if len(files) > UNSURE_KEEP else []
    for _, path in old:
        try:
            os.remove(path)
        except OSError:
            pass
    return len(old)

def trim_log():
    trimmed = False
    try:
        if os.path.getsize(LOG) <= LOG_MAX_KB * 1024:
            return trimmed
        with open(LOG, 'rb') as f:
            f.seek(-LOG_KEEP_KB * 1024, os.SEEK_END)
            data = f.read()
        data = data[data.find(b'\n') + 1:]
        with open(LOG, 'wb') as f:
            f.write(data)
        return True
    except OSError:
        return trimmed

def tidy_all():
    removed, freed = prune_grow()
    unsure = prune_unsure()
    trimmed = trim_log()
    return f'tidy: removed {removed} grow sessions ({freed:.0f} MB), {unsure} unsure captures' + (', trimmed log' if trimmed else '')
