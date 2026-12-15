"""RUNKIT's menu widgets, for the loader: copied from RUNKIT's widgets.py / menu.py / guidepage.py so the loader
looks the same, plus a painted button and a key field in the same style."""

from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QEvent
from PySide6.QtGui import QPainter, QColor, QPen, QFontMetricsF, QPainterPath, QRadialGradient, QLinearGradient
from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QLineEdit, QToolTip
from . import icons
from . import theme as th


def painter(w):
    p = QPainter(w)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    return p


def draw_text(p, x, y_mid, text, f, color, right=False):
    fm = QFontMetricsF(f)
    base = (y_mid - (fm.ascent() + fm.descent()) / 2) + fm.ascent()
    if right:
        x -= fm.horizontalAdvance(text)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QPointF(x, base), text)
    return fm.horizontalAdvance(text)


def label(text, px=13, color=th.TEXT, weight='regular', mono=False, wrap=False, ls=None, caps=False):
    lb = QLabel(text)
    lb.setFont(th.font(px, weight, mono, ls=ls, caps=caps))
    lb.setStyleSheet(f"color:{color}; background:transparent;")
    lb.setWordWrap(wrap)
    return lb


def explain(title, *parts):
    """A tooltip in RUNKIT's style: a bold title, then short paragraphs."""
    return '<qt><b>' + title + '</b>' + ''.join(f'<br>{p}' for p in parts) + '</qt>'


def pill(p, right, y_mid, text, color):
    f = th.font(10.5, 'semibold', ls=6, caps=True)
    w = QFontMetricsF(f).horizontalAdvance(text) + 16
    r = QRectF(right - w, y_mid - 11, w, 22)
    p.setPen(QPen(th.col(color, 0.5), 1))
    p.setBrush(th.col(color, 0.14))
    p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(4), th.mr(4))
    draw_text(p, r.x() + 8, y_mid, text, f, color)
    return w


def pill_at(p, x, y_mid, text, color):
    f = th.font(10.5, 'semibold', ls=6, caps=True)
    w = QFontMetricsF(f).horizontalAdvance(text) + 16
    return pill(p, x + w, y_mid, text, color)


def chip(p, r, icon, color):
    p.setPen(QPen(th.col(color, 0.4), 1))
    p.setBrush(th.col(color, 0.15))
    p.drawRoundedRect(r, th.mr(r.width() * 0.26), th.mr(r.width() * 0.26))
    m = r.width() * 0.24
    icons.draw(p, icon, r.adjusted(m, m, -m, -m), color, 2.0)


def glyph(p, kind, cx, cy, color, phase=0.0):
    """List markers: dot, check (done), spin (working), todo (not yet), cross (failed)."""
    if kind == 'dot':
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(cx, cy), 3, 3)
        return
    if kind in ('check', 'cross'):
        p.setPen(Qt.NoPen)
        p.setBrush(th.col(color, 0.16))
        p.drawEllipse(QPointF(cx, cy), 9, 9)
        if kind == 'check':
            icons.draw(p, 'check', QRectF(cx - 6, cy - 6, 12, 12), color, 2.8)
            return
        p.setPen(QPen(QColor(color), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - 3.5, cy - 3.5), QPointF(cx + 3.5, cy + 3.5))
        p.drawLine(QPointF(cx + 3.5, cy - 3.5), QPointF(cx - 3.5, cy + 3.5))
        return
    if kind == 'spin':
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(th.col(color, 0.22), 2))
        p.drawEllipse(QPointF(cx, cy), 7.5, 7.5)
        p.setPen(QPen(QColor(color), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 7.5, cy - 7.5, 15, 15), int((90 - phase * 360) * 16), -3680)
        return
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor('#3A3C44'), 1.5))
    p.drawEllipse(QPointF(cx, cy), 7.5, 7.5)


class Btn(QWidget):
    """A button drawn like RUNKIT's: 'primary' (filled with a colour) or 'dark'."""

    clicked = Signal()

    def __init__(self, text, kind='dark', color=None, fg=None, icon=None, h=36, px=13):
        super().__init__()
        self.text, self.kind, self.color, self.fg, self.icon, self.px = text, kind, color, fg, icon, px
        self.hover = False
        self.enabled = True
        self.setFixedHeight(h)
        self.setCursor(Qt.PointingHandCursor)
        self.relayout()

    def relayout(self):
        tw = QFontMetricsF(th.font(self.px, 'semibold')).horizontalAdvance(self.text)
        want = int(tw + 36 + (21 if self.icon else 0))
        if not getattr(self, 'wide', False) or want > self.width():
            QWidget.setFixedWidth(self, want)

    def setFixedWidth(self, w):
        self.wide = True
        super().setFixedWidth(w)

    def set(self, text=None, color=None, fg=None, icon=None, kind=None):
        if text is not None:
            self.text = text
        if color is not None:
            self.color = color
        if fg is not None:
            self.fg = fg
        if icon is not None:
            self.icon = icon or None
        if kind is not None:
            self.kind = kind
        self.relayout()
        self.update()

    def setEnabled(self, on):
        self.enabled = bool(on)
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.enabled:
            self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        if self.kind == 'primary':
            c = QColor(self.color or th.accent())
            if self.hover and self.enabled:
                c = c.lighter(112)
            if not self.enabled:
                c.setAlpha(90)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            fg = self.fg or ('#111111' if QColor(self.color or th.accent()).lightness() > 140 else '#FFFFFF')
        else:
            p.setPen(QPen(QColor('#3A3C44' if self.hover and self.enabled else th.LINE2), 1))
            p.setBrush(QColor(th.HOVER if self.hover and self.enabled else th.FIELD))
            fg = self.fg or th.TEXT
        if not self.enabled:
            fg = th.MUTE
        p.drawRoundedRect(r, th.mr(5), th.mr(5))
        f = th.font(self.px, 'semibold')
        content = QFontMetricsF(f).horizontalAdvance(self.text) + (21 if self.icon else 0)
        x = (self.width() - content) / 2
        if self.icon:
            icons.draw(p, self.icon, QRectF(x, self.height() / 2 - 7.5, 15, 15), fg, 2.4)
            x += 21
        draw_text(p, x, self.height() / 2, self.text, f, fg)


class KeyField(QLineEdit):
    """The license key box: a key icon, mono text. icon='@': a Discord name box (an @, normal text)."""

    def __init__(self, placeholder, icon='key'):
        super().__init__()
        self.icon = icon
        self.setPlaceholderText(placeholder)
        self.setFixedHeight(42)
        self.setFont(th.font(13, mono=icon == 'key'))
        self.setTextMargins(30, 0, 8, 0)
        self.setStyleSheet(
            f"QLineEdit{{background:{th.FIELD};border:1px solid {th.LINE2};"
            f"border-radius:{th.mr(5)}px;color:{th.TEXT};padding-left:8px;"
            f"selection-background-color:#3A3C44;}}"
            f"QLineEdit:focus{{border-color:#4A4D57;}}"
        )

    def paintEvent(self, e):
        super().paintEvent(e)
        p = painter(self)
        color = th.DIM if self.hasFocus() else th.MUTE
        if self.icon == '@':
            draw_text(p, 14, self.height() / 2, '@', th.font(14, 'semibold'), color)
            return
        icons.draw(p, self.icon, QRectF(13, self.height() / 2 - 8, 16, 16), color, 2.0)


class Segmented(QWidget):
    changed = Signal(int)

    def __init__(self, options, index=0):
        super().__init__()
        self.options, self.index = options, index
        self.f = th.font(12)
        fm = QFontMetricsF(self.f)
        self.widths = [fm.horizontalAdvance(o) + 20 for o in options]
        self.setFixedSize(int(sum(self.widths) + len(options) - 1 + 2), 22)
        self.setCursor(Qt.PointingHandCursor)

    def setIndex(self, i):
        self.index = i
        self.update()

    def mousePressEvent(self, e):
        x = 1
        for i, w in enumerate(self.widths):
            if x <= e.position().x() < x + w + 1:
                if i != self.index:
                    self.index = i
                    self.update()
                    self.changed.emit(i)
                break
            x += w + 1

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(QColor(th.FIELD))
        p.drawRoundedRect(r, 2, 2)
        x = 1
        for i, (o, w) in enumerate(zip(self.options, self.widths)):
            if i:
                p.fillRect(QRectF(x - 1, 1, 1, self.height() - 2), QColor(th.LINE2))
            if i == self.index:
                p.fillRect(QRectF(x, 1, w, self.height() - 2), QColor(th.SEG))
            draw_text(p, x + 10, self.height() / 2, o, self.f, th.TEXT if i == self.index else th.DIM)
            x += w + 1


class Switch(QWidget):
    """RUNKIT's on/off switch with a label to its left."""

    toggled = Signal(bool)

    def __init__(self, text, on=False, sub=''):
        super().__init__()
        self.text, self.on, self.sub = text, on, sub
        self.hover = False
        self.setFixedHeight(54 if sub else 40)
        self.setCursor(Qt.PointingHandCursor)

    def setChecked(self, on):
        self.on = bool(on)
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.on = not self.on
            self.update()
            self.toggled.emit(self.on)

    def paintEvent(self, e):
        p = painter(self)
        W, H = self.width(), self.height()
        if self.sub:
            draw_text(p, 0, H / 2 - 9, self.text, th.font(13.5), th.TEXT)
            draw_text(p, 0, H / 2 + 11, self.sub, th.font(11.5), th.DIM)
        else:
            draw_text(p, 0, H / 2, self.text, th.font(13.5), th.TEXT)
        r = QRectF(W - 40, H / 2 - 10, 38, 20)
        c = th.accent()
        p.setPen(Qt.NoPen)
        p.setBrush(c if self.on else QColor(th.TRACK))
        p.drawRoundedRect(r, 10, 10)
        p.setBrush(QColor('#111111' if self.on else ('#9A9EA6' if self.hover else '#6E727B')))
        p.drawEllipse(QPointF(r.right() - 10 if self.on else r.x() + 10, r.center().y()), 7, 7)


class IconChip(QWidget):
    """A page's icon on a soft tile of its colour."""

    def __init__(self, pid=None, size=28):
        super().__init__()
        self.pid = pid
        self.setFixedSize(size, size)

    def set_pid(self, pid):
        self.pid = pid
        self.update()

    def paintEvent(self, e):
        if not self.pid:
            return
        p = painter(self)
        c = th.page_color(self.pid)
        s = self.width()
        r = QRectF(0.5, 0.5, s - 1, s - 1)
        p.setPen(QPen(th.col(c, 0.35), 1))
        p.setBrush(th.col(c, 0.14))
        p.drawRoundedRect(r, th.mr(s * 0.26), th.mr(s * 0.26))
        m = s * 0.22
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'), r.adjusted(m, m, -m, -m), c, 2.0)


class SideTab(QWidget):
    clicked = Signal()

    def __init__(self, text, pid):
        super().__init__()
        self.text, self.pid = text, pid
        self.active = False
        self.hover = False
        self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor)

    def set_active(self, v):
        self.active = v
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        W, h = self.width(), self.height()
        c = th.page_color(self.pid)
        row = QRectF(8, 3, W - 17, h - 6)
        if self.active and th.brand():
            g = QLinearGradient(row.topLeft(), row.topRight())
            g.setColorAt(0, th.col(c, 0.2))
            g.setColorAt(0.75, th.col(c, 0.04))
            g.setColorAt(1, th.col(c, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(row, th.mr(7), th.mr(7))
            p.fillPath(th.slant(QRectF(-2, 9, 7, h - 18), 3), QColor(c))
        elif self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(th.SEL))
            p.drawRoundedRect(row, th.mr(7), th.mr(7))
            p.setBrush(QColor(c))
            p.drawRoundedRect(QRectF(0, 11, 3, h - 22), 1.5, 1.5)
        elif self.hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(th.TILE_HI))
            p.drawRoundedRect(row, th.mr(7), th.mr(7))
        chip_r = QRectF(16, (h - 26) / 2, 26, 26)
        if self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(th.col(c, 0.16))
            p.drawRoundedRect(chip_r, th.mr(7), th.mr(7))
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'), chip_r.adjusted(5, 5, -5, -5),
                   c if self.active or self.hover else '#7D818A', 2.0)
        draw_text(p, 52, h / 2, self.text, th.font(13.5, 'semibold' if self.active else 'regular'),
                  th.TEXT if self.active or self.hover else '#A2A6AE')


class SideHeader(QWidget):
    def __init__(self, text):
        super().__init__()
        self.text = text.upper()
        self.f = th.font(10.5, 'semibold', ls=8)
        self.setFixedHeight(32)

    def paintEvent(self, e):
        p = painter(self)
        x = 16
        if th.brand():
            tick = QRectF(16, self.height() - 15.5, 7, 9)
            p.fillPath(th.slant(tick, 3), th.accent_brush(tick, 'h'))
            x = 29
        draw_text(p, x, self.height() - 11, self.text, self.f, th.MUTE)


def paint_wordmark(p, x, y_mid, size):
    """RUNKIT's name: the accent bar and the word (no logo: owner 12-13). Returns the width drawn."""
    bh = round(size * 0.95)
    bar = QRectF(x, y_mid - bh / 2, 4, bh)
    p.fillRect(bar, th.accent_brush(bar))
    return draw_text(p, x + 12, y_mid, 'RUNKIT', th.font(size, 'bold', cond=True, ls=4), th.TEXT) + 12


class Wordmark(QWidget):
    def __init__(self, size=21, text='RUNKIT'):
        super().__init__()
        self.size_, self.text = size, text
        self.f = th.font(size, 'bold', cond=True, ls=4)
        w = QFontMetricsF(self.f).horizontalAdvance(text)
        self.setFixedSize(int(w + 14), int(size * 1.25))

    def paintEvent(self, e):
        p = painter(self)
        h = self.height()
        bh = round(self.size_ * 0.95)
        p.fillRect(QRectF(0, (h - bh) / 2, 4, bh), th.accent_brush(QRectF(0, (h - bh) / 2, 4, bh)))
        draw_text(p, 12, h / 2, self.text, self.f, th.TEXT)


class WinButton(QWidget):
    """The header's close (x) and minimise (-) buttons."""

    clicked = Signal()

    def __init__(self, kind='close'):
        super().__init__()
        self.kind = kind
        self.setFixedSize(26, 26)
        self.hover = False
        self.setCursor(Qt.PointingHandCursor)

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        if self.hover:
            p.fillRect(self.rect(), QColor(th.HOVER))
        p.setPen(QPen(QColor(th.TEXT if self.hover else th.DIM), 1.6, Qt.SolidLine, Qt.RoundCap))
        c = 13
        if self.kind == 'close':
            p.drawLine(QPointF(c - 5, c - 5), QPointF(c + 5, c + 5))
            p.drawLine(QPointF(c + 5, c - 5), QPointF(c - 5, c + 5))
            return
        p.drawLine(QPointF(c - 5, c + 1), QPointF(c + 5, c + 1))


class HelpDot(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(18, 18)
        self.tip = ''
        self.hover = False

    def set_tip(self, html):
        self.tip = html
        self.setVisible(bool(html))

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            if self.tip:
                QToolTip.showText(e.globalPos(), self.tip, self)
            return True
        if e.type() in (QEvent.Enter, QEvent.Leave):
            self.hover = e.type() == QEvent.Enter
            self.update()
        return super().event(e)

    def paintEvent(self, e):
        icons.draw(painter(self), 'info', QRectF(2, 2, 14, 14),
                   th.DIM if self.hover else '#6E727B', 2.3)


class Header(QWidget):
    def __init__(self, on_close, on_minimise=None):
        super().__init__()
        self.setFixedHeight(46)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(18, 0, 12, 0)
        self.lay.setSpacing(10)
        self.chip = IconChip(None, 26)
        self.lay.addWidget(self.chip)
        self.title = label('', 15.5, th.TEXT, 'semibold')
        self.lay.addWidget(self.title)
        self.help = HelpDot()
        self.lay.addWidget(self.help)
        self.lay.addStretch(1)
        self.act_slot = QHBoxLayout()
        self.act_slot.setSpacing(6)
        self.lay.addLayout(self.act_slot)
        self.lay.addSpacing(4)
        if on_minimise:
            m = WinButton('min')
            m.clicked.connect(on_minimise)
            self.lay.addWidget(m)
        c = WinButton('close')
        c.clicked.connect(on_close)
        self.lay.addWidget(c)
        self.acts = []

    def set_action(self, w):
        for a in self.acts:
            a.setVisible(a is w)
        if w is not None and w not in self.acts:
            self.acts.append(w)
            self.act_slot.addWidget(w)
            w.show()

    def set_page(self, title, pid, tip=''):
        self.chip.set_pid(pid)
        f = th.font(15.5, 'bold' if th.brand() else 'semibold')
        f.setItalic(th.brand())
        self.title.setFont(f)
        self.title.setText(title)
        self.help.set_tip(tip)

    def paintEvent(self, e):
        p = painter(self)
        line = QRectF(0, self.height() - 1, self.width(), 1)
        p.fillRect(line, QColor(th.LINE))
        if th.brand():
            g = QLinearGradient(line.topLeft(), line.topRight())
            a, b = th.accent(), th.accent_end()
            a.setAlphaF(0.75)
            b.setAlphaF(0.0)
            g.setColorAt(0, a)
            g.setColorAt(0.55, b)
            p.fillRect(line, g)


class FeatureTile(QWidget):
    """RUNKIT Home's big tile: icon, name, one line, something in the middle, and a caption + value at the bottom."""

    clicked = Signal()

    def __init__(self, pid, title, blurb, clickable=True):
        super().__init__()
        self.pid, self.title, self.blurb = pid, title, blurb
        self.cap, self.value, self.vcol = '', '', th.DIM
        self.bars = []
        self.hover = False
        self.clickable = clickable
        if clickable:
            self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(200)

    def set_head(self, pid, title, blurb):
        self.pid, self.title, self.blurb = pid, title, blurb
        self.update()

    def set_stat(self, cap, value, color=None):
        self.cap, self.value, self.vcol = cap, value, color or th.TEXT
        self.update()

    def set_bars(self, bars):
        """[(name, fraction done, text, colour)]"""
        self.bars = bars or []
        self.update()

    def paint_middle(self, p, r, c):
        if self.bars:
            n = len(self.bars)
            bh, gap = 34, 16
            y = r.center().y() - (n * bh + (n - 1) * gap) / 2
            f_n, f_t = th.font(12, 'semibold'), th.font(12, 'semibold', mono=True)
            for name, frac, text, col in self.bars:
                tw = QFontMetricsF(f_t).horizontalAdvance(text)
                name = QFontMetricsF(f_n).elidedText(name, Qt.ElideRight, max(20.0, r.width() - tw - 6))
                draw_text(p, r.x(), y + 8, name, f_n, th.TEXT)
                draw_text(p, r.right(), y + 8, text, f_t, col, right=True)
                bar = QRectF(r.x(), y + 22, r.width(), 8)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.TRACK))
                p.drawRoundedRect(bar, 4, 4)
                if frac > 0:
                    p.setBrush(QColor(col))
                    p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(8, bar.width() * min(1, frac)), 8), 4, 4)
                y += bh + gap
            return
        sz = min(r.width(), r.height()) * 0.62
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'),
                   QRectF(r.center().x() - sz / 2, r.center().y() - sz / 2, sz, sz),
                   th.col(c, 0.13), 1.4)

    def enterEvent(self, e):
        self.hover = self.clickable
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.clickable:
            self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        W, H = self.width(), self.height()
        c = th.page_color(self.pid)
        box = QRectF(0.5, 0.5, W - 1, H - 1)
        path = QPainterPath()
        path.addRoundedRect(box, th.mr(10), th.mr(10))
        p.fillPath(path, QColor(th.TILE_HI if self.hover else th.TILE))
        p.save()
        p.setClipPath(path)
        g = QRadialGradient(W - 10, 6, W * 0.75)
        g.setColorAt(0, th.col(c, 0.16 if self.hover else 0.1))
        g.setColorAt(1, th.col(c, 0.0))
        p.fillRect(box, g)
        p.restore()
        p.setPen(QPen(th.col(c, 0.55) if self.hover else QColor(th.LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        x = 16
        chip_r = QRectF(x, 16, 46, 46)
        p.setPen(QPen(th.col(c, 0.4), 1))
        p.setBrush(th.col(c, 0.15))
        p.drawRoundedRect(chip_r, th.mr(12), th.mr(12))
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'), chip_r.adjusted(11, 11, -11, -11), c, 2.0)
        f_title = th.font(17, 'semibold')
        draw_text(p, x, 86, QFontMetricsF(f_title).elidedText(self.title, Qt.ElideRight, W - 2 * x + 2),
                  f_title, th.TEXT)
        p.setFont(th.font(12))
        p.setPen(QColor(th.DIM))
        p.drawText(QRectF(x, 100, W - 2 * x, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.blurb)
        self.paint_middle(p, QRectF(x, 136, W - 2 * x, H - 62 - 136 - 10), c)
        p.fillRect(QRectF(x, H - 62, W - 2 * x, 1), QColor(th.LINE))
        draw_text(p, x, H - 42, self.cap, th.font(10, 'semibold', ls=8, caps=True), th.MUTE)
        f = th.font(14, 'semibold')
        val = QFontMetricsF(f).elidedText(self.value, Qt.ElideRight, W - 2 * x - 24)
        draw_text(p, x, H - 21, val, f, self.vcol)
        if self.clickable:
            ar = QRectF(W - 34, H - 32, 18, 18)
            p.setPen(QPen(QColor(c if self.hover else '#5A5E67'), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(ar.x() + 3, ar.center().y(), ar.right() - 3, ar.center().y())
            p.drawLine(ar.right() - 8, ar.y() + 4, ar.right() - 3, ar.center().y())
            p.drawLine(ar.right() - 8, ar.bottom() - 4, ar.right() - 3, ar.center().y())


class ListTile(FeatureTile):
    """A FeatureTile with a short list in the middle: [(glyph, text, colour, right text)]."""

    def __init__(self, pid, title, blurb, lines=(), clickable=False):
        super().__init__(pid, title, blurb, clickable)
        self.lines = list(lines)
        self.phase = 0.0

    def set_lines(self, lines):
        self.lines = list(lines)
        self.update()

    def paint_middle(self, p, r, c):
        if not self.lines:
            return super().paint_middle(p, r, c)
        W, x = r.width(), r.x()
        y = r.y() - 2 if self.blurb else 104
        for kind, text, color, right in self.lines[:6]:
            col = color or c
            glyph(p, kind, x + (4 if kind == 'dot' else 9), y + 9, col, self.phase)
            rw = 0
            if right:
                rw = draw_text(p, x + W, y + 9, right, th.font(11.5, 'semibold', mono=True), col,
                               right=True) + 8
            f = th.font(12.5)
            tx = x + (16 if kind == 'dot' else 26)
            t = QFontMetricsF(f).elidedText(text, Qt.ElideRight, x + W - tx - rw)
            draw_text(p, tx, y + 9, t, f, th.DIM if kind == 'todo' else th.TEXT)
            y += 25
