import time
from PySide6.QtCore import Qt, QRectF, QTimer, QEvent
from PySide6.QtGui import QColor, QPen, QPainterPath, QGuiApplication, QFontMetricsF
from PySide6.QtWidgets import QWidget
import lang
import theme as th
from cardview import Card
from config import SECTIONS
from overlays import pop_color
from timefmt import clock
from widgets import painter, draw_text

ALL_SECTIONS = {a: True for a, b in SECTIONS}


class LivePanel(QWidget):
    W = 440
    PAD = 14
    TOP = 44
    ROW = 40
    RGAP = 6
    CAP = 22
    DOCK = 8
    KEEP = 30
    RAID_PIN = 600

    def __init__(self, menu):
        B = menu
        super().__init__(B, Qt.Tool | Qt.FramelessWindowHint)
        self.menu = B
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle('RUNKIT Live')
        self.src = None
        self.card = None
        self.items = []
        self.side = 'right'
        self.fresh = QTimer(self)
        self.fresh.setInterval(250)
        self.fresh.timeout.connect(self._fresh_tick)
        B.installEventFilter(self)
        self.follow()

    def eventFilter(self, obj, ev):
        if obj is self.menu:
            B = ev.type()
            if B in (QEvent.Move, QEvent.Resize):
                self.follow()
                return False
            if B == QEvent.Show:
                self.follow()
                self.show()
                return False
            if B == QEvent.Hide:
                self.hide()
                return False
            if B == QEvent.WindowStateChange:
                self.setVisible(self.menu.isVisible() and not self.menu.isMinimized())
        return False

    def follow(self):
        B = self.menu.geometry()
        G = QGuiApplication.screenAt(B.center()) or QGuiApplication.primaryScreen()
        C = G.availableGeometry()
        D = B.x() + B.width() + self.DOCK
        F = B.x() - self.DOCK - self.W
        if D + self.W <= C.x() + C.width():
            E = D
            self.side = 'right'
        elif F >= C.x():
            E = F
            self.side = 'left'
        else:
            E = D
            self.side = 'right'
        self.setGeometry(int(E), B.y(), self.W, B.height())
        self.setWindowOpacity(self.menu.windowOpacity())

    def show_card(self, card):
        B = card
        self.src = B
        try:
            self.card = Card(
                B.k,
                W=self.W - 2 * self.PAD,
                show=ALL_SECTIONS,
                flat=B.flat,
                compact=False,
            )
        except Exception:
            self.card = B
        self.update()

    def restyle(self):
        if self.src is not None:
            self.show_card(self.src)

    def push(self, kind, title, line, seconds=8.0, meta=''):
        B = title
        C = time.monotonic()
        self.items = [item for item in self.items if item['title'] != B]
        self.items.insert(0, {
            'kind': kind,
            'title': B,
            'line': line,
            'meta': meta if meta else clock(time.time()),
            'born': C,
            'life': max(float(seconds), 1.0),
        })
        del self.items[self.KEEP:]
        if not self.fresh.isActive():
            self.fresh.start()
        self.update()

    def drop(self, title):
        self.items = [item for item in self.items if item['title'] != title]
        self.update()

    def carry(self, other):
        B = other
        if B is not None:
            self.items = list(B.items)
            if B.src is not None:
                self.show_card(B.src)
            if self.items:
                self.fresh.start()

    def _fresh_tick(self):
        B = time.monotonic()
        if not any((B - item['born']) < item['life'] for item in self.items):
            self.fresh.stop()
        self.update()

    def ordered(self, now):
        pinned = [
            it for it in self.items
            if it['kind'] == 'raid' and now - it['born'] < self.RAID_PIN
        ]
        rest = [it for it in self.items if it not in pinned]
        return pinned + rest

    def paintEvent(self, e):
        B = painter(self)
        E = self.width()
        F = self.height()
        P = QRectF(0.5, 0.5, E - 1, F - 1)
        I = QPainterPath()
        I.addRoundedRect(P, th.mr(6), th.mr(6))
        B.fillPath(I, QColor(th.WIN))
        B.save()
        B.setClipPath(I)
        if th.brand():
            th.siren_glow(B, QRectF(0, 0, E, F), 0.15)
        K = QRectF(0, 0, E, 3)
        B.fillRect(K, th.accent_brush(K))
        B.restore()
        B.setPen(QPen(QColor(th.LINE2), 1))
        B.setBrush(Qt.NoBrush)
        B.drawPath(I)
        D = self.PAD
        G = E - 2 * self.PAD
        draw_text(B, D, 24, 'Live', th.font(12, 'bold', ls=6, caps=True), th.TEXT)
        B.setPen(Qt.NoPen)
        B.setBrush(QColor(th.GREEN))
        B.drawEllipse(QRectF(E - self.PAD - 7, 7, 7, 7))
        L = time.monotonic()
        H = self.ordered(L)
        C = self.TOP
        if self.card is not None:
            Q = self.CAP + (self.ROW if H else 18)
            R = F - self.PAD - C - 12 - Q
            J = max(0.6, min(1.0, G / self.card.w, R / self.card.h))
            B.save()
            B.translate(D + (G - self.card.w * J) / 2, C)
            B.scale(J, J)
            self.card.paint(B)
            B.restore()
            C += self.card.h * J + 12
        else:
            C = self._hint(B, QRectF(D, C, G, 64), 'Hover a key or cargo in game: its card shows here.') + 14
        draw_text(B, D, C + 9, 'Alerts', th.font(10, 'semibold', ls=8, caps=True), th.MUTE)
        if H:
            M = len(H)
            N = max(1, int((F - self.PAD - C - self.CAP + self.RGAP) // (self.ROW + self.RGAP)))
            if M > N:
                draw_text(B, D + G, C + 9, f'+{M - N}', th.font(10, 'semibold', mono=True), th.MUTE, right=True)
        C += self.CAP
        if not H:
            draw_text(B, D, C + 6, 'Alerts show here.', th.font(11.5), th.DIM)
            return
        for O in H:
            if C + self.ROW > (F - self.PAD) + 1:
                return
            self._alert(B, QRectF(D, C, G, self.ROW), O, L - O['born'])
            C += self.ROW + self.RGAP
        return

    def _alert(self, p, r, it, age):
        A = it
        E = pop_color(A['kind'])
        F = age < A['life'] or (A['kind'] == 'raid' and age < self.RAID_PIN)
        B = QPainterPath()
        B.addRoundedRect(r, th.mr(5), th.mr(5))
        p.fillPath(B, QColor(th.TILE))
        p.save()
        p.setClipPath(B)
        if F:
            G = QColor(E)
            G.setAlphaF(0.16 if A['kind'] == 'raid' else 0.08)
            p.fillRect(r, G)
        p.fillRect(QRectF(r.x(), r.y(), 3, r.height()), E)
        p.restore()
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(B)
        p.setOpacity(1.0 if F else 0.72)
        H = th.font(12.5, 'semibold')
        I = th.font(11)
        J = th.font(10.5, mono=True)
        D = r.right() - 10
        C = r.x() + 13
        L = QFontMetricsF(J).horizontalAdvance(A['meta']) + 10 if A['meta'] else 0
        if A['meta']:
            draw_text(p, D, r.y() + 13, A['meta'], J, th.MUTE, right=True)
        M = QFontMetricsF(H).elidedText(lang.T(A['title']), Qt.ElideRight, D - C - L)
        N = QFontMetricsF(I).elidedText(lang.T(A['line']), Qt.ElideRight, D - C)
        draw_text(p, C, r.y() + 13, M, H, '#FF8A8E' if A['kind'] == 'raid' else th.TEXT)
        draw_text(p, C, r.y() + 29, N, I, th.DIM)
        p.setOpacity(1.0)

    def _hint(self, p, r, text):
        p.setPen(QPen(QColor(th.LINE2), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(6), th.mr(6))
        p.setFont(th.font(11.5))
        p.setPen(QColor(th.DIM))
        p.drawText(r.adjusted(12, 0, -12, 0), Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap, lang.T(text))
        return r.bottom()
