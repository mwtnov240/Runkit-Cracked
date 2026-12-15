"""surrender - clear grow/bench/desk state after a wipe, keeping a backup copy."""
import os
import shutil
import time

import config


def reset(ctx=None):
    here = getattr(config, "HERE", os.getcwd())
    backup = os.path.join(here, "backups", "surrender_" + time.strftime("%Y%m%d_%H%M%S"))
    try:
        os.makedirs(backup, exist_ok=True)
    except Exception:
        pass
    try:
        for name in list(os.listdir(here)):
            low = name.lower()
            if low.endswith(".json") and (low.startswith("grow") or low.startswith("bench") or low.startswith("launder") or low.startswith("desk")):
                try:
                    shutil.copyfile(os.path.join(here, name), os.path.join(backup, name))
                except Exception:
                    pass
    except Exception:
        pass
    try:
        gm = getattr(ctx, "grow_model", None) if ctx is not None else None
        if gm is not None:
            gm.tables.clear()
            gm.round = {}
            gm.save()
        bm = getattr(ctx, "bench_model", None) if ctx is not None else None
        if bm is not None:
            bm.tables.clear() if hasattr(bm, "tables") else None
            if hasattr(bm, "benches"):
                bm.benches = {}
            if hasattr(bm, "reset"):
                try:
                    bm.reset()
                except Exception:
                    pass
            try:
                bm.save()
            except Exception:
                pass
        desk = getattr(ctx, "desk", None) if ctx is not None else None
        if desk is not None:
            for attr in ("reset", "clear"):
                fn = getattr(desk, attr, None)
                if callable(fn):
                    try:
                        fn()
                        break
                    except Exception:
                        pass
    except Exception:
        pass
    return backup
