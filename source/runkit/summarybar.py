from PySide6.QtCore import Qt, QRectF, Signal
from PySide6.QtGui import QColor, QPen, QFontMetricsF
from PySide6.QtWidgets import QWidget, QToolTip
import icons
import theme as th
from widgets import painter, draw_text

ALL_HARVESTED_TIP = "<qt><b>All harvested</b><br>Starts a fresh timer on every READY table on this farm, as if you harvested them all just now.<br><br>You only need it when RUNKIT missed the harvest: a friend harvested for you, or RUNKIT wasn't running. When you harvest yourself, the timers start on their own.<br><br>Clicked it by mistake? <b>Undo</b> puts the tables back.</qt>"


def pill(p, right, y, text, color, h=22):
    f = th.font(11, 'semibold')
    w = QFontMetricsF(f).horizontalAdvance(text) + 18
    rect = QRectF(right - w, y, w, h)
    p.setPen(QPen(th.col(color, 0.7), 1))
    p.setBrush(th.col(color, 0.1))
    p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), 2, 2)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(rect, Qt.AlignCenter, text)
    return rect


class Summary(QWidget):
    clicked = Signal(str)
    btn_text = {}
    btn_tips = {}

    def __init__(self):
        super().__init__()
        self.setFixedHeight(54)
        self.setMouseTracking(True)
        self.cells = []
        self.widths = None
        self.tips = {}
        self.btn = None
        self.btn_rect = QRectF()
        self.info_rect = QRectF()

    def set_cells(self, cells, btn, widths=None, tips=None):
        self.cells = cells
        self.btn = btn
        self.widths = widths
        self.tips = tips or {}
        self.update()

    def spans(self):
        width = self.width()
        n = len(self.cells) or 1
        widths = getattr(self, 'widths', None) or [1 / n] * n
        start = 0.0
        out = []
        for frac in widths[:n]:
            out.append((start, width * frac))
            start += width * frac
        return out

    def mousePressEvent(self, e):
        if self.btn and self.btn_rect.contains(e.position()):
            self.clicked.emit(self.btn)

    def btn_tip(self):
        if self.btn in self.btn_tips:
            return self.btn_tips[self.btn]
        return 'Put the tables back how they were' if self.btn == 'undo' else ALL_HARVESTED_TIP

    def mouseMoveEvent(self, e):
        on_btn = bool(self.btn) and self.btn_rect.contains(e.position())
        on_info = not self.info_rect.isEmpty() and self.info_rect.adjusted(-4, -4, 4, 4).contains(e.position())
        self.setCursor(Qt.PointingHandCursor if on_btn else Qt.ArrowCursor)
        if on_btn or on_info:
            QToolTip.showText(e.globalPosition().toPoint(), self.btn_tip(), self)
            return
        idx = next((i for i, (x, w) in enumerate(self.spans()) if x <= e.position().x() < x + w), None)
        tip = getattr(self, 'tips', {}).get(idx, '')
        self.setToolTip(
            (self.btn_tips.get(self.btn) or ('Put the tables back how they were' if self.btn == 'undo' else 'You or a friend harvested: start the timer on every READY table now'))
            if on_btn else tip)

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        h = self.height()
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), th.mr(4), th.mr(4))
        sp = self.spans()
        for i, (label, pieces) in enumerate(self.cells):
            x = sp[i][0] + 14
            if i:
                p.fillRect(QRectF(sp[i][0], 10, 1, h - 20), QColor(th.LINE))
            draw_text(p, x, 17, label, th.font(10, 'semibold', ls=8, caps=True), th.MUTE)
            for text, font, color in pieces:
                draw_text(p, x, 36, text, font, color)
                p.setFont(font)
                x += p.fontMetrics().horizontalAdvance(text)
        self.btn_rect = QRectF()
        if self.btn and len(self.cells) > 1:
            text, color = ('Undo', th.DIM) if self.btn == 'undo' else (self.btn_text.get(self.btn, 'All harvested'), th.GREEN)
            self.btn_rect = pill(p, sp[1][0] + sp[1][1] - 12, (h - 24) / 2, text, color, 24)
            self.info_rect = QRectF()
            if self.btn and self.btn != 'undo':
                tw = QFontMetricsF(th.font(10, 'semibold', ls=8, caps=True)).horizontalAdvance(self.cells[1][0])
                self.info_rect = QRectF(sp[1][0] + 14 + tw + 5, 10, 13, 13)
                icons.draw(p, 'info', self.info_rect, '#6E727B', 2.3)
