"""benches - workbench timer model, watcher and alerts (manual timers driven by BenchPage)."""
import json
import os
import time

import config


SLOTS_PER_BENCH = 4
BENCH_COUNT = 2


def fmt_left(s):
    try:
        s = max(0, int(round(float(s or 0))))
    except Exception:
        s = 0
    if s < 60:
        return "%ds" % s
    m = s // 60
    if m < 60:
        return "%dm" % m
    h = m // 60
    m = m % 60
    if h < 24:
        return ("%dh %02dm" % (h, m)) if m else ("%dh" % h)
    d = h // 24
    h = h % 24
    return "%dd %dh" % (d, h)


def sure_cid(slot):
    if not isinstance(slot, dict):
        return None
    cid = slot.get("cid") or slot.get("cargo") or ""
    if not cid:
        nm = str(slot.get("name") or "").strip()
        cid = nm.lower().replace(" ", "-") if nm else ""
    return cid or None


def slot_name(num, cid=None):
    try:
        return str(int(num) + 1)
    except Exception:
        return str(num)


def shown_name(slot):
    if isinstance(slot, dict):
        nm = slot.get("name")
        if nm:
            return str(nm)
        cid = slot.get("cid")
        if cid:
            try:
                import cargo
                it = getattr(cargo, "BY_ID", {}).get(cid)
                if isinstance(it, dict) and it.get("name"):
                    return str(it["name"])
            except Exception:
                pass
    return "Cargo"


def _default_benches():
    out = {}
    for i in range(1, BENCH_COUNT + 1):
        bid = str(i)
        out[bid] = {
            "id": bid,
            "num": i,
            "name": "Workbench %d" % i,
            "slots": [{"empty": True} for _ in range(SLOTS_PER_BENCH)],
        }
    return out


class BenchModel:
    def __init__(self):
        self.path = os.path.join(getattr(config, "HERE", os.getcwd()), "bench_model.json")
        self.benches = {}
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict) and isinstance(d.get("benches"), dict) and d["benches"]:
                self.benches = d["benches"]
                return
        except Exception:
            pass
        if not self.benches:
            self.benches = _default_benches()

    def save(self):
        try:
            tmp = self.path + ".new"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"benches": self.benches}, fh, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass

    def reset(self):
        self.benches = _default_benches()
        self.save()

    def ensure(self, bid):
        bid = str(bid)
        if bid not in self.benches:
            try:
                n = int(bid)
            except Exception:
                n = 1
            self.benches[bid] = {
                "id": bid, "num": n, "name": "Workbench %d" % n,
                "slots": [{"empty": True} for _ in range(SLOTS_PER_BENCH)],
            }
        b = self.benches[bid]
        b.setdefault("id", bid)
        b.setdefault("num", int(bid) if str(bid).isdigit() else 1)
        b.setdefault("name", "Workbench %s" % b.get("num"))
        slots = b.setdefault("slots", [])
        while len(slots) < SLOTS_PER_BENCH:
            slots.append({"empty": True})
        return b

    def bench(self, bid):
        return self.ensure(bid)

    def num(self, bench_or_id):
        if isinstance(bench_or_id, dict):
            b = bench_or_id
        else:
            b = self.ensure(bench_or_id)
        try:
            return int(b.get("num") or b.get("id") or 1)
        except Exception:
            return 1

    def label(self, bench_or_id=None):
        return "Workbench %d" % self.num(bench_or_id)

    def left(self, slot_or_dict, now=None):
        if not isinstance(slot_or_dict, dict):
            return None
        now = time.time() if now is None else float(now)
        try:
            start = float(slot_or_dict.get("start") or 0)
            total = float(slot_or_dict.get("total") or 0)
        except Exception:
            return None
        if start <= 0 or total <= 0:
            return None
        return start + total - now

    def view(self, cfg=None, now=None):
        now = time.time() if now is None else float(now)
        out = []
        for bid in sorted(self.benches, key=lambda x: (0, int(x)) if str(x).isdigit() else (1, str(x))):
            b = self.ensure(bid)
            d = dict(b)
            slots = []
            for s in b.get("slots") or []:
                if not isinstance(s, dict):
                    s = {"empty": True}
                sd = dict(s)
                if sd.get("empty", True):
                    sd["empty"] = True
                    sd["left"] = 0.0
                else:
                    sd["empty"] = False
                    l = self.left(sd, now)
                    sd["left"] = float(l if l is not None else 0.0)
                    sd.setdefault("cid", sure_cid(sd) or "")
                    sd.setdefault("name", shown_name(sd))
                slots.append(sd)
            d["slots"] = slots
            out.append(d)
        return out

    def screen_seen(self, lefts, at, cfg):
        return ([], [])

    # helpers for BenchPage
    def set_slot(self, bid, idx, name="Cargo", minutes=30.0, cid=None, start=None):
        b = self.ensure(bid)
        slots = b["slots"]
        idx = int(idx)
        while len(slots) <= idx:
            slots.append({"empty": True})
        name = str(name or "Cargo").strip() or "Cargo"
        cid = cid or name.lower().replace(" ", "-")
        slots[idx] = {
            "empty": False,
            "name": name,
            "cid": cid,
            "start": time.time() if start is None else float(start),
            "total": max(60.0, float(minutes or 30.0) * 60.0),
        }
        self.save()
        return (b, idx)

    def clear_slot(self, bid, idx):
        b = self.ensure(bid)
        idx = int(idx)
        old = b["slots"][idx] if 0 <= idx < len(b["slots"]) else {"empty": True}
        b["slots"][idx] = {"empty": True}
        self.save()
        return (b, idx, old)


class BenchWatch:
    def __init__(self, model, cfg, on_change=None, log=None):
        self.model = model
        self.cfg = cfg if cfg is not None else {}
        self.on_change = on_change
        self.log = log or (lambda *a: None)
        self.last = None

    def on_event(self, ev):
        return None

    def replay(self, events):
        return 0


class BenchAlerts:
    def __init__(self):
        self.state = {}

    def check(self, view, cfg, now=None):
        out = []
        now = time.time() if now is None else float(now)
        if not cfg.get("bench_alert_each", True):
            self.state.clear()
            return out
        live = set()
        for b in view or []:
            if not isinstance(b, dict):
                continue
            bid = str(b.get("id") or "")
            label = b.get("name") or ("Workbench " + bid)
            for i, s in enumerate(b.get("slots") or []):
                if not isinstance(s, dict) or s.get("empty"):
                    continue
                key = (bid, i)
                live.add(key)
                l = s.get("left")
                try:
                    l = float(l)
                except Exception:
                    continue
                prev = self.state.get(key)
                if l <= 0:
                    if prev != "ready":
                        self.state[key] = "ready"
                        out.append(("bench", "%s cargo is ready" % shown_name(s), "%s  ·  slot %d" % (label, i + 1)))
                elif prev == "ready":
                    self.state[key] = None
        for k in list(self.state):
            if k not in live:
                self.state.pop(k, None)
        return out
