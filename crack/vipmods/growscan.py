"""growscan - table scan placeholder + value/description helpers for grow tables."""
import time

PLANT_PRICE = {
    "growing-bush": 75,
    "mature-bush": 240,
    "hard-crystals": 420,
    "crystalline-concentrate": 950,
    "quality-reagents": 520,
    "pure-powder-bag": 800,
    "powder-bag": 400,
    "reagent-canisters": 300,
}


def money(v):
    try:
        n = int(round(float(v or 0)))
    except Exception:
        n = 0
    return "${:,}".format(n)


def _slot_plants(table, slots):
    out = []
    if isinstance(slots, (list, tuple)):
        for s in slots:
            if isinstance(s, dict):
                p = s.get("plant") or s.get("name") or s.get("id")
                if p:
                    out.append(str(p))
            elif isinstance(s, str) and s:
                out.append(s)
        if out:
            return out
    p = table.get("plant") or table.get("layout") or "growing-bush"
    return [str(p)] * (len(slots) if isinstance(slots, (list, tuple)) and slots else 6)


def describe(table, slots=None):
    plants = _slot_plants(table if isinstance(table, dict) else {}, slots)
    seen = {}
    for p in plants:
        seen[p] = seen.get(p, 0) + 1
    parts = ["%s x%d" % (k.replace("-", " "), v) for k, v in sorted(seen.items(), key=lambda kv: (-kv[1], kv[0]))]
    return ", ".join(parts) if parts else "empty"


def table_value(table, slots=None, cfg=None):
    plants = _slot_plants(table if isinstance(table, dict) else {}, slots)
    total = 0.0
    for p in plants:
        total += float(PLANT_PRICE.get(p, 100))
    return total


class GrowScan:
    """Minimal scan object; the Grow page drives timers directly (manual start/mark)."""

    def __init__(self, model, farm=None, only=None):
        self.model = model
        self.farm = farm if farm is not None else getattr(model, "here", 1)
        self.only = only
        self.counted = False
        self.goal = 0
        self.k = 0
        self.done = []
        self.prev = False
        self.again = False
        self.full = False
        self._t0 = time.time()

    def tick(self, now=None, game_fg=False):
        return None

    def idle(self, now=None):
        now = time.time() if now is None else float(now)
        return now - self._t0 > 300.0

    def feed(self, tid, slots=None):
        return None

    def closed(self, tid):
        return None
