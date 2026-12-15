import re
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPen, QPainterPath
from PySide6.QtWidgets import QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLineEdit
import theme as th
from widgets import painter, label, button, draw_text

HEX = re.compile('#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})')


def parse_hex(text):
    m = HEX.fullmatch(text.strip())
    if not m:
        return None
    s = m.group(1)
    if len(s) == 3:
        s = ''.join(c * 2 for c in s)
    return QColor('#' + s)


def rounded(r, rad):
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    return path


class SVSquare(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.h, self.s, self.v = 0.0, 1.0, 1.0
        self.setFixedHeight(160)
        self.setCursor(Qt.CrossCursor)

    def area(self):
        return QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)

    def pick(self, pos):
        b = self.area()
        self.s = min(1.0, max(0.0, (pos.x() - b.x()) / b.width()))
        self.v = 1.0 - min(1.0, max(0.0, (pos.y() - b.y()) / b.height()))
        self.update()
        self.changed.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pick(e.position())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.pick(e.position())

    def paintEvent(self, e):
        p = painter(self)
        b = self.area()
        path = rounded(b, th.mr(4))
        p.save()
        p.setClipPath(path)
        p.fillRect(b, QColor.fromHsvF(self.h, 1.0, 1.0))
        g = QLinearGradient(b.topLeft(), b.topRight())
        g.setColorAt(0, QColor(255, 255, 255))
        g.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(b, g)
        g = QLinearGradient(b.topLeft(), b.bottomLeft())
        g.setColorAt(0, QColor(0, 0, 0, 0))
        g.setColorAt(1, QColor(0, 0, 0))
        p.fillRect(b, g)
        p.restore()
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        f = QPointF(b.x() + self.s * b.width(), b.y() + (1 - self.v) * b.height())
        p.setPen(QPen(QColor(0, 0, 0, 150), 3))
        p.drawEllipse(f, 6, 6)
        p.setPen(QPen(QColor(255, 255, 255), 1.6))
        p.drawEllipse(f, 6, 6)


class HueBar(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.h = 0.0
        self.setFixedHeight(14)
        self.setCursor(Qt.PointingHandCursor)

    def pick(self, x):
        self.h = min(0.999, max(0.0, (x - 1) / max(1, self.width() - 2)))
        self.update()
        self.changed.emit()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.pick(e.position().x())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self.pick(e.position().x())

    def paintEvent(self, e):
        p = painter(self)
        b = QRectF(0.5, 2.5, self.width() - 1, self.height() - 5)
        g = QLinearGradient(b.topLeft(), b.topRight())
        for k in range(7):
            g.setColorAt(k / 6, QColor.fromHsvF(min(k / 6, 0.999), 1.0, 1.0))
        path = rounded(b, b.height() / 2)
        p.fillPath(path, g)
        x = 1 + self.h * (self.width() - 2)
        knob = QRectF(x - 3.5, 0.5, 7, self.height() - 1)
        p.setPen(QPen(QColor(0, 0, 0, 150), 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(knob, 2, 2)
        p.setPen(QPen(QColor(255, 255, 255), 1.4))
        p.drawRoundedRect(knob, 2, 2)


class SwatchRow(QWidget):
    picked = Signal(str)
    STEP = 24

    def __init__(self, colors):
        super().__init__()
        self.colors = list(colors)
        self.current = None
        self.hover = -1
        self.setFixedHeight(20)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def index_at(self, x):
        i = int(x // self.STEP)
        if 0 <= i < len(self.colors) and x - i * self.STEP <= 20:
            return i
        return -1

    def mouseMoveEvent(self, e):
        i = self.index_at(e.position().x())
        if i != self.hover:
            self.hover = i
            self.setToolTip(self.colors[i].upper() if i >= 0 else '')
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self.index_at(e.position().x())
        if i >= 0 and e.button() == Qt.LeftButton:
            self.picked.emit(self.colors[i])

    def paintEvent(self, e):
        p = painter(self)
        for i, color in enumerate(self.colors):
            x = i * self.STEP
            selected = (self.current is not None
                        and QColor(color).name() == self.current.name())
            if selected or i == self.hover:
                p.setPen(QPen(QColor(th.TEXT if selected else th.DIM), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x + 0.5, 0.5, 19, 19), 4, 4)
            p.setPen(QPen(QColor(255, 255, 255, 30), 1))
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x + 3, 3, 14, 14), 3, 3)


class StopChip(QWidget):
    clicked = Signal()

    def __init__(self, name):
        super().__init__()
        self.name = name
        self.color = QColor('#FFFFFF')
        self.on = False
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(th.accent_pen(r, 1.2) if self.on else QPen(QColor(th.LINE2), 1))
        p.setBrush(QColor(th.FIELD if self.on else th.TILE))
        p.drawRoundedRect(r, th.mr(4), th.mr(4))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(8, 8, 18, 18), 3, 3)
        draw_text(p, 34, self.height() / 2 - 6, self.name, th.font(11), th.DIM)
        draw_text(p, 34, self.height() / 2 + 7, self.color.name().upper(),
                  th.font(11.5, mono=True), th.TEXT if self.on else th.DIM)


class Strip(QWidget):
    def __init__(self, height=26):
        super().__init__()
        self.old, self.new = [], []
        self.setFixedHeight(height)

    def set(self, old, new):
        self.old = [QColor(c) for c in old]
        self.new = [QColor(c) for c in new]
        self.update()

    def fill(self, p, r, cols):
        if len(cols) > 1:
            g = QLinearGradient(r.topLeft(), r.topRight())
            g.setColorAt(0, cols[0])
            g.setColorAt(1, cols[1])
            p.fillRect(r, g)
            return
        if cols:
            p.fillRect(r, cols[0])

    def paintEvent(self, e):
        p = painter(self)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = rounded(rect, th.mr(4))
        p.save()
        p.setClipPath(path)
        w = rect.width() * 0.28
        self.fill(p, QRectF(rect.x(), rect.y(), w, rect.height()), self.old)
        self.fill(p, QRectF(rect.x() + w, rect.y(), rect.width() - w, rect.height()), self.new)
        p.restore()
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


class ColorDialog(QDialog):
    preview = Signal(list)

    def __init__(self, parent, title, colors, presets=None, recents=(), note=None):
        super().__init__(
            parent.window() if parent else None,
            Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(330)
        self.start = [QColor(c) for c in colors]
        self.colors = [QColor(c) for c in colors]
        self.i = 0
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        layout.addWidget(label(title, 15, th.TEXT, 'semibold'))
        if note:
            layout.addWidget(label(note, 11.5, th.MUTE, wrap=True))
        self.stops = []
        if len(self.colors) > 1:
            row = QHBoxLayout()
            row.setSpacing(8)
            for n, name in enumerate(['Start', 'End']):
                chip = StopChip(name)
                chip.clicked.connect(lambda n=n: self.edit_stop(n))
                row.addWidget(chip, 1)
                self.stops.append(chip)
            layout.addLayout(row)
        self.sv = SVSquare()
        self.sv.changed.connect(self.from_picker)
        layout.addWidget(self.sv)
        self.hue = HueBar()
        self.hue.changed.connect(self.from_hue)
        layout.addWidget(self.hue)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.strip = Strip()
        row.addWidget(self.strip, 1)
        self.hex = QLineEdit()
        self.hex.setFixedSize(92, 26)
        self.hex.setFont(th.font(12.5, mono=True))
        self.hex.setMaxLength(7)
        self.hex.textEdited.connect(self.from_hex)
        row.addWidget(self.hex)
        layout.addLayout(row)
        self.rows = []
        for heading, swatches in (
            ('Presets', presets or th.PRESETS),
            ('Recent', list(recents)[:12]),
        ):
            if not swatches:
                continue
            layout.addWidget(label(heading, 11, th.MUTE, ls=4, caps=True))
            sw = SwatchRow(swatches)
            sw.picked.connect(self.from_swatch)
            layout.addWidget(sw)
            self.rows.append(sw)
        layout.addSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        for text, cb, width in (('Cancel', self.reject, 84), ('Use it', self.accept, 96)):
            btn = button(text, cb)
            btn.setMinimumWidth(width)
            btn.setAutoDefault(False)
            row.addWidget(btn)
        layout.addLayout(row)
        self.load()

    def edit_stop(self, n):
        self.i = n
        self.load()

    def load(self):
        c = self.colors[self.i]
        hue = c.hsvHueF()
        if hue >= 0:
            self.hue.h = hue
            self.sv.h = hue
        self.sv.s, self.sv.v = c.hsvSaturationF(), c.valueF()
        self.hex.setText(c.name().upper())
        self.refresh(False)

    def refresh(self, emit=True):
        for i, chip in enumerate(self.stops):
            chip.color = self.colors[i]
            chip.on = (i == self.i)
            chip.update()
        self.strip.set(self.start, self.colors)
        for row in self.rows:
            row.current = self.colors[self.i]
            row.update()
        self.sv.update()
        self.hue.update()
        if emit:
            self.preview.emit(self.result())

    def set_color(self, c, hex_box=True):
        self.colors[self.i] = QColor(c)
        if hex_box:
            self.hex.setText(QColor(c).name().upper())
        self.refresh()

    def from_picker(self):
        self.set_color(QColor.fromHsvF(self.hue.h, self.sv.s, self.sv.v))

    def from_hue(self):
        self.sv.h = self.hue.h
        self.set_color(QColor.fromHsvF(self.hue.h, self.sv.s, self.sv.v))

    def from_hex(self, text):
        c = parse_hex(text)
        if c is not None:
            self.set_color(c, hex_box=False)
            hue = c.hsvHueF()
            if hue >= 0:
                self.hue.h = hue
                self.sv.h = hue
            self.sv.s, self.sv.v = c.hsvSaturationF(), c.valueF()

    def from_swatch(self, h):
        self.set_color(QColor(h))
        self.load()

    def result(self):
        return [c.name().upper() for c in self.colors]

    def showEvent(self, e):
        super().showEvent(e)
        p = self.parentWidget()
        if p:
            geo = p.frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        th.dialog_bg(p, r, th.mr(8))
        bar = QRectF(th.mr(8), 0.5, self.width() - 2 * th.mr(8), 2)
        p.fillRect(bar, th.accent_brush(bar))


def pick_colors(parent, title, colors, on_preview=None, presets=None, recents=(), note=None):
    cb = on_preview
    dlg = ColorDialog(parent, title, colors, presets, recents, note)
    if cb:
        dlg.preview.connect(cb)
    accepted = dlg.exec() == QDialog.Accepted
    if accepted:
        return dlg.result()
    return None
