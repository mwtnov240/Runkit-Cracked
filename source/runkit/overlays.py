import math
import time
from PySide6.QtCore import Qt, QRectF, QTimer, QPointF
from PySide6.QtGui import QColor, QPen, QPainterPath, QFontMetricsF
from PySide6.QtWidgets import QWidget
import theme as th
import winapi
from widgets import painter, draw_text

PANEL = None


class OverlayWindow(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._styled = False

    def present(self):
        if not self.isVisible():
            self.show()
        hwnd = int(self.winId())
        if not self._styled:
            winapi.make_overlay(hwnd)
            self._styled = True
        winapi.keep_topmost(hwnd)


class CardWindow(OverlayWindow):
    def __init__(self):
        super().__init__()
        self.card = None
        self.s = 1.0
        self.m = 0
        self.routed = False

    def present(self):
        if PANEL is not None:
            self.routed = True
            if self.card is not None:
                PANEL.show_card(self.card)
            return
        super().present()

    def hide(self):
        self.routed = False
        super().hide()

    def shown(self):
        return self.routed or self.isVisible()

    def set_card(self, card, s):
        self.card = card
        self.s = s
        self.m = int(math.ceil(th.SHADOW * s)) if th.HUD['shadow'] else 0
        self.resize(
            math.ceil(card.w * s) + 2 * self.m,
            math.ceil(card.h * s) + 2 * self.m)
        self.update()

    def move_card(self, x, y):
        self.move(int(x) - self.m, int(y) - self.m)

    def paintEvent(self, e):
        if self.card:
            p = painter(self)
            p.translate(self.m, self.m)
            p.scale(self.s, self.s)
            if self.m:
                self.card.paint_shadow(p)
            self.card.paint(p)


class Watermark(OverlayWindow):
    def present(self):
        if PANEL is not None:
            return
        super().present()

    def __init__(self):
        super().__init__()
        self.cards_on = True
        self.menu_key = 'INS'
        self.user = ''
        self.f_brand = th.font(13, 'bold', cond=True, ls=4)
        self.f = th.font(12)
        self.f_mono = th.font(10.5, mono=True)
        self._fit()

    def set_state(self, cards_on, menu_key):
        key = 'INS' if menu_key == 'INSERT' else menu_key
        if (cards_on, key) != (self.cards_on, self.menu_key):
            self.cards_on = cards_on
            self.menu_key = key
            self._fit()

    def set_user(self, name):
        name = (name or '').strip()
        if name != self.user:
            self.user = name
            self._fit()

    def _parts(self):
        parts = [
            ('RUNKIT', self.f_brand),
            ('|', self.f),
            ('dot', None),
            ('cards on' if self.cards_on else 'cards off', self.f),
            ('|', self.f),
            (f'[{self.menu_key}] menu', self.f_mono),
        ]
        if self.user:
            parts += [('|', self.f), (self.user, self.f_mono)]
        return parts

    def _fit(self):
        w = 22
        for text, font in self._parts():
            w += 11 if text == 'dot' else QFontMetricsF(font).horizontalAdvance(text) + 9
        self.resize(int(w), 26)
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = th.panel_bg(p, r, radius=min(th.hud_radius(), 6.0))
        p.save()
        p.setClipPath(path)
        th.panel_edge(p, r, th.accent(), 'top', grad=True)
        p.restore()
        th.panel_border(p, path)
        x = 11
        y = self.height() / 2 + 1
        for text, font in self._parts():
            if text == 'dot':
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.GREEN if self.cards_on else th.MUTE))
                p.drawEllipse(QRectF(x, y - 2.5, 5, 5))
                x += 11
                continue
            if text == 'RUNKIT':
                color = th.TEXT
            elif text == '|':
                color = th.LINE2
            elif font is self.f_mono:
                color = th.MUTE
            else:
                color = th.DIM
            x += draw_text(p, x, y, text, font, color) + 9


class Toast(OverlayWindow):
    def __init__(self):
        super().__init__()
        self.title = ''
        self.line = ''
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.resize(280, 54)

    def pop(self, title, line, x, y, seconds=4.0):
        self.title = title
        self.line = line
        w = max(280, QFontMetricsF(th.font(11, mono=True)).horizontalAdvance(line) + 40)
        self.resize(int(w), 54)
        self.move(int(x - self.width()), int(y))
        self.update()
        self.present()
        self.timer.start(int(seconds * 1000))

    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = th.panel_bg(p, r)
        p.save()
        p.setClipPath(path)
        th.panel_edge(p, r, th.accent(), 'left', grad=True)
        p.restore()
        th.panel_border(p, path)
        draw_text(p, 14, 19, self.title, th.font(13.5, 'semibold'), th.TEXT)
        draw_text(p, 14, 37, self.line, th.font(11, mono=True), th.DIM)


class PopStack(OverlayWindow):
    W, H, GAP, SLIDE = 318, 62, 8, 28
    IN = 0.3
    OUT = 0.35
    GLIDE = 0.3

    def __init__(self):
        super().__init__()
        self.items = []
        self.anchor = (0, 0)
        self.anim = QTimer(self)
        self.anim.setTimerType(Qt.PreciseTimer)
        self.anim.setInterval(16)
        self.anim.timeout.connect(self._step)

    def push(self, kind, title, line, seconds=8.0, meta=''):
        if PANEL is not None:
            PANEL.push(kind, title, line, seconds, meta)
            return
        now = time.monotonic()
        self.items = [it for it in self.items if it['title'] != title]
        self.items.insert(0, {
            'kind': kind,
            'title': title,
            'line': line,
            'meta': meta,
            'born': now,
            'life': seconds,
            'y': 0.0,
            'from': 0.0,
            'to': 0.0,
            't0': now,
        })
        del self.items[4:]
        self._fit(True)
        self.present()
        self._go()

    def drop(self, title):
        if PANEL is not None:
            PANEL.drop(title)
            return
        now = time.monotonic()
        for it in self.items:
            if it['title'] == title:
                it['life'] = min(it['life'], now - it['born'])
        if self.items:
            self._go()

    def _go(self):
        if not self.anim.isActive():
            self.anim.start(16)
            return
        if self.anim.interval() != 16:
            self.anim.setInterval(16)

    def present(self):
        if PANEL is not None:
            return
        super().present()

    def place(self, right, top):
        if (right, top) != self.anchor:
            self.anchor = (right, top)
            self._fit(True)

    def slot(self, n):
        return n * (self.H + self.GAP)

    def _fit(self, settled):
        h = max([self.slot(i) for i in range(len(self.items))]
                + [it['y'] for it in self.items] + [0]) + self.H
        h = int(math.ceil(h))
        if (h > self.height()
                or (settled and h < self.height())
                or self.width() != self.W + self.SLIDE):
            self.resize(self.W + self.SLIDE, h)
        self.move(int(self.anchor[0] - self.width()), int(self.anchor[1]))

    def busy(self, now):
        for i, it in enumerate(self.items):
            age = now - it['born']
            if (age < self.IN or age > it['life'] or it['y'] != it['to']
                    or it['to'] != self.slot(i)):
                return True
        return False

    def _step(self):
        now = time.monotonic()
        kept = [it for it in self.items if now - it['born'] < it['life'] + self.OUT]
        if len(kept) != len(self.items):
            self.items = kept
        if not self.items:
            self.anim.stop()
            self.hide()
            return
        moved = False
        for i, it in enumerate(self.items):
            if it['to'] != self.slot(i):
                it['from'] = it['y']
                it['to'] = float(self.slot(i))
                it['t0'] = now
            k = min(1.0, (now - it['t0']) / self.GLIDE)
            it['y'] = it['from'] + (it['to'] - it['from']) * (1 - (1 - k) ** 3)
            moved = moved or k < 1
        self._fit(not moved)
        interval = 16 if self.busy(now) else 33
        if self.anim.interval() != interval:
            self.anim.setInterval(interval)
        self.update()

    def color(self, kind):
        return pop_color(kind)

    def paintEvent(self, e):
        p = painter(self)
        now = time.monotonic()
        for it in reversed(self.items):
            age = now - it['born']
            k = min(1.0, age / self.IN)
            ease = 1 - (1 - k) ** 3
            fade = min(1.0, max(0.0, (age - it['life']) / self.OUT))
            alpha = ease * (1 - fade * fade * (3 - 2 * fade))
            if alpha <= 0.003:
                continue
            p.setOpacity(alpha)
            dx = self.SLIDE * (1 - ease) + self.SLIDE * 0.6 * fade * fade
            self._card(p, QRectF(
                dx + 0.5, it['y'] + 0.5, self.W - 1, self.H - 1), it, age)
        p.setOpacity(1)

    def _card(self, p, r, it, age):
        paint_pop(p, r, it, age)


def pop_color(kind):
    return {
        'ready': QColor(th.GREEN),
        'harvest': QColor('#6FB7FF'),
        'raid': QColor('#FF5A5F'),
    }.get(kind, th.accent())


def paint_pop(p, r, it, age):
    col = pop_color(it['kind'])
    path = th.panel_bg(p, r, radius=min(th.hud_radius(), 10.0))
    p.save()
    p.setClipPath(path)
    if th.HUD['style'] == 'glass':
        th.glow(p, QPointF(r.x() + 28, r.y() + r.height() / 2), 42, col, 0.22)
    th.panel_edge(p, r, col, 'left')
    remain = max(0.0, 1 - age / it['life'])
    bar = QColor(col)
    bar.setAlphaF(0.55)
    p.fillRect(QRectF(r.x() + 3, r.bottom() - 2, (r.width() - 3) * remain, 2), bar)
    p.restore()
    th.panel_border(p, path)
    cx = r.x() + 28
    cy = r.y() + r.height() / 2
    rad = 13
    disc = QColor(col)
    disc.setAlphaF(0.16)
    p.setPen(Qt.NoPen)
    p.setBrush(disc)
    p.drawEllipse(QRectF(cx - rad, cy - rad, rad * 2, rad * 2))
    pen = QPen(col, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    kind = it['kind']
    if kind == 'ready':
        p.drawPolyline([
            QPointF(cx - 5.5, cy + 0.5),
            QPointF(cx - 1.5, cy + 4.5),
            QPointF(cx + 6, cy - 4.5),
        ])
    elif kind == 'soon':
        p.drawEllipse(QRectF(cx - 6.5, cy - 6.5, 13, 13))
        p.drawPolyline([
            QPointF(cx, cy - 3.5),
            QPointF(cx, cy),
            QPointF(cx + 3, cy + 2),
        ])
    elif kind == 'raid':
        shield = QPainterPath()
        shield.moveTo(cx, cy - 7)
        shield.lineTo(cx + 5.5, cy - 4.8)
        shield.lineTo(cx + 5.5, cy - 0.5)
        shield.cubicTo(cx + 5.5, cy + 3.4, cx + 3, cy + 5.8, cx, cy + 7.2)
        shield.cubicTo(cx - 3, cy + 5.8, cx - 5.5, cy + 3.4, cx - 5.5, cy - 0.5)
        shield.lineTo(cx - 5.5, cy - 4.8)
        shield.closeSubpath()
        p.drawPath(shield)
        p.drawLine(QPointF(cx, cy - 2.5), QPointF(cx, cy + 1))
        p.drawPoint(QPointF(cx, cy + 3.6))
    elif kind == 'harvest':
        p.drawArc(QRectF(cx - 6, cy - 6, 12, 12), 640, 4480)
        ang = math.radians(40)
        tip = QPointF(cx + 6 * math.cos(ang), cy - 6 * math.sin(ang))
        p.drawPolyline([
            QPointF(tip.x() - 4, tip.y() - 1),
            tip,
            QPointF(tip.x() + 0.5, tip.y() + 4),
        ])
    else:
        p.drawLine(QPointF(cx, cy - 1), QPointF(cx, cy + 5))
        p.drawPoint(QPointF(cx, cy - 5))
    left = r.x() + 52
    right = r.right() - 12
    f_meta = th.font(10.5, mono=True)
    meta_w = (QFontMetricsF(f_meta).horizontalAdvance(it['meta']) + 8
              if it['meta'] else 0)
    f_title = th.font(13.5, 'semibold')
    f_line = th.font(11.5)
    title = QFontMetricsF(f_title).elidedText(
        it['title'], Qt.ElideRight, (right - left) - meta_w)
    line = QFontMetricsF(f_line).elidedText(
        it['line'], Qt.ElideRight, right - left)
    draw_text(p, left, r.y() + 22, title, f_title, th.TEXT)
    if it['meta']:
        draw_text(p, right, r.y() + 22, it['meta'], f_meta, th.MUTE, right=True)
    draw_text(p, left, r.y() + 41, line, f_line, th.DIM)
