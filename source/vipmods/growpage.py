"""growpage - Grow Timers page (manual grow table timers + alerts)."""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QSpinBox, QFrame,
)

from growscan import money, table_value
from growread import PLANT_CYCLE

try:
    import cargo as _cargo
    _PLANTS = list(getattr(_cargo, "PLANTS", {}) or {})
except Exception:
    _PLANTS = []
PLANTS = ["growing-bush", "mature-bush", "hard-crystals", "crystalline-concentrate", "quality-reagents"]
for _p in _PLANTS:
    if isinstance(_p, str) and _p not in PLANTS:
        PLANTS.append(_p)

QSS = """
#RkPage { background: transparent; color: #E4E5E8; }
#RkPage QLabel { color: #E4E5E8; background: transparent; }
#RkPage QLabel#dim { color: #9AA0AA; }
#RkPage QLabel#good { color: #5BD68A; }
#RkPage QLabel#warn { color: #FFB340; }
#RkPage QFrame#card { background: #17181D; border: 1px solid #30323A; border-radius: 8px; }
#RkPage QPushButton { background: #24262C; color: #E4E5E8; border: 1px solid #30323A; border-radius: 6px; padding: 5px 10px; }
#RkPage QPushButton:hover { background: #30323A; }
#RkPage QPushButton#primary { background: #FFC83D; color: #111216; border: none; font-weight: 600; }
#RkPage QComboBox, #RkPage QSpinBox, #RkPage QLineEdit { background: #111216; color: #E4E5E8; border: 1px solid #30323A; border-radius: 5px; padding: 3px 6px; }
"""


def fmt_left(s):
    try:
        s = max(0, int(round(float(s or 0))))
    except Exception:
        s = 0
    if s <= 0:
        return "0s"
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


class GrowPage(QWidget):
    subtabs = None

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("RkPage")
        self.setStyleSheet(QSS)
        self.rows = {}
        self._build()
        self.refresh()
        for _m in ("brand", "qa"):
            try:
                _mod = __import__(_m)
                if _m == "brand":
                    _mod.schedule()
                else:
                    _mod.schedule(ctx)
            except Exception:
                pass

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("Grow Timers")
        title.setStyleSheet("font-size: 15px; font-weight: 700;")
        top.addWidget(title)
        sub = QLabel("Start a timer when you plant or harvest a table. Ready tables alert you and your phone.")
        sub.setObjectName("dim")
        top.addWidget(sub, 1)
        root.addLayout(top)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("You are at:"))
        self.farm_box = QComboBox()
        self.farm_box.addItem("Farm 1", 1)
        self.farm_box.addItem("Farm 2", 2)
        bar.addWidget(self.farm_box)
        self.farm_box.currentIndexChanged.connect(self._farm_changed)
        bar.addSpacing(12)
        b_test = QPushButton("Test alert")
        b_test.clicked.connect(self._test_alert)
        bar.addWidget(b_test)
        b_samples = QPushButton("Samples folder")
        b_samples.clicked.connect(lambda: self._safe(getattr(self.ctx, "open_grow", None)))
        bar.addWidget(b_samples)
        bar.addStretch(1)
        root.addLayout(bar)

        for n in range(1, 5):
            card = QFrame()
            card.setObjectName("card")
            lay = QHBoxLayout(card)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(8)
            name = QLabel("Table %d" % n)
            name.setFixedWidth(62)
            name.setStyleSheet("font-weight: 600;")
            lay.addWidget(name)

            plant = QComboBox()
            plant.setEditable(True)
            plant.addItems(PLANTS)
            plant.setFixedWidth(170)
            lay.addWidget(plant)

            spin = QSpinBox()
            spin.setRange(1, 1440)
            spin.setValue(60)
            spin.setSuffix(" min")
            spin.setFixedWidth(84)
            lay.addWidget(spin)

            b_start = QPushButton("Start / reset")
            b_start.setObjectName("primary")
            b_start.clicked.connect(lambda _=False, k=n: self._start(k))
            lay.addWidget(b_start)

            b_clear = QPushButton("Clear")
            b_clear.clicked.connect(lambda _=False, k=n: self._clear(k))
            lay.addWidget(b_clear)

            status = QLabel("no timer")
            status.setObjectName("dim")
            lay.addWidget(status, 1)
            root.addWidget(card)
            self.rows[n] = {"plant": plant, "spin": spin, "status": status, "card": card}

        self.foot = QLabel("")
        self.foot.setObjectName("dim")
        self.foot.setWordWrap(True)
        root.addWidget(self.foot)
        root.addStretch(1)

    # -- helpers ---------------------------------------------------------
    def _safe(self, fn, *a, **kw):
        try:
            if callable(fn):
                fn(*a, **kw)
        except Exception:
            pass

    def _farm(self):
        try:
            return int(self.farm_box.currentData() or 1)
        except Exception:
            return 1

    def _tid(self, n):
        return "%d-%d" % (self._farm(), int(n))

    def _farm_changed(self, *_):
        farm = self._farm()
        try:
            self.ctx.cfg["grow_farm_here"] = farm
            self.ctx.grow_model.here = farm
        except Exception:
            pass
        self._safe(getattr(self.ctx, "save_soon", None))
        self.refresh()

    def _start(self, n):
        try:
            farm = self._farm()
            tid = self._tid(n)
            plant = str(self.rows[n]["plant"].currentText() or "growing-bush").strip() or "growing-bush"
            mins = float(self.rows[n]["spin"].value())
            gm = self.ctx.grow_model
            gm.set_table(tid, farm=farm, num=n, plant=plant, cycle_min=mins)
            now = time.time()
            self.ctx.on_harvest(tid, now, 0, True)
        except Exception as e:
            self._safe(getattr(self.ctx, "pop", None), "Grow timer", "Could not start timer: %s" % e, 4)
        self.refresh()
        self._refresh_home()

    def _clear(self, n):
        try:
            self.ctx.grow_model.remove_table(self._tid(n))
        except Exception:
            pass
        self.refresh()
        self._refresh_home()

    def _refresh_home(self):
        try:
            home = getattr(getattr(self.ctx, "menu", None), "home", None)
            if home is not None:
                home.refresh(None, None)
        except Exception:
            pass

    def _test_alert(self):
        self._safe(getattr(self.ctx, "test_alert", None))
        try:
            self.ctx.notify("ready", "Table 1 is ready", "6 bushes ready  ·  test alert")
        except Exception:
            pass

    # -- app / menu API --------------------------------------------------
    def sync_scan(self):
        return None

    def refresh(self):
        try:
            farm = self._farm()
            try:
                self.farm_box.setCurrentIndex(0 if farm <= 1 else 1)
            except Exception:
                pass
            gm = self.ctx.grow_model
            now = time.time()
            total_val = 0.0
            active = 0
            for n in range(1, 5):
                tid = "%d-%d" % (farm, n)
                t = gm.find(tid)
                st = self.rows[n]["status"]
                if not isinstance(t, dict):
                    st.setText("no timer")
                    st.setObjectName("dim")
                else:
                    l = gm.left(t, now)
                    val = table_value(t, t.get("slots"), self.ctx.cfg)
                    total_val += val
                    active += 1
                    if l is None:
                        st.setText("no timer")
                        st.setObjectName("dim")
                    elif l <= 0:
                        st.setText("READY  ·  %s" % money(val))
                        st.setObjectName("good")
                    else:
                        st.setText("%s left  ·  %s" % (fmt_left(l), money(val)))
                        st.setObjectName("warn" if l < 300 else "dim")
                st.style().unpolish(st)
                st.style().polish(st)
            self.foot.setText("Farm %d  ·  %d table(s) tracked  ·  value per harvest %s" % (farm, active, money(total_val)))
        except Exception:
            pass
