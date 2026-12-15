"""growalerts - ready / heads-up alerts for grow tables."""
import time

from growscan import describe


def alert_flags(cfg):
    on = bool(cfg.get("grow_alert", True))
    return (
        bool(on and cfg.get("grow_alert_harvest", True)),
        bool(on and cfg.get("grow_alert_tables", True)),
        bool(on and cfg.get("grow_heads_up", True)),
    )


class GrowAlerts:
    def __init__(self):
        self.state = {}

    def check(self, view, cfg, now=None):
        out = []
        now = time.time() if now is None else float(now)
        if not cfg.get("grow_alert", True) or not cfg.get("grow_alert_tables", True):
            self.state.clear()
            return out
        try:
            heads_s = float(cfg.get("grow_heads_up", 0) or 0)
        except Exception:
            heads_s = 0.0
        if heads_s <= 0:
            heads_s = 60.0
        if heads_s > 3600:
            heads_s = 3600.0
        live = set()
        for t in view or []:
            if not isinstance(t, dict):
                continue
            left = None
            try:
                vals = [float(b[0]) for b in (t.get("bushes") or []) if b]
                if vals:
                    left = max(vals)
            except Exception:
                left = None
            if left is None:
                continue
            tid = str(t.get("id") or id(t))
            live.add(tid)
            label = t.get("label") or ("Table " + str(t.get("num") or tid))
            prev = self.state.get(tid)
            if left <= 0:
                if prev != "ready":
                    self.state[tid] = "ready"
                    out.append(("ready", "%s is ready" % label, "%s ready to harvest" % describe(t, t.get("slots"))))
            elif left <= heads_s:
                if prev not in ("ready", "soon"):
                    self.state[tid] = "soon"
                    out.append(("soon", "%s is almost ready" % label, "Ready in %ds" % int(max(0, left))))
            elif prev in ("ready", "soon"):
                self.state[tid] = None
        for k in list(self.state):
            if k not in live:
                self.state.pop(k, None)
        return out
