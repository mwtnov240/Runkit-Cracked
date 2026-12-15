from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QSize, QEvent
from PySide6.QtGui import QPainter, QColor, QPen, QFontMetricsF, QIcon, QPixmap, QPainterPath, QPalette, QRegion, QLinearGradient
from PySide6.QtWidgets import QDialog, QWidget, QLabel, QHBoxLayout, QVBoxLayout, QPushButton, QLineEdit, QComboBox, QSizePolicy, QToolTip, QProxyStyle, QStyle
import icons
import theme as th
import lang
import winapi
from cardview import key_pixmap


def painter(w):
    p = QPainter(w)
    p.setRenderHints(
        QPainter.Antialiasing
        | QPainter.TextAntialiasing
        | QPainter.SmoothPixmapTransform
    )
    return p


def draw_text(p, x, y_mid, text, f, color, right=False):
    t = text
    t = lang.T(t)
    fm = QFontMetricsF(f)
    y = y_mid - (fm.ascent() + fm.descent()) / 2 + fm.ascent()
    if right:
        x -= fm.horizontalAdvance(t)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QPointF(x, y), t)
    return fm.horizontalAdvance(t)


def label(text, px=13, color=th.TEXT, weight='regular', mono=False, wrap=False, ls=None, caps=False):
    lbl = QLabel(lang.T(text))
    lbl.setProperty('rk_src', text)
    lbl.setFont(th.font(px, weight, mono, ls=ls, caps=caps))
    lbl.setStyleSheet(f'color:{color}; background:transparent;')
    lbl.setWordWrap(wrap)
    return lbl


class CheckRow(QWidget):
    toggled = Signal(bool)

    def __init__(self, text, checked=False, bind=None):
        super().__init__()
        self.text = text
        self.checked = checked
        self.bind = bind
        self.hover = False
        self.setFixedHeight(20)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def setChecked(self, v):
        self.checked = bool(v)
        self.update()

    def set_bind(self, b):
        self.bind = b
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.checked = not self.checked
            self.update()
            self.toggled.emit(self.checked)

    def paintEvent(self, e):
        p = painter(self)
        cy = self.height() / 2
        box = QRectF(0.5, (cy - 6) + 0.5, 11, 11)
        accent = th.accent()
        if self.checked:
            p.setPen(QPen(accent.darker(150), 1))
            p.setBrush(th.accent_brush(box, 'h'))
        else:
            p.setPen(QPen(QColor(th.BOX_HI if self.hover else th.BOX), 1))
            p.setBrush(QColor(th.FIELD))
        p.drawRoundedRect(box, 2, 2)
        draw_text(p, 21, cy, self.text, th.font(13),
                  th.TEXT if (self.checked or self.hover) else th.DIM)
        if self.bind:
            draw_text(p, self.width(), cy, f'[{self.bind}]',
                      th.font(11, mono=True), '#7E838D', right=True)


class Slider(QWidget):
    changed = Signal(float)

    def __init__(self, text, lo, hi, step, value, fmt):
        super().__init__()
        self.text = text
        self.lo = lo
        self.hi = hi
        self.step = step
        self.fmt = fmt
        self.value = value
        self.setFixedHeight(29)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def setValue(self, v):
        self.value = v
        self.update()

    def _from_x(self, x):
        frac = min(1.0, max(0.0, x / max(1, self.width())))
        v = self.lo + frac * (self.hi - self.lo)
        v = round(round(v / self.step) * self.step, 4)
        if v != self.value:
            self.value = v
            self.update()
            self.changed.emit(v)

    def mousePressEvent(self, e):
        self._from_x(e.position().x())

    def mouseMoveEvent(self, e):
        if e.buttons() & Qt.LeftButton:
            self._from_x(e.position().x())

    def wheelEvent(self, e):
        delta = self.step if e.angleDelta().y() > 0 else -self.step
        v = round(min(self.hi, max(self.lo, self.value + delta)), 4)
        if v != self.value:
            self.value = v
            self.update()
            self.changed.emit(v)

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        draw_text(p, 0, 8, self.text, th.font(13), th.TEXT)
        draw_text(p, w, 8, self.fmt(self.value), th.font(11, mono=True),
                  th.DIM, right=True)
        track = QRectF(0.5, 22.5, w - 1, 6)
        p.setPen(QPen(QColor(th.SLIDE), 1))
        p.setBrush(QColor(th.FIELD))
        p.drawRect(track)
        frac = (self.value - self.lo) / (self.hi - self.lo)
        p.fillRect(QRectF(1, 23, max(2, (w - 2) * frac), 5),
                   th.accent_brush(QRectF(1, 23, w - 2, 5)))


class Segmented(QWidget):
    changed = Signal(int)

    def __init__(self, options, index=0):
        super().__init__()
        self.options = options
        self.index = index
        self.f = th.font(12)
        fm = QFontMetricsF(self.f)
        self.widths = [fm.horizontalAdvance(lang.T(o)) + 20 for o in options]
        self.setFixedSize(int(sum(self.widths) + len(options) - 1 + 2), 22)
        self.setCursor(Qt.PointingHandCursor)

    def setIndex(self, i):
        self.index = i
        self.update()

    def mousePressEvent(self, e):
        x0 = 1
        x = e.position().x()
        for i, w in enumerate(self.widths):
            if x0 <= x < x0 + w + 1:
                if i != self.index:
                    self.index = i
                    self.update()
                    self.changed.emit(i)
                break
            x0 += w + 1

    def paintEvent(self, e):
        p = painter(self)
        frame = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(QColor(th.FIELD))
        p.drawRoundedRect(frame, 2, 2)
        x = 1
        for i, (text, w) in enumerate(zip(self.options, self.widths)):
            if i:
                p.fillRect(QRectF(x - 1, 1, 1, self.height() - 2), QColor(th.LINE2))
            if i == self.index:
                p.fillRect(QRectF(x, 1, w, self.height() - 2), QColor(th.SEG))
            draw_text(p, x + 10, self.height() / 2, text, self.f,
                      th.TEXT if i == self.index else th.DIM)
            x += w + 1


class KeyBind(QWidget):
    started = Signal()
    bound = Signal(str)
    cancelled = Signal()

    def __init__(self, value, clearable=False):
        super().__init__()
        self.value = value
        self.clearable = clearable
        self.listening = False
        self.error = False
        self.f = th.font(11, mono=True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(20)
        self._fit()

    def text(self):
        if self.listening:
            return '[Press a key…]'
        if not self.value:
            return '[Not set]'
        return f'[{self.value}]' + (' in use' if self.error else '')

    def _fit(self):
        self.setFixedWidth(int(QFontMetricsF(self.f).horizontalAdvance(self.text()) + 2))
        self.update()

    def set_value(self, v, error=False):
        self.value = v
        self.error = error
        self._fit()

    def mousePressEvent(self, e):
        if not self.listening:
            self.listening = True
            self.setFocus()
            self.grabKeyboard()
            self._fit()
            self.started.emit()

    def _stop(self):
        self.listening = False
        self.releaseKeyboard()
        self._fit()

    def keyPressEvent(self, e):
        if not self.listening:
            return
        vk = e.nativeVirtualKey()
        if vk == 27:
            self._stop()
            self.cancelled.emit()
            return
        if vk in winapi.MODIFIER_VKS or vk == 0:
            return
        if vk not in (8, 46) and e.modifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier):
            self._stop()
            if self.clearable:
                self.value = ''
                self.error = False
                self._fit()
                self.bound.emit('')
            else:
                self.cancelled.emit()
            return
        mods = 0
        m = e.modifiers()
        if m & Qt.ControlModifier:
            mods |= winapi.MOD_CONTROL
        if m & Qt.AltModifier:
            mods |= winapi.MOD_ALT
        if m & Qt.ShiftModifier:
            mods |= winapi.MOD_SHIFT
        self.value = winapi.bind_text(mods, vk)
        self.error = False
        self._stop()
        self.bound.emit(self.value)

    def focusOutEvent(self, e):
        if self.listening:
            self._stop()
            self.cancelled.emit()

    def paintEvent(self, e):
        p = painter(self)
        if self.listening:
            color = th.accent()
        else:
            color = QColor(th.RED if self.error else ('#7E838D' if self.value else '#565B66'))
        draw_text(p, self.width(), self.height() / 2, self.text(), self.f,
                  color, right=True)


class Row(QWidget):
    def __init__(self, text, control=None, sub=None):
        super().__init__()
        self.text = text
        self.sub = sub
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        left = QVBoxLayout()
        left.setSpacing(2)
        left.addWidget(label(text, 13, th.TEXT))
        if sub:
            left.addWidget(label(sub, 11, th.MUTE, wrap=True))
        lay.addLayout(left, 1)
        if control is not None:
            if isinstance(control, QLabel):
                control.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(control, 0, Qt.AlignVCenter)


def tip_html(text):
    return f'<qt>{lang.T(text)}</qt>'


class GroupBox(QWidget):
    def __init__(self, title, spacing=12, tip=None):
        super().__init__()
        self.title = title
        self.tip = tip
        self.tip_rect = QRectF()
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 26, 14, 14)
        self.body.setSpacing(spacing)

    def add(self, w, stretch=0):
        self.body.addWidget(w, stretch)
        return w

    def set_tip(self, tip):
        self.tip = tip
        self.update()

    def event(self, e):
        if e.type() == QEvent.ToolTip:
            if self.tip and self.tip_rect.adjusted(-5, -5, 5, 5).contains(QPointF(e.pos())):
                QToolTip.showText(e.globalPos(), tip_html(self.tip), self)
                return True
            QToolTip.hideText()
            return True
        return super().event(e)

    def paintEvent(self, e):
        p = painter(self)
        box = QRectF(0.5, 8.5, self.width() - 1, self.height() - 9)
        f = th.font(12, 'semibold')
        tw = QFontMetricsF(f).horizontalAdvance(self.title)
        x0 = 26 if th.brand() else 14
        gap = (20 if self.tip else 0) + (x0 - 14)
        if th.glass():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 7))
            p.drawRoundedRect(box, th.mr(5), th.mr(5))
        p.save()
        p.setClipRegion(QRegion(self.rect()).subtracted(
            QRegion(QRectF(9, 0, tw + 10 + gap, 17).toAlignedRect())))
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, th.mr(5), th.mr(5))
        p.restore()
        if th.brand():
            mark = QRectF(14, 4.5, 7, 9)
            p.fillPath(th.slant(mark, 3), th.accent_brush(mark, 'h'))
        draw_text(p, x0, 8.5, self.title, f, '#A3A7AF')
        self.tip_rect = QRectF()
        if self.tip:
            self.tip_rect = QRectF(x0 + tw + 6, 1.5, 14, 14)
            icons.draw(p, 'info', self.tip_rect, '#6E727B', 2.3)


BUTTON_QSS = (
    f'QPushButton{{background:{th.FIELD};border:1px solid {th.LINE2};'
    f'border-radius:2px;color:{th.TEXT};padding:0 12px;}}'
    f'QPushButton:hover{{background:{th.HOVER};border-color:#3A3C44;}}'
    f'QPushButton:pressed{{background:#25272D;}}'
)
MENU_QSS = (
    f'QMenu{{background:{th.FIELD};color:{th.TEXT};'
    f'border:1px solid {th.LINE2};padding:4px;}}'
    f'QMenu::item{{padding:5px 18px;}}'
    f'QMenu::item:selected{{background:#2A2C33;}}'
    f'QMenu::item:disabled{{color:{th.MUTE};}}'
    f'QMenu::separator{{height:1px;background:{th.LINE2};margin:4px 6px;}}'
)


def button(text, cb=None):
    btn = QPushButton(lang.T(text))
    btn.setProperty('rk_src', text)
    btn.setFont(th.font(12.5))
    btn.setFixedHeight(26)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFocusPolicy(Qt.NoFocus)
    if cb:
        btn.clicked.connect(cb)
    return btn


def _search_icon():
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(th.MUTE), 3))
    p.drawEllipse(QRectF(5, 5, 16, 16))
    p.drawLine(QPointF(19, 19), QPointF(27, 27))
    p.end()
    return QIcon(pm)


def search_field(placeholder):
    edit = QLineEdit()
    edit.setPlaceholderText(lang.T(placeholder))
    edit.setFont(th.font(12.5))
    edit.setFixedHeight(26)
    edit.addAction(_search_icon(), QLineEdit.LeadingPosition)
    pal = edit.palette()
    pal.setColor(QPalette.PlaceholderText, QColor(th.MUTE))
    edit.setPalette(pal)
    return edit


class Dropdown(QComboBox):
    def __init__(self, items, width=112):
        super().__init__()
        self.addItems(items)
        self.setFixedSize(width, 26)
        self.setFont(th.font(12.5))
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, e):
        p = painter(self)
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(QColor(th.FIELD))
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1),
                          th.mr(3), th.mr(3))
        draw_text(p, 9, self.height() / 2, self.currentText(), th.font(12.5), th.TEXT)
        cx = self.width() - 13
        cy = self.height() / 2
        p.setPen(QPen(QColor(th.DIM), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([
            QPointF(cx - 4, cy - 2),
            QPointF(cx, cy + 2),
            QPointF(cx + 4, cy - 2),
        ])


class IconChip(QWidget):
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
        color = th.page_color(self.pid)
        s = self.width()
        r = QRectF(0.5, 0.5, s - 1, s - 1)
        p.setPen(QPen(th.col(color, 0.35), 1))
        p.setBrush(th.col(color, 0.14))
        p.drawRoundedRect(r, th.mr(s * 0.26), th.mr(s * 0.26))
        pad = s * 0.22
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'),
                   r.adjusted(pad, pad, -pad, -pad), color, 2.0)


class SideTab(QWidget):
    clicked = Signal()

    def __init__(self, text, soon=False, pid=None):
        super().__init__()
        self.text = text
        self.soon = soon
        self.pid = pid
        self.active = False
        self.hover = False
        self.compact = False
        self.vip = False
        self.setFixedHeight(32 if pid else 30)
        if not soon:
            self.setCursor(Qt.PointingHandCursor)
        if soon:
            self.setToolTip('Coming later')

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
        if not self.soon and e.button() == Qt.LeftButton:
            self.clicked.emit()

    def paintEvent(self, e):
        if self.pid:
            return self.paint_icon_tab()
        p = painter(self)
        h = self.height()
        if self.active:
            p.fillRect(self.rect(), QColor('#16171B'))
            p.fillRect(QRectF(0, 0, 2, h), th.accent_brush(QRectF(0, 0, 2, h)))
        elif self.hover and not self.soon:
            p.fillRect(self.rect(), QColor('#121316'))
        if self.active or (self.hover and not self.soon):
            color = th.TEXT
        elif self.soon:
            color = '#4E525A'
        else:
            color = '#A2A6AE'
        draw_text(p, 16, h / 2, self.text, th.font(13.5), color)
        if self.soon:
            draw_text(p, self.width() - 16, h / 2, 'soon',
                      th.font(10, mono=True), '#41444B', right=True)

    def paint_icon_tab(self):
        p = painter(self)
        w = self.width()
        h = self.height()
        color = th.page_color(self.pid)
        box = QRectF(8, 3, w - 17, h - 6)
        if self.active and th.brand():
            grad = QLinearGradient(box.topLeft(), box.topRight())
            grad.setColorAt(0, th.col(color, 0.2))
            grad.setColorAt(0.75, th.col(color, 0.04))
            grad.setColorAt(1, th.col(color, 0.0))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(box, th.mr(7), th.mr(7))
            p.fillPath(th.slant(QRectF(-2, 9, 7, h - 18), 3), QColor(color))
        elif self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(th.SEL))
            p.drawRoundedRect(box, th.mr(7), th.mr(7))
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(0, 11, 3, h - 22), 1.5, 1.5)
        elif self.hover:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(th.TILE_HI))
            p.drawRoundedRect(box, th.mr(7), th.mr(7))
        icon_rect = QRectF((w - 26) / 2 - 0.5 if self.compact else 16,
                           (h - 26) / 2, 26, 26)
        if self.active:
            p.setPen(Qt.NoPen)
            p.setBrush(th.col(color, 0.16))
            p.drawRoundedRect(icon_rect, th.mr(7), th.mr(7))
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'),
                   icon_rect.adjusted(5, 5, -5, -5),
                   color if (self.active or self.hover) else '#7D818A', 2.0)
        if not self.compact:
            draw_text(p, 52, h / 2, self.text,
                      th.font(13.5, 'semibold' if self.active else 'regular'),
                      th.TEXT if (self.active or self.hover) else '#A2A6AE')
        if self.vip:
            gold = QColor('#FFC24B')
            if self.compact:
                p.setPen(Qt.NoPen)
                p.setBrush(gold)
                p.drawEllipse(QRectF(icon_rect.right() - 5, icon_rect.y() - 1, 7, 7))
                return
            vf = th.font(9, 'bold', ls=6)
            vw = QFontMetricsF(vf).horizontalAdvance('VIP') + 10
            vr = QRectF(w - 17 - vw, h / 2 - 8, vw, 16)
            p.setPen(Qt.NoPen)
            gold.setAlphaF(0.16)
            p.setBrush(gold)
            p.drawRoundedRect(vr, 3, 3)
            draw_text(p, vr.x() + 5, h / 2, 'VIP', vf, '#FFC24B')


class Wordmark(QWidget):
    def __init__(self, size=21, text='RUNKIT'):
        super().__init__()
        self.size_ = size
        self.text = text
        self.f = th.font(size, 'bold', cond=True, ls=4)
        w = QFontMetricsF(self.f).horizontalAdvance(text)
        self.setFixedSize(int(w + 14), int(size * 1.25))

    def paintEvent(self, e):
        p = painter(self)
        h = self.height()
        bar = round(self.size_ * 0.95)
        p.fillRect(QRectF(0, (h - bar) / 2, 4, bar),
                   th.accent_brush(QRectF(0, (h - bar) / 2, 4, bar)))
        draw_text(p, 12, h / 2, self.text, self.f, th.TEXT)


class CloseButton(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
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
        p.setPen(QPen(QColor(th.TEXT if self.hover else th.DIM),
                      1.6, Qt.SolidLine, Qt.RoundCap))
        c = 13
        p.drawLine(QPointF(c - 5, c - 5), QPointF(c + 5, c + 5))
        p.drawLine(QPointF(c + 5, c - 5), QPointF(c - 5, c + 5))


class SubTabs(QWidget):
    changed = Signal(int)

    def __init__(self, options, index=0):
        super().__init__()
        self.options = options
        self.index = index
        self.f = th.font(13)
        fm = QFontMetricsF(self.f)
        self.widths = [fm.horizontalAdvance(lang.T(o)) + 20 for o in options]
        self.setFixedSize(int(sum(self.widths)), 46)
        self.setCursor(Qt.PointingHandCursor)

    def set_index(self, i):
        if i != self.index:
            self.index = i
            self.update()
            self.changed.emit(i)

    def set_options(self, options, index):
        if options == self.options and index == self.index:
            return
        fm = QFontMetricsF(self.f)
        self.options = list(options)
        self.index = index
        self.widths = [fm.horizontalAdvance(lang.T(o)) + 20 for o in options]
        self.setFixedSize(int(sum(self.widths)), 46)
        self.setMouseTracking(True)
        self.update()

    def mouseMoveEvent(self, e):
        tip = ''
        x = 0
        mx = e.position().x()
        for opt, w in zip(self.options, self.widths):
            if x <= mx < x + w:
                tip = (getattr(self, 'tips', None) or {}).get(opt, '')
            x += w
        self.setToolTip(tip)

    def mousePressEvent(self, e):
        x = 0
        mx = e.position().x()
        for i, w in enumerate(self.widths):
            if x <= mx < x + w:
                if i != self.index:
                    self.index = i
                    self.update()
                    self.changed.emit(i)
            x += w

    def paintEvent(self, e):
        p = painter(self)
        x = 0
        for i, (opt, w) in enumerate(zip(self.options, self.widths)):
            active = i == self.index
            if opt == '+':
                draw_text(p, x + 10, self.height() / 2, opt,
                          th.font(17, 'semibold'), th.accent())
            else:
                draw_text(p, x + 10, self.height() / 2, opt, self.f,
                          th.TEXT if active else th.DIM)
            if opt in (getattr(self, 'marks', None) or ()):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.GREEN))
                p.drawEllipse(QRectF(x + w - 9, self.height() / 2 - 9, 5, 5))
            if active:
                bar = QRectF(x + 10, self.height() - 2, w - 20, 2)
                p.fillRect(bar, th.accent_brush(bar))
            x += w


class FilterTabs(QWidget):
    changed = Signal(int)

    def __init__(self, items, index=0):
        super().__init__()
        self.items = items
        self.index = index
        self.f = th.font(13)
        self.fc = th.font(10.5, mono=True)
        self.setFixedHeight(22)
        self.hits = []

    def mousePressEvent(self, e):
        mx = e.position().x()
        for i, (lo, hi) in enumerate(self.hits):
            if lo <= mx < hi:
                if i != self.index:
                    self.index = i
                    self.update()
                    self.changed.emit(i)

    def paintEvent(self, e):
        p = painter(self)
        x = 2
        self.hits = []
        accent = th.accent()
        for i, (name, count) in enumerate(self.items):
            active = i == self.index
            start = x
            x += draw_text(p, x, 11, name, self.f,
                           accent if active else th.DIM) + 5
            faint = QColor(accent)
            faint.setAlphaF(0.6)
            x += draw_text(p, x, 11.5, str(count), self.fc,
                           faint if active else th.MUTE)
            self.hits.append((start - 6, x + 8))
            x += 16


class KeyTile(QWidget):
    clicked = Signal(str)

    def __init__(self, kid, rarity):
        super().__init__()
        self.kid = kid
        self.rarity = rarity
        self.selected = False
        self.hover = False
        self.setFixedSize(56, 56)
        self.setCursor(Qt.PointingHandCursor)

    def set_selected(self, v):
        self.selected = v
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.kid)

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, 55, 55)
        path = QPainterPath()
        path.addRoundedRect(r, 2, 2)
        p.fillPath(path, QColor(th.KEYSEL if self.selected else
                                (th.FIELD if self.hover else th.TILE_HI)))
        pix = key_pixmap(self.kid)
        if not pix.isNull():
            s = min(42 / pix.width(), 42 / pix.height())
            w = pix.width() * s
            h = pix.height() * s
            p.drawPixmap(QRectF(28 - w / 2, 27 - h / 2, w, h),
                         pix, QRectF(pix.rect()))
        p.save()
        p.setClipPath(path)
        p.fillRect(QRectF(0, 54, 56, 2),
                   QColor(th.RARITY.get(self.rarity, ('#888',))[0]))
        p.restore()
        if self.selected:
            p.setPen(th.accent_pen(QRectF(0, 0, 56, 56)))
        else:
            p.setPen(QPen(QColor(th.LINE2 if self.hover else th.LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)


class Swatches(QWidget):
    changed = Signal(str)

    def __init__(self, colors, current):
        super().__init__()
        self.colors = colors
        self.current = current
        self.setFixedSize(len(colors) * 23 - 7, 16)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        idx = int(e.position().x() // 23)
        if 0 <= idx < len(self.colors):
            self.current = self.colors[idx]
            self.update()
            self.changed.emit(self.current)

    def paintEvent(self, e):
        p = painter(self)
        for i, color in enumerate(self.colors):
            x = i * 23
            if color.lower() == self.current.lower():
                p.setPen(QPen(QColor(th.TEXT), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x + 0.5, 0.5, 15, 15), 2, 2)
            p.fillRect(QRectF(x + 2, 2, 12, 12), QColor(color))


class CardView(QWidget):
    def __init__(self):
        super().__init__()
        self.card = None
        self.scale = 1.0
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_card(self, card, scale=1.0):
        self.card = card
        self.scale = scale
        self.update()

    def paintEvent(self, e):
        if not self.card:
            return
        p = painter(self)
        s = min(self.scale, self.width() / self.card.w, self.height() / self.card.h)
        p.translate(max(0.0, (self.width() - self.card.w * s) / 2), 0)
        p.scale(s, s)
        self.card.paint(p)


class ConfirmDialog(QDialog):
    def __init__(self, parent, title, text, ok_text='Remove'):
        super().__init__(parent.window() if parent else None,
                         Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(8)
        lay.addWidget(label(title, 15, th.TEXT, 'semibold'))
        msg = label(text, 12.5, th.DIM, wrap=True)
        lay.addWidget(msg)
        lay.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        cancel = button('Cancel', self.reject)
        cancel.setMinimumWidth(84)
        row.addWidget(cancel)
        ok = button(ok_text, self.accept)
        ok.setObjectName('danger')
        ok.setMinimumWidth(96)
        row.addWidget(ok)
        lay.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        parent = self.parentWidget()
        if parent:
            geo = parent.frameGeometry()
            self.move(geo.center().x() - self.width() // 2,
                      geo.center().y() - self.height() // 2)

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        th.dialog_bg(p, r, th.mr(8))
        p.fillRect(QRectF(th.mr(8), 0.5, self.width() - 2 * th.mr(8), 2),
                   QColor(th.RED))


def confirm(parent, title, text, ok_text='Remove'):
    return ConfirmDialog(parent, title, text, ok_text).exec() == QDialog.Accepted


class RarityHead(QWidget):
    def __init__(self, rarity):
        super().__init__()
        self.rarity = rarity
        self.count = 0
        self.setFixedHeight(24)

    def set_count(self, n):
        self.count = n
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        color, name = th.RARITY.get(self.rarity, (th.DIM, self.rarity.upper()))
        cy = self.height() - 8
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(0, cy - 3, 6, 6))
        f = th.font(10.5, 'semibold', ls=8)
        draw_text(p, 12, cy, name, f, color)
        x = 12 + QFontMetricsF(f).horizontalAdvance(name) + 8
        draw_text(p, x, cy, str(self.count), th.font(10.5, mono=True), th.MUTE)
        x += 22
        p.fillRect(QRectF(x, cy, max(0, self.width() - x - 2), 1),
                   QColor(th.LINE))


RARITY_ORDER = ['exotic', 'legendary', 'epic', 'uncommon']


def rarity_grid(parent_layout):
    style = 'background:transparent;'
    from PySide6.QtWidgets import QScrollArea, QFrame, QGridLayout
    container = QWidget()
    container.setStyleSheet(style)
    grid = QGridLayout(container)
    grid.setContentsMargins(0, 0, 8, 0)
    grid.setHorizontalSpacing(5)
    grid.setVerticalSpacing(5)
    grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
    scroll = QScrollArea()
    scroll.setWidget(container)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setStyleSheet('QScrollArea{background:transparent;}')
    scroll.viewport().setStyleSheet(style)
    parent_layout.addWidget(scroll, 1)
    return grid


def fill_rarity_grid(grid, heads, items, tile_of, rarity_of, cols=6):
    for h in list(heads.values()):
        grid.removeWidget(h)
        h.hide()
    out = []
    row = 0
    for rarity in RARITY_ORDER + sorted({rarity_of(it) for it in items} - set(RARITY_ORDER)):
        group = [it for it in items if rarity_of(it) == rarity]
        if not group:
            continue
        head = heads.setdefault(rarity, RarityHead(rarity))
        head.set_count(len(group))
        grid.addWidget(head, row, 0, 1, cols)
        head.show()
        row += 1
        for i, it in enumerate(group):
            tile = tile_of(it)
            grid.addWidget(tile, row + i // cols, i % cols)
            tile.show()
        row += (len(group) + cols - 1) // cols
        out += group
    return out


class EmptySteps(QWidget):
    def __init__(self, title, steps, gives=''):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)
        lay.addStretch(1)
        lay.addWidget(label(title, 14, th.TEXT, 'semibold'))
        for i, step in enumerate(steps):
            lay.addWidget(label(f'{i + 1}.  {step}', 12, th.DIM, wrap=True))
        if gives:
            lay.addSpacing(2)
            lay.addWidget(label(gives, 11.5, th.MUTE, wrap=True))
        lay.addStretch(1)

    def paintEvent(self, e):
        p = painter(self)
        pen = QPen(QColor(th.LINE2), 1)
        pen.setDashPattern([4, 4])
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1),
                          th.mr(5), th.mr(5))


def explain(title, *args):
    return f'<qt><b>{title}</b><br>' + '<br><br>'.join(args) + '</qt>'


class QuickTips(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, data=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 300
        return super().styleHint(hint, option, widget, data)
