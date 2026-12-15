"""benchpage - Workbenches page (manual workbench cargo timers)."""
import time

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QSpinBox, QLineEdit, QFrame,
)

from benches import fmt_left, SLOTS_PER_BENCH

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


class BenchPage(QWidget):
    subtabs = None

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("RkPage")
        self.setStyleSheet(QSS)
        self.rows = {}
        self._build()
        self.refresh()

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(8)

        top = QHBoxLayout()
        title = QLabel("Workbenches")
        title.setStyleSheet("font-size: 15px; font-weight: 700;")
        top.addWidget(title)
        sub = QLabel("Enter cargo placed on a workbench with its timer; ready cargo alerts you and your phone.")
        sub.setObjectName("dim")
        top.addWidget(sub, 1)
        root.addLayout(top)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Workbench:"))
        self.bench_box = QComboBox()
        bar.addWidget(self.bench_box)
        self.bench_box.currentIndexChanged.connect(lambda *_: self._load_bench())
        bar.addSpacing(12)
        b_reset = QPushButton("Reset workbenches")
        b_reset.clicked.connect(self._reset)
        bar.addWidget(b_reset)
        bar.addStretch(1)
        root.addLayout(bar)

        for i in range(SLOTS_PER_BENCH):
            card = QFrame()
            card.setObjectName("card")
            lay = QHBoxLayout(card)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(8)
            name = QLabel("Slot %d" % (i + 1))
            name.setFixedWidth(52)
            name.setStyleSheet("font-weight: 600;")
            lay.addWidget(name)

            edit = QLineEdit()
            edit.setPlaceholderText("Cargo name")
            edit.setFixedWidth(200)
            lay.addWidget(edit)

            spin = QSpinBox()
            spin.setRange(1, 720)
            spin.setValue(30)
            spin.setSuffix(" min")
            spin.setFixedWidth(84)
            lay.addWidget(spin)

            b_set = QPushButton("Start / reset")
            b_set.setObjectName("primary")
            b_set.clicked.connect(lambda _=False, k=i: self._set(k))
            lay.addWidget(b_set)

            b_clear = QPushButton("Clear")
            b_clear.clicked.connect(lambda _=False, k=i: self._clear(k))
            lay.addWidget(b_clear)

            status = QLabel("empty")
            status.setObjectName("dim")
            lay.addWidget(status, 1)
            root.addWidget(card)
            self.rows[i] = {"edit": edit, "spin": spin, "status": status, "card": card}

        self.foot = QLabel("")
        self.foot.setObjectName("dim")
        self.foot.setWordWrap(True)
        root.addWidget(self.foot)
        root.addStretch(1)
        self._reload_benches()

    def _reload_benches(self):
        try:
            bm = self.ctx.bench_model
            cur = self.bench_box.currentData()
            self.bench_box.blockSignals(True)
            self.bench_box.clear()
            for bid in sorted(bm.benches, key=lambda x: (0, int(x)) if str(x).isdigit() else (1, str(x))):
                b = bm.ensure(bid)
                self.bench_box.addItem(b.get("name") or ("Workbench " + str(bid)), str(bid))
            idx = self.bench_box.findData(str(cur)) if cur is not None else 0
            self.bench_box.setCurrentIndex(idx if idx >= 0 else 0)
            self.bench_box.blockSignals(False)
        except Exception:
            pass

    def _bid(self):
        return str(self.bench_box.currentData() or "1")

    def _load_bench(self):
        try:
            bm = self.ctx.bench_model
            b = bm.ensure(self._bid())
            for i in range(SLOTS_PER_BENCH):
                s = b["slots"][i] if i < len(b["slots"]) else {"empty": True}
                row = self.rows[i]
                if isinstance(s, dict) and not s.get("empty", True):
                    row["edit"].setText(str(s.get("name") or ""))
                    try:
                        row["spin"].setValue(max(1, int(round(float(s.get("total") or 1800) / 60.0))))
                    except Exception:
                        pass
                else:
                    row["edit"].setText("")
        except Exception:
            pass
        self.refresh()

    def _set(self, i):
        try:
            row = self.rows[i]
            name = row["edit"].text().strip() or "Cargo"
            mins = float(row["spin"].value())
            bm = self.ctx.bench_model
            bid = self._bid()
            bench, idx = bm.set_slot(bid, i, name=name, minutes=mins)
            try:
                self.ctx.on_bench_change("placed", (bench, idx), True)
            except TypeError:
                try:
                    self.ctx.on_bench_change("placed", (bench, idx))
                except Exception:
                    pass
            except Exception:
                pass
        except Exception as e:
            try:
                self.ctx.pop("Workbench", "Could not set timer: %s" % e, 4)
            except Exception:
                pass
        self.refresh()
        self._home()

    def _clear(self, i):
        try:
            bm = self.ctx.bench_model
            bid = self._bid()
            bench, idx, old = bm.clear_slot(bid, i)
            if isinstance(old, dict) and not old.get("empty", True):
                try:
                    self.ctx.on_bench_change("collected", (bench, idx, old), True)
                except TypeError:
                    try:
                        self.ctx.on_bench_change("collected", (bench, idx, old))
                    except Exception:
                        pass
                except Exception:
                    pass
            self.rows[i]["edit"].setText("")
        except Exception:
            pass
        self.refresh()
        self._home()

    def _reset(self):
        try:
            self.ctx.bench_model.reset()
            self.ctx.on_bench_change("reset", None, True)
        except Exception:
            pass
        self._load_bench()
        self._home()

    def _home(self):
        try:
            home = getattr(getattr(self.ctx, "menu", None), "home", None)
            if home is not None:
                home.refresh(None, None)
        except Exception:
            pass

    def refresh(self):
        try:
            bm = self.ctx.bench_model
            bid = self._bid()
            b = bm.ensure(bid)
            now = time.time()
            busy = 0
            for i in range(SLOTS_PER_BENCH):
                s = b["slots"][i] if i < len(b["slots"]) else {"empty": True}
                st = self.rows[i]["status"]
                if not isinstance(s, dict) or s.get("empty", True):
                    st.setText("empty")
                    st.setObjectName("dim")
                else:
                    busy += 1
                    l = bm.left(s, now)
                    if l is None:
                        st.setText("timer")
                        st.setObjectName("dim")
                    elif l <= 0:
                        st.setText("READY  ·  %s" % (s.get("name") or "Cargo"))
                        st.setObjectName("good")
                    else:
                        st.setText("%s left  ·  %s" % (fmt_left(l), s.get("name") or "Cargo"))
                        st.setObjectName("warn" if l < 120 else "dim")
                st.style().unpolish(st)
                st.style().polish(st)
            self.foot.setText("%s  ·  %d slot(s) busy" % (b.get("name") or ("Workbench " + bid), busy))
        except Exception:
            pass
