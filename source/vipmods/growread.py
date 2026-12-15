"""growread - GrowModel: persisted grow-table timers and views used by the app.

`tables` is a LIST of table dicts (the app iterates it and indexes each row by id).
"""
import json
import os
import time

import config


DEFAULT_CYCLE = 3600.0
PLANT_CYCLE = {
    "growing-bush": 3600.0,
    "mature-bush": 5400.0,
    "hard-crystals": 7200.0,
    "crystalline-concentrate": 10800.0,
    "quality-reagents": 7200.0,
    "pure-powder-bag": 3600.0,
    "powder-bag": 1800.0,
}


def farm_of(t):
    try:
        return int(t.get("farm", 1))
    except Exception:
        return 1


class GrowModel:
    def __init__(self):
        self.path = os.path.join(getattr(config, "HERE", os.getcwd()), "grow_model.json")
        self.tables = []
        self.round = {}
        self.here = 1
        self.load()

    # -- persistence -----------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            if isinstance(d, dict):
                raw = d.get("tables") or []
                if isinstance(raw, dict):
                    raw = list(raw.values())
                self.tables = [dict(t) for t in raw if isinstance(t, dict)]
                self.round = dict(d.get("round") or {})
                self.here = int(d.get("here") or 1)
        except Exception:
            pass

    def save(self):
        try:
            tmp = self.path + ".new"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"tables": self.tables, "round": self.round, "here": self.here}, fh, indent=1)
            os.replace(tmp, self.path)
        except Exception:
            pass

    # -- lookup ----------------------------------------------------------
    def find(self, tid):
        for t in self.tables:
            try:
                if t.get("id") == tid:
                    return t
            except Exception:
                pass
        return None

    def _resolve(self, t):
        if isinstance(t, str):
            return self.find(t)
        if isinstance(t, dict):
            return t
        return None

    # -- timers ----------------------------------------------------------
    def cycle(self, t):
        if not isinstance(t, dict):
            t = self._resolve(t) or {}
        try:
            c = float(t.get("cycle") or 0)
        except Exception:
            c = 0
        if c <= 0:
            c = PLANT_CYCLE.get(str(t.get("layout") or t.get("plant") or ""), DEFAULT_CYCLE)
        return c

    def left(self, t, now=None):
        t = self._resolve(t)
        if not isinstance(t, dict):
            return None
        now = time.time() if now is None else float(now)
        try:
            built = float(t.get("built") or 0)
        except Exception:
            built = 0.0
        if built <= 0:
            return None
        return built + self.cycle(t) - now

    def label(self, t, key=None):
        if isinstance(t, dict):
            d = t
        else:
            d = self.find(t) or self.find(key) or {"id": key if key is not None else t}
        if not isinstance(d, dict):
            return str(d)
        nm = d.get("name") or d.get("label")
        if nm:
            return str(nm)
        num = d.get("num") or d.get("id") or key or "?"
        s = str(num)
        if s.lower().startswith(("table", "grow")):
            return s
        return "Table " + s

    def view(self, now=None):
        now = time.time() if now is None else float(now)
        out = []
        for t in self.tables:
            if not isinstance(t, dict):
                continue
            d = dict(t)
            d.setdefault("id", "?")
            d.setdefault("farm", 1)
            d.setdefault("label", self.label(d))
            left = self.left(d, now)
            d["bushes"] = [[left]] if left is not None else []
            out.append(d)
        return out

    def mark_harvested(self, tid, at=None, kind="manual", start_min=0.0):
        t = self.find(tid)
        if not isinstance(t, dict):
            return None
        at = time.time() if at is None else float(at)
        try:
            sm = float(start_min or 0)
        except Exception:
            sm = 0.0
        t["built"] = at - sm * 60.0
        t["kind"] = kind
        t["at"] = at
        self.save()
        return t

    def harvest_round(self, tid, at, gap=7.0):
        if tid is None:
            return []
        t = self.find(tid)
        if not isinstance(t, dict):
            return []
        self.mark_harvested(tid, at, kind="harvest")
        return [t]

    def extend_round(self, at):
        if not self.round:
            return False
        try:
            until = float(self.round.get("until") or 0)
            a = float(at)
        except Exception:
            return False
        if until <= 0:
            return False
        if a > until:
            self.round["until"] = a + 60.0
            return True
        return False

    # -- helpers for the Grow page --------------------------------------
    def set_table(self, tid, farm=1, num=1, plant="growing-bush", cycle_min=60.0, start=None):
        cycle = max(60.0, float(cycle_min or 60.0) * 60.0)
        plant = str(plant or "growing-bush")
        t = self.find(tid)
        if not isinstance(t, dict):
            t = {"id": tid}
            self.tables.append(t)
        t.update({
            "id": tid,
            "farm": int(farm),
            "num": num,
            "name": "Table %s" % (num,),
            "layout": plant,
            "plant": plant,
            "cycle": cycle,
            "built": time.time() if start is None else float(start),
            "slots": [{"plant": plant} for _ in range(6)],
        })
        self.save()
        return t

    def remove_table(self, tid):
        before = len(self.tables)
        self.tables = [t for t in self.tables if not (isinstance(t, dict) and t.get("id") == tid)]
        if len(self.tables) != before:
            self.save()
            return True
        return False
