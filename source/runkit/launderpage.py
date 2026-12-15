import math
import os
import re
import subprocess
import time
from PySide6.QtCore import QPointF, Qt, QRectF, Signal
from PySide6.QtGui import QColor, QPen, QPainterPath, QFontMetricsF, QLinearGradient
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QStackedWidget, QInputDialog, QMenu, QPushButton
import theme as th
import launder as L
from summarybar import Summary
from widgets import painter, draw_text, SubTabs, label, GroupBox, CheckRow, Row, button, confirm, Segmented, explain

TIER_TEXT = {'uncommon': 'UNCOMMON', 'epic': 'EPIC', 'legendary': 'LEGENDARY'}
AMBER = '#F2A93B'


def day_clock(at, now=None):
    return L.when(at, now)


def parse_span(text):
    s = str(text).lower().replace(' ', '')
    parts = re.findall(r'(\d+(?:\.\d+)?)([dhm])', s)
    if not parts or ''.join(a + b for a, b in parts) != s:
        return None
    return sum(float(a) * {'d': 86400, 'h': 3600, 'm': 60}[b] for a, b in parts)


def nice_step(top):
    target = max(1.0, top / 4.5)
    base = 10 ** math.floor(math.log10(target))
    for step in (1, 2, 2.5, 5, 10):
        if step * base >= target:
            return step * base
    return 10 * base


def mismatch(desk, v):
    measured = v.get('measured')
    if not measured:
        return None
    extra = desk.extra(desk.vip_on(measured['at']))
    if abs(measured['upgrades'] - extra) <= 0.03:
        return None
    return measured['upgrades'], extra


class DeskGraph(QWidget):
    empty_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.v = None
        self.pts, self.steps = [], []
        self.dots = []
        self.hover = False
        self.setMinimumSize(300, 250)
        self.setMouseTracking(True)

    def set_view(self, v, pts, steps):
        self.v, self.pts, self.steps = v, pts, steps
        self.setCursor(Qt.PointingHandCursor if v and v['amount'] <= 0 else Qt.ArrowCursor)
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mouseMoveEvent(self, e):
        pos = e.position()
        tip = next((tip for pt, tip in self.dots if (pt - pos).manhattanLength() < 12), '')
        if tip != self.toolTip():
            self.setToolTip(tip)
            return None
        return None

    def mousePressEvent(self, e):
        if self.v and self.v['amount'] <= 0 and e.button() == Qt.LeftButton:
            self.empty_clicked.emit()
            return None
        return None

    def paintEvent(self, e):
        p = painter(self)
        height = self.height()
        width = self.width()
        H = th.page_color('launder')
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), th.mr(4), th.mr(4))
        B = self.v
        E = 14
        draw_text(p, E, 21, 'Dirty cash on the desk', th.font(13.5, 'semibold'), th.TEXT)
        self.dots = []
        if B is None:
            return None
        F = time.time()
        T = B.get('read_at')
        if T and F - T < 43200:
            Z = int((F - T) // 60)
            if Z < 1:
                rel = 'just now'
            elif Z < 60:
                rel = f'{Z} min ago'
            else:
                rel = L.when(T, F)
            o = 'read at the desk ' + rel
            draw_text(p, width - E, 21, o, th.font(11), H, right=True)
        elif B['amount'] > 0:
            draw_text(p, width - E, 21, 'estimate · open the desk to check', th.font(11), th.MUTE, right=True)
        if B['amount'] <= 0:
            C = QRectF(E, 40, width - 2 * E, height - 40 - E)
            p.setPen(QPen(th.col(H, 0.6) if self.hover else QColor(th.LINE2), 1, Qt.DashLine))
            p.setBrush(th.col(H, 0.05) if self.hover else Qt.NoBrush)
            p.drawRoundedRect(C.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(4), th.mr(4))
            I = C.center()
            p.setFont(th.font(15, 'semibold'))
            p.setPen(QColor(th.TEXT if self.hover else th.DIM))
            p.drawText(QRectF(C.x(), I.y() - 40, C.width(), 24), Qt.AlignCenter, 'Desk is empty')
            p.setFont(th.font(11.5))
            p.setPen(QColor(th.MUTE))
            if B.get('done_at'):
                p.drawText(QRectF(C.x(), I.y() - 14, C.width(), 20), Qt.AlignCenter, f'Ran out at {day_clock(B["done_at"])}')
            p.drawText(QRectF(C.x(), I.y() + 8, C.width(), 20), Qt.AlignCenter, 'Put cash on it in game and open the desk: RUNKIT reads it')
            p.setPen(QColor(H) if self.hover else QColor(th.DIM))
            p.drawText(QRectF(C.x(), I.y() + 30, C.width(), 20), Qt.AlignCenter, 'or click here to type it in')
            return None
        if B.get('paused'):
            C = QRectF(E, 40, width - 2 * E, height - 40 - E)
            p.setPen(QPen(th.col(AMBER, 0.55), 1, Qt.DashLine))
            p.setBrush(th.col(AMBER, 0.05))
            p.drawRoundedRect(C.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(4), th.mr(4))
            I = C.center()
            p.setFont(th.font(15, 'semibold'))
            p.setPen(QColor(AMBER))
            p.drawText(QRectF(C.x(), I.y() - 44, C.width(), 24), Qt.AlignCenter, 'Laundering is paused')
            p.setFont(th.font(11.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(C.x(), I.y() - 16, C.width(), 20), Qt.AlignCenter, f'{L.short_money(B["amount"])} is sitting on the desk and not going down (since {day_clock(B["at"])})')
            p.drawText(QRectF(C.x(), I.y() + 6, C.width(), 20), Qt.AlignCenter, "Press Start Laundering on the desk's Laundering tab in game")
            p.setPen(QColor(th.MUTE))
            p.drawText(QRectF(C.x(), I.y() + 28, C.width(), 20), Qt.AlignCenter, 'RUNKIT starts the timer again when it sees the number drop')
            return None
        O = th.font(10, mono=True)
        J, Q, U, G = (E + 46, width - E - 8, 48, height - 64)
        R = max(1.0, self.pts[-1][0]) if self.pts else 1.0
        b = B['amount'] * 1.15

        def K(t):
            return J + (Q - J) * t / R

        def S(a):
            return G - (G - U) * a / b

        a = nice_step(b)
        V = 1
        while V * a < b * 0.97:
            c = S(V * a)
            p.setPen(QPen(QColor(th.LINE), 1))
            p.drawLine(QPointF(J, c), QPointF(Q, c))
            draw_text(p, J - 8, c, L.short_money(V * a), O, th.MUTE, right=True)
            V += 1
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.drawLine(QPointF(J, G), QPointF(Q, G))
        draw_text(p, J - 8, G, '$0', O, th.MUTE, right=True)
        d = QPainterPath(QPointF(K(self.pts[0][0]), S(self.pts[0][1])))
        for P, W in self.pts[1:]:
            d.lineTo(QPointF(K(P), S(W)))
        X = QPainterPath(d)
        X.lineTo(QPointF(K(self.pts[-1][0]), G))
        X.lineTo(QPointF(K(self.pts[0][0]), G))
        X.closeSubpath()
        f = QLinearGradient(0, U, 0, G)
        f.setColorAt(0, th.col(H, 0.28))
        f.setColorAt(1, th.col(H, 0.02))
        p.fillPath(X, f)
        p.setPen(QPen(QColor(H), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(d)
        for P, W, pp in self.steps:
            dot = QPointF(K(P), S(W))
            p.setPen(QPen(QColor(th.TILE), 1.5))
            p.setBrush(QColor(H))
            p.drawEllipse(dot, 3.2, 3.2)
            self.dots.append((dot, f'<qt>{day_clock(F + P, F)}: {L.short_money(W)} left.<br>Slower from here: +{round(pp * 100)}% speed.</qt>'))
        g = B.get('vip_until')
        if B['vip'] and g and F < g < F + R:
            h = K(g - F)
            p.setPen(QPen(QColor(th.DIM), 1, Qt.DashLine))
            p.drawLine(QPointF(h, U), QPointF(h, G))
            draw_text(p, h + 4, U + 6, 'VIP ends', th.font(10), th.DIM)
        j, k = K(0), S(B['amount'])
        p.setPen(QPen(QColor(th.TILE), 2))
        p.setBrush(QColor(H))
        p.drawEllipse(QPointF(j, k), 4.5, 4.5)
        draw_text(p, j + 9, k - 12, L.short_money(B['amount']), th.font(12, 'semibold', mono=True), th.TEXT)
        draw_text(p, J, G + 12, 'now', O, th.DIM)
        draw_text(p, Q, G + 12, day_clock(F + R, F), O, th.DIM, right=True)
        if R > 10800:
            l = day_clock(F + R / 2, F)
            draw_text(p, (J + Q) / 2 - QFontMetricsF(O).horizontalAdvance(l) / 2, G + 12, l, O, th.MUTE)
        n = height - 14
        m = height - 32
        if self.steps:
            P = self.steps[0][0]
            q = L.pile_bonus(B['amount'])[1]
            draw_text(p, E, m, f"Slows down {day_clock(F + P, F)}, once it's under {L.short_money(q)}", th.font(11.5), th.DIM)
        else:
            draw_text(p, E, m, "Same speed until it's empty", th.font(11.5), th.DIM)
        Y = B.get('next_pile')
        if B['amount'] >= B['cap'] - 1:
            draw_text(p, E, n, 'Desk is full', th.font(11.5), th.GREEN)
            return None
        if Y and Y[0] <= B['cap']:
            r = round((Y[1] - B['pile']) * 100)
            draw_text(p, E, n, f'Tip: put {L.short_money(Y[0] - B["amount"])} more on and it goes +{r}% faster', th.font(11.5), H)
            return None
        return None


class DeskHero(QWidget):
    def __init__(self):
        super().__init__()
        self.v = None
        self.setFixedHeight(150)
        self.setMouseTracking(True)

    def set_view(self, v, now):
        self.v, self.now = v, now
        tips = []
        if v['amount'] > 0 and v.get('paused'):
            tips.append('The desk is not laundering (stopped in game, or over the laundering limit), so the timer waits.<br>Press Start Laundering on its Laundering tab: RUNKIT sees it start again.')
        if v['amount'] > 0 and v['empty_at']:
            tips.append(f'Empty at {time.strftime("%I:%M:%S %p", time.localtime(v["empty_at"])).lstrip("0")}')
        if v['amount'] > 0:
            tips.append(f'Pays {L.money(v["tick"])} every 30 s at this speed')
        self.setToolTip('<qt>' + '<br>'.join(tips) + '</qt>' if tips else '')
        self.update()

    def cols(self):
        N = 'ON THE DESK'
        I = 'SPEED'
        D = 'TIME LEFT'
        A = self.v
        E = self.now
        O = th.page_color('launder')
        F = A['rate_h'] if A['amount'] > 0 else L.per_period(0, A['extra'], A['cable']) * 3600 / L.PERIOD
        G = f'+{round((A["bonus"] if A["amount"] > 0 else A["extra"]) * 100)}%'
        if A['amount'] > 0:
            if A.get('paused'):
                B = (D, 'PAUSED', AMBER, f'not laundering since {day_clock(A["paused"], E)}', th.DIM)
            elif A['empty_at']:
                B = (D, L.fmt_clock(A['left']), O, f'done at {day_clock(A["empty_at"], E)}', th.DIM)
            else:
                B = (D, 'never', th.RED, 'check the upgrades', th.RED)
            K = A['loaded'] if A['loaded'] > A['amount'] else None
            M = (N, L.money(A['amount']), th.TEXT, f'of {L.short_money(K)} put on' if K else 'dirty cash', th.DIM)
            H = (I, f'{L.money(F / 60)}/min', th.TEXT, f'{L.short_money(F)}/h  ·  {G}', th.DIM)
            if A.get('paused'):
                P = A.get('run_h', 0.0)
                H = (I, 'paused', AMBER, f'{L.short_money(P / 60)}/min when it runs  ·  {G}', th.DIM)
        else:
            C = A.get('done_at')
            B = (D, 'done' if C else '-', th.GREEN if C else th.MUTE, f'ran out at {day_clock(C, E)}' if C else 'nothing on the desk', th.DIM)
            M = (N, '$0', th.MUTE, 'put cash on it in game', th.DIM)
            H = (I, 'stopped', th.MUTE, f'{L.short_money(F / 60)}/min when it runs  ·  {G}', th.DIM)
        return [B, M, H]

    def paintEvent(self, e):
        f = 'next_tick'
        d = 'laundered'
        p = painter(self)
        g = self.height()
        M = self.width()
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, M - 1, g - 1), th.mr(4), th.mr(4))
        B = self.v
        if B is None:
            return None
        T = th.page_color('launder')
        D = 18
        h = [0.34, 0.33, 0.33]
        F = D
        U = th.font(11.5)
        j = th.font(26, 'semibold', mono=True)
        i = th.font(10.5, 'semibold')
        V = M - 2 * D
        for W, (k, X, l, m, n) in enumerate(self.cols()):
            P = V * h[W]
            if W:
                p.fillRect(QRectF(F - 14, 16, 1, 74), QColor(th.LINE))
            draw_text(p, F, 24, k, i, th.MUTE)
            G = j
            while QFontMetricsF(G).horizontalAdvance(X) > P - 18 and G.pointSizeF() > 14:
                G = th.font(G.pointSizeF() - 1, 'semibold', mono=True)
            draw_text(p, F, 56, X, G, l)
            draw_text(p, F, 84, QFontMetricsF(U).elidedText(m, Qt.ElideRight, P - 16), U, n)
            F += P
        Z = max(B['loaded'], B['laundered'] + B['amount'])
        Y = B['laundered']
        H = QRectF(D, 106, V, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(th.LINE))
        p.drawRoundedRect(H, 3, 3)
        N = 132
        C = th.font(11.5)
        O = th.font(11.5, 'semibold', mono=True)
        if Z > 0:
            Q = max(0.0, min(1.0, Y / Z))
            R = B['amount'] <= 0
            if Q > 0:
                p.setBrush(QColor(th.GREEN if R else T))
                p.drawRoundedRect(QRectF(H.x(), H.y(), max(6.0, H.width() * Q), H.height()), 3, 3)
            a = [
                (L.money(Y), O, th.TEXT),
                (f'  laundered  ({round(Q * 100)}%)', C, th.DIM),
            ]
            if B['tax']:
                a += [
                    ('   ·   ', C, th.MUTE),
                    (L.money(B['bank']), O, th.GREEN),
                    ('  to your bank', C, th.DIM),
                ]
            I = D
            for J, K, S in a:
                draw_text(p, I, N, J, K, S)
                I += QFontMetricsF(K).horizontalAdvance(J)
            if not R and B.get('paused'):
                b = 'paused in game: timer stopped'
                draw_text(p, M - D - QFontMetricsF(C).horizontalAdvance(b), N, b, C, AMBER)
                return None
            if R or B.get(f) is None:
                return None
            c = [
                ('next ', C, th.DIM),
                (L.money(B['tick']), O, T),
                ('  in  ', C, th.DIM),
                (L.fmt_clock(B[f]), O, th.TEXT),
            ]
            I = (M - D) - sum(QFontMetricsF(K).horizontalAdvance(J) for J, K, S in c)
            for J, K, S in c:
                draw_text(p, I, N, J, K, S)
                I += QFontMetricsF(K).horizontalAdvance(J)
            return None
        draw_text(p, D, N, 'Put dirty cash on the desk in game and open it: RUNKIT reads it.', C, th.DIM)
        return None


class SpeedCard(QWidget):
    open_upgrades = Signal()

    def __init__(self):
        super().__init__()
        self.head, self.head_col = '', th.TEXT
        self.rows = []
        self.total = None
        self.link, self.link_col = 'Change upgrades  ›', None
        self.link_rect = QRectF()
        self.hot = False
        self.setFixedWidth(236)
        self.setMouseTracking(True)

    def set_view(self, desk, v, now):
        H = 'none'
        B = desk
        D = th.page_color('launder')
        F = v['amount'] > 0
        E = sum(1 for c in v['counters'] if c)
        I = B.counters_bonus()
        C = [
            ('Base', f'{L.short_money(L.BASE * 3600 / L.PERIOD)}/h', th.DIM),
            (
                'Banknote Counters' + (f' ({E})' if E else ''),
                f'+{round(I * 100)}%' if E else H,
                D if E else th.MUTE,
            ),
        ]
        if B.vip_on(now):
            C.append(('VIP', f'+{round(L.VIP * 100)}%', D))
        if B.d['extra']:
            C.append(('Clan / district', f'{B.d["extra"]:+d}%', D))
        if F:
            C.append(('Big pile', f'+{round(v["pile"] * 100)}%' if v['pile'] else H, D if v['pile'] else th.MUTE))
        if B.d['cable']:
            C.append(('Broken cable', 'half speed', th.RED))
        self.rows = C
        self.total = f'+{round((v["bonus"] if F else v["extra"]) * 100)}%'
        self.head = self.total
        self.head_col = D
        G = mismatch(B, v)
        self.link = "Upgrades don't match the desk  ›" if G else 'Change upgrades  ›'
        self.link_col = AMBER if G else None
        self.setFixedHeight(int(46 + 21 * len(C) + 30))
        self.update()

    def leaveEvent(self, e):
        self.hot = False
        self.update()

    def mouseMoveEvent(self, e):
        B = self.link_rect.contains(e.position())
        if B != self.hot:
            self.hot = B
            self.setCursor(Qt.PointingHandCursor if B else Qt.ArrowCursor)
            self.update()
            return None
        return None

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.link_rect.contains(e.position()):
            self.open_upgrades.emit()
            return None
        return None

    def paintEvent(self, e):
        p = painter(self)
        D = self.width()
        E = self.height()
        I = th.page_color('launder')
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, D - 1, E - 1), th.mr(4), th.mr(4))
        C = 14
        draw_text(p, C, 21, 'Speed boosts', th.font(13.5, 'semibold'), th.TEXT)
        draw_text(p, D - C, 21, self.head, th.font(14, 'semibold', mono=True), self.head_col, right=True)
        p.fillRect(QRectF(C, 36, D - 2 * C, 1), QColor(th.LINE))
        F = 52
        J = th.font(12)
        K = th.font(11.5, mono=True)
        for L_, M_, G_ in self.rows:
            draw_text(p, C, F, L_, J, th.DIM)
            draw_text(p, D - C, F, M_, K, G_, right=True)
            F += 21
        H = th.font(11.5)
        N = QFontMetricsF(H).horizontalAdvance(self.link)
        self.link_rect = QRectF(C - 4, E - 30, N + 8, 22)
        G = self.link_col if self.link_col else I
        if self.hot or self.link_col:
            draw_text(p, C, E - 19, self.link, H, G)
            return None
        draw_text(p, C, E - 19, self.link, H, th.DIM)
        return None


class CounterSlots(QWidget):
    clicked = Signal(int, object)

    def __init__(self):
        super().__init__()
        self.counters = []
        self.rects = []
        self.hot = -1
        self.setFixedHeight(58)
        self.setMouseTracking(True)

    def set_counters(self, counters):
        self.counters = list(counters)
        self.update()

    def leaveEvent(self, e):
        self.hot = -1
        self.update()

    def mouseMoveEvent(self, e):
        B = next((i for i, r in enumerate(self.rects) if r.contains(e.position())), -1)
        if B != self.hot:
            self.hot = B
            self.update()
        self.setCursor(Qt.PointingHandCursor if B >= 0 else Qt.ArrowCursor)
        if B >= 0:
            C = self.counters[B]
            if C:
                D = f'{C.capitalize()} Banknote Counter: +{round(L.COUNTERS[C][1] * 100)}% speed'
            else:
                D = 'Empty slot'
            self.setToolTip(f'<qt>{D}. Click to change it.</qt>')
            return None
        return None

    def mousePressEvent(self, e):
        B = next((i for i, r in enumerate(self.rects) if r.contains(e.position())), -1)
        if B >= 0 and e.button() in (Qt.LeftButton, Qt.RightButton):
            self.clicked.emit(B, e.globalPosition().toPoint())
            return None
        return None

    def paintEvent(self, e):
        p = painter(self)
        H = max(1, len(self.counters))
        I = 8
        J = min(86.0, (self.width() - I * (H - 1)) / H)
        N = self.height() - 1
        self.rects = []
        K = th.page_color('launder')
        for M, F in enumerate(self.counters):
            B = QRectF(0.5 + M * (J + I), 0.5, J - 1, N - 1)
            self.rects.append(B)
            E = M == self.hot
            if F:
                G = th.RARITY[F][0]
                p.setPen(QPen(th.col(G, 0.9 if E else 0.6), 1))
                p.setBrush(th.col(G, 0.2 if E else 0.12))
                p.drawRoundedRect(B, th.mr(3), th.mr(3))
                p.setFont(th.font(8.5, 'semibold', ls=4))
                p.setPen(QColor(G))
                p.drawText(QRectF(B.x(), B.y() + 8, B.width(), 13), Qt.AlignCenter, TIER_TEXT[F])
                p.setFont(th.font(16, 'semibold', mono=True))
                p.setPen(QColor(th.TEXT))
                p.drawText(QRectF(B.x(), B.y() + 24, B.width(), 24), Qt.AlignCenter, f'+{round(L.COUNTERS[F][1] * 100)}%')
                continue
            p.setPen(QPen(th.col(K, 0.6) if E else QColor(th.LINE2), 1, Qt.DashLine))
            p.setBrush(QColor(th.HOVER) if E else Qt.NoBrush)
            p.drawRoundedRect(B, th.mr(3), th.mr(3))
            C = B.center()
            p.setPen(QPen(QColor(K if E else th.MUTE), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(C.x() - 5, C.y() - 6), QPointF(C.x() + 5, C.y() - 6))
            p.drawLine(QPointF(C.x(), C.y() - 11), QPointF(C.x(), C.y() - 1))
            p.setFont(th.font(10))
            p.setPen(QColor(th.DIM if E else th.MUTE))
            p.drawText(QRectF(B.x(), C.y() + 3, B.width(), 16), Qt.AlignCenter, 'empty')


def small_button(text, cb):
    b = QPushButton(text)
    b.setFont(th.font(11.5))
    b.setFixedHeight(24)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.NoFocus)
    b.clicked.connect(cb)
    return b


def columns(page):
    A = QHBoxLayout()
    A.setSpacing(14)
    C = QVBoxLayout()
    B = QVBoxLayout()
    B.setSpacing(12)
    C.setSpacing(12)
    A.addLayout(B, 1)
    A.addLayout(C, 1)
    page.addLayout(A, 1)
    return B, C


class LaunderPage(QWidget):
    def __init__(self, ctx=None):
        """Desk"""
        super().__init__()
        self.ctx = ctx
        self.subtabs = SubTabs(['Desk', 'Upgrades', 'Settings'])
        self.stack = QStackedWidget()
        B = QVBoxLayout(self)
        B.setContentsMargins(0, 0, 0, 0)
        B.addWidget(self.stack)
        self.subtabs.changed.connect(self.stack.setCurrentIndex)
        self.stack.addWidget(self.build_desk())
        self.stack.addWidget(self.build_upgrades())
        self.stack.addWidget(self.build_setup())

    def go_tab(self, i):
        self.subtabs.set_index(i)
        self.stack.setCurrentIndex(i)

    def build_desk(self):
        L_ = "It's empty"
        K = 'Type what it shows…'
        J = 'I put cash on…'
        G = QWidget()
        C = QVBoxLayout(G)
        C.setContentsMargins(16, 14, 16, 16)
        C.setSpacing(12)
        self.hero = DeskHero()
        C.addWidget(self.hero)
        E = QHBoxLayout()
        E.setSpacing(12)
        self.graph = DeskGraph()
        self.graph.setMinimumSize(300, 200)
        self.graph.empty_clicked.connect(self.set_amount)
        E.addWidget(self.graph, 1)
        F = QVBoxLayout()
        F.setSpacing(12)
        self.speed = SpeedCard()
        self.speed.open_upgrades.connect(lambda: self.go_tab(1))
        F.addWidget(self.speed)
        F.addStretch(1)
        E.addLayout(F, 0)
        C.addLayout(E, 1)
        B = QHBoxLayout()
        B.setSpacing(8)
        H = label('Not at the desk?', 11.5, th.DIM)
        H.setToolTip('<qt>RUNKIT reads the desk by itself when you open it in game. Use these when you put cash on or took some off somewhere it could not see.</qt>')
        B.addWidget(H)
        B.addStretch(1)
        for M, I, N in (
            (J, self.add_cash, explain(J, 'Adds the dirty cash you just put on the desk to its total.', "Only needed when RUNKIT couldn't see it: it reads the desk by itself when you open it in game.")),
            (K, self.set_amount, explain(K, 'Sets the desk to the exact number it shows in game (Storage tab).', "Use it if RUNKIT's number looks wrong.")),
            (L_, self.empty, explain(L_, 'Sets the desk to $0 and stops its timer.', "Use it after you took the cash off, or when the laundering finished while RUNKIT wasn't running.")),
        ):
            D = small_button(M, I)
            D.setFixedHeight(28)
            D.setMinimumWidth(118)
            D.setToolTip(N)
            B.addWidget(D)
            if I == self.empty:
                self.empty_btn = D
        self.pause_btn = small_button("It's paused", self.toggle_pause)
        self.pause_btn.setFixedHeight(28)
        self.pause_btn.setMinimumWidth(118)
        B.insertWidget(B.count() - 1, self.pause_btn)
        C.addLayout(B)
        return G

    def build_upgrades(self):
        H = 'Fix it'
        G = QWidget()
        D = QVBoxLayout(G)
        D.setContentsMargins(16, 14, 16, 16)
        D.setSpacing(12)
        self.up_summary = Summary()
        D.addWidget(self.up_summary)
        E, F = columns(D)
        B = GroupBox('Home', 8)
        self.home_seg = Segmented([L.HOMES[k][0] for k in L.HOME_ORDER])
        self.home_seg.changed.connect(self.home_changed)
        B.add(Row('Your home', self.home_seg))
        self.home_label = B.add(label('', 11.5, th.MUTE))
        E.addWidget(B)
        B = GroupBox('Banknote Counters', 8, tip='<qt>The counters on your desk in game. Uncommon +15%, Epic +20%, Legendary +30% speed.</qt>')
        self.slots = CounterSlots()
        self.slots.clicked.connect(self.counter_clicked)
        B.add(self.slots)
        self.slots_hint = B.add(label('Click a slot to pick what is in it', 11.5, th.MUTE))
        C = QHBoxLayout()
        C.setContentsMargins(0, 0, 0, 0)
        C.setSpacing(6)
        self.measured = label('', 11.5, th.MUTE, wrap=True)
        C.addWidget(self.measured, 1)
        self.match_btn = small_button(H, self.match)
        self.match_btn.setToolTip(explain(H, 'RUNKIT timed your desk between two readings, and it runs faster or slower than your upgrades say.', 'This sets your Banknote Counters (and VIP) to match what the desk really does, so the timer is right.'))
        C.addWidget(self.match_btn, 0, Qt.AlignTop)
        self.measured_row = QWidget()
        self.measured_row.setLayout(C)
        self.measured_row.setVisible(False)
        B.add(self.measured_row)
        E.addWidget(B)
        E.addStretch(1)
        B = GroupBox('VIP', 8)
        self.vip = B.add(CheckRow(f'I have VIP   +{round(L.VIP * 100)}%', False))
        self.vip.toggled.connect(lambda val: self.flag('vip', val))
        self.vip_end = small_button('Set…', self.vip_ends)
        self.vip_end.setToolTip('When your VIP runs out, so the timer slows down then')
        self.vip_row = B.add(Row('Runs out', self.vip_end))
        F.addWidget(B)
        B = GroupBox('Other', 8, tip='<qt>Clan or district bonus: extra laundering speed, if you have any. A broken cable on the desk halves the speed. The settlement tax takes 5% of what reaches your bank.</qt>')
        self.extra_btn = small_button('+0%', self.set_extra)
        B.add(Row('Clan / district bonus', self.extra_btn))
        self.cable = B.add(CheckRow('Broken cable   half speed', False))
        self.cable.toggled.connect(lambda val: self.flag('cable', val))
        self.tax = B.add(CheckRow('Settlement tax   5% off', False))
        self.tax.toggled.connect(lambda val: self.flag('tax', val))
        F.addWidget(B)
        F.addStretch(1)
        return G

    def build_setup(self):
        snaps = 'launder_snaps'
        pop_aim = 'launder_pop_aim'
        read = 'launder_read'
        G = QWidget()
        H = QVBoxLayout(G)
        H.setContentsMargins(16, 14, 16, 16)
        F, I = columns(H)
        E = self.ctx.cfg
        A = GroupBox('Alerts', tip='Pop-ups show in the top right of the game, with the timer sound from Audio. Tabbed out? You get a Windows notification instead (Grow Timers setting).')
        for key, text, default in (
            ('launder_alert_done', 'When the desk is done', True),
            ('launder_alert_soon', '30 min before it is done', False),
        ):
            C = A.add(CheckRow(text, E.get(key, default)))
            C.toggled.connect(lambda val, key=key: self.ctx.set(key, val))
        A.add(button('Sound and volume', lambda: self.window().open_audio() if hasattr(self.window(), 'open_audio') else None))
        F.addWidget(A)
        A = GroupBox('Reading the desk', tip="<qt>Open the desk in game on the Storage tab: RUNKIT reads the number off the screen with Windows' own text reader, about once a second, and keeps the timer right. It only counts a number it read the same twice. Nothing touches the game. Pictures it could not read stay on this PC (samples\\desk, 40 at most).</qt>")
        C = A.add(CheckRow('Read the number when I open the desk', E.get(read, True)))
        C.toggled.connect(lambda val: self.ctx.set(read, val))
        C = A.add(CheckRow('Pop when cash goes on or comes off', E.get(pop_aim, True)))
        C.toggled.connect(lambda val: self.ctx.set(pop_aim, val))
        C = A.add(CheckRow("Save a picture when it can't read it", E.get(snaps, True)))
        C.toggled.connect(lambda val: self.ctx.set(snaps, val))
        self.read_label = label('not yet', 11, th.DIM, mono=True)
        A.add(Row('Last read', self.read_label))
        A.add(button('Open the pictures folder', self.open_snaps))
        F.addWidget(A)
        F.addStretch(1)
        A = GroupBox('How laundering works', 8, tip='Numbers from the ROB RUN wiki, 17 Nov 2026 update.')
        A.add(label('The desk turns dirty cash into Credits in your bank: $450 every 30 seconds, even while you are offline. Upgrades and a big pile make it faster.', 11.5, th.DIM, wrap=True))
        A.add(label('BIG-PILE BONUS', 10, th.MUTE, 'semibold', ls=8))
        D = QGridLayout()
        D.setContentsMargins(0, 0, 0, 0)
        D.setHorizontalSpacing(10)
        D.setVerticalSpacing(3)
        K = (len(L.PILE) + 1) // 2
        for M, (W, X) in enumerate(sorted(L.PILE)):
            N = M % K
            O = (M // K) * 2
            D.addWidget(label(f'{L.short_money(W)}+', 11.5, th.DIM, mono=True), N, O)
            D.addWidget(label(f'+{round(X * 100)}%', 11.5, th.page_color('launder'), mono=True), N, O + 1)
        P = QWidget()
        P.setLayout(D)
        A.add(P)
        A.add(label('HOMES', 10, th.MUTE, 'semibold', ls=8))
        for Y in L.HOME_ORDER:
            Z, Q, a = L.HOMES[Y]
            A.add(Row(Z, label(f'{Q} slot{"s" if Q > 1 else ""} · holds {L.short_money(a)}', 11.5, th.DIM, mono=True)))
        I.addWidget(A)
        I.addStretch(1)
        return G

    @property
    def desk(self):
        return getattr(self.ctx, 'desk', None)

    def changed(self):
        B = self.desk
        if B is not None:
            B.save()
        self.refresh()

    def refresh(self):
        M = 'slots'
        K = "It's running"
        D = self.desk
        if D is None:
            return None
        C = time.time()
        B = D.view(C)
        N, O = D.curve(C)
        self.graph.set_view(B, N, O)
        self.speed.set_view(D, B, C)
        self.empty_btn.setEnabled(B['amount'] > 0)
        self.pause_btn.setEnabled(B['amount'] > 0)
        self.pause_btn.setText(K if B.get('paused') else "It's paused")
        self.pause_btn.setToolTip(explain(K, 'Laundering runs again in game: RUNKIT starts the timer again.', 'RUNKIT also sees this by itself when the desk number goes down again.') if B.get('paused') else explain("It's paused", 'Laundering is stopped in game (Stop Laundering, or the limit was hit): RUNKIT holds the timer until it runs again.', 'RUNKIT also sees this by itself when the desk number stops going down.'))
        self.hero.set_view(B, C)
        self.home_seg.setIndex(L.HOME_ORDER.index(B['home']))
        self.home_label.setText(f'{B[M]} counter slot{"s" if B[M] > 1 else ""}  ·  holds up to {L.short_money(B["cap"])}')
        self.slots.set_counters(B['counters'])
        self.vip.setChecked(B['vip'])
        self.vip_row.setVisible(B['vip'])
        F = B.get('vip_until')
        self.vip_end.setText(day_clock(F, C) if F and F > C else 'Set…')
        self.cable.setChecked(B['cable'])
        self.tax.setChecked(B['tax'])
        self.extra_btn.setText(f'{B["extra_pct"]:+d}%')
        G = B.get('measured')
        E = mismatch(D, B)
        if G:
            if E:
                self.measured.setText(f'The desk really goes +{round(E[0] * 100)}%, these add +{round(E[1] * 100)}%')
            else:
                self.measured.setText(f'Checked at the desk: +{round(G["upgrades"] * 100)}%  ·  right')
            self.measured.setStyleSheet(f'color: {AMBER if E else th.GREEN}; background: transparent;')
            self.measured.setToolTip('<qt>RUNKIT timed the desk between two readings: this is what your counters, VIP and clan add together, without the big-pile bonus.</qt>')
            self.match_btn.setVisible(bool(E))
            self.measured_row.setVisible(True)
        else:
            self.measured_row.setVisible(False)
        self.set_up_summary(D, B, G, E)
        J = getattr(self.ctx, 'desk_watch', None)
        H = B.get('read_at')
        if J is not None and not J.reading():
            self.read_label.setText('reader is off')
            return None
        if H:
            I = int((C - H) // 60)
            if I < 1:
                ago = 'just now'
            elif I < 60:
                ago = f'{I} min ago'
            else:
                ago = L.when(H, C)
            self.read_label.setText(f'{L.short_money(D.d.get("read_value", 0))}  ·  ' + ago)
            return None
        return None

    def set_summary(self, v, now):
        A = th.font(15, 'semibold')
        B = th.font(15, 'semibold', mono=True)
        F = th.page_color('launder')
        if v['amount'] > 0:
            C = [
                (L.short_money(v['amount']), B, th.TEXT),
                ('  dirty cash', th.font(11), th.MUTE),
            ]
            if v['empty_at']:
                D = [
                    (day_clock(v['empty_at'], now), A, th.TEXT),
                    ('  in ', A, th.DIM),
                    (L.fmt_span(v['left']), B, F),
                ]
            elif v.get('paused'):
                D = [('paused', A, AMBER)]
            else:
                D = [('never', A, th.RED)]
        else:
            C = [('empty', A, th.MUTE)]
            D = [('-', A, th.MUTE)]
        G = [
            (L.short_money(v['bank']), B, th.GREEN if v['bank'] else th.MUTE),
        ]
        H = [
            ('On the desk', C),
            ('Done at', D),
            ('Sent to your bank', G),
        ]
        I = {
            1: 'When the desk will be empty: everything on it laundered.',
            2: 'Laundered since the desk was last empty' + (', after the 5% settlement tax.' if v['tax'] else '.'),
        }
        self.summary.set_cells(H, None, [0.3, 0.42, 0.28], I)

    def set_up_summary(self, d, v, mz, bad):
        A = th.font(15, 'semibold', mono=True)
        E = th.font(15, 'semibold')
        F = th.page_color('launder')
        C = d.extra(d.vip_on(time.time()))
        G = L.per_period(0, C, d.d['cable']) * 3600 / L.PERIOD
        if not mz:
            B = [('not yet', E, th.MUTE)]
        elif bad:
            B = [
                (f'+{round(bad[0] * 100)}%', A, AMBER),
                ('  different', th.font(11), AMBER),
            ]
        else:
            B = [
                (f'+{round(mz["upgrades"] * 100)}%', A, th.GREEN),
                ('  matches', th.font(11), th.GREEN),
            ]
        H = [
            ('Upgrades add', [
                (f'+{round(C * 100)}%', A, F),
                ('  speed', th.font(11), th.MUTE),
            ]),
            ('Speed with them', [
                (L.short_money(G) + '/h', A, th.TEXT),
                ('  + big pile', th.font(11), th.MUTE),
            ]),
            ('Checked at the desk', B),
        ]
        I = {
            1: 'Before the big-pile bonus, which adds up to +200% on top.',
            2: 'RUNKIT times the desk while you have it open in game and checks it against these settings.',
        }
        self.up_summary.set_cells(H, None, [0.3, 0.36, 0.34], I)

    def ask_money(self, title, text, value=''):
        C, D = QInputDialog.getText(self, title, text, text=value)
        if not D:
            return None
        B = L.parse_money(C)
        if B is None:
            self.say('Not a number', 'Type it like 2.5m, 750k or 1,250,000')
        return B

    def say(self, title, line):
        if hasattr(self.ctx, 'pop'):
            self.ctx.pop(title, line, 5)
            return None
        return None

    def full(self, d):
        self.say('Desk is full', f'A {L.HOMES[d.d["home"]][0]} desk holds {L.short_money(d.cap)}')

    def set_amount(self):
        A = self.desk
        if A is None:
            return None
        D = A.amount_at()
        C = self.ask_money('Desk shows', 'Dirty cash the desk shows now (like 2.5m or 750k):', f'{round(D):,}' if D > 0 else '')
        if C is None:
            return None
        A.set_amount(min(C, A.cap))
        if C > A.cap:
            self.full(A)
        self.changed()
        return None

    def add_cash(self):
        B = self.desk
        if B is None:
            return None
        C = self.ask_money('Put cash on', 'How much dirty cash did you put on the desk? (like 500k)')
        if C is None or C <= 0:
            return None
        if B.add(C):
            self.full(B)
        self.changed()
        return None

    def toggle_pause(self):
        A = self.desk
        if A is None:
            return None
        if A.d.get('paused'):
            A.resume()
        else:
            A.pause()
        self.changed()
        return None

    def empty(self):
        B = self.desk
        if B is None or B.amount_at() <= 0:
            return None
        if confirm(self, 'Desk is empty?', 'RUNKIT sets the desk to $0 and stops its timer.', 'Empty it'):
            B.clear()
            self.changed()
            return None
        return None

    def home_changed(self, i):
        B = self.desk
        if B is not None:
            B.set_home(L.HOME_ORDER[i])
            self.changed()
            return None
        return None

    def counter_clicked(self, i, pos):
        C = self.desk
        if C is None:
            return None
        if pos is None:
            C.cycle_counter(i)
            self.changed()
            return None
        G = QMenu(self)
        D = {}
        H = C.d['counters'][i]
        for A in L.COUNTER_ORDER:
            if A:
                text = f'{A.capitalize()}   +{round(L.COUNTERS[A][1] * 100)}%'
            else:
                text = 'Empty'
            E = G.addAction(text)
            E.setCheckable(True)
            E.setChecked(A == H)
            D[E] = A
        F = G.exec(pos)
        if F in D:
            if D[F] != H:
                C.set_counter(i, D[F])
                self.changed()
                return None
            return None
        return None

    def flag(self, key, val):
        A = self.desk
        if A is not None:
            if A.d.get(key) != val:
                A.set_flag(key, val)
                self.changed()
                return None
            return None
        return None

    def vip_ends(self):
        B = self.desk
        if B is None:
            return None
        C = B.d.get('vip_until')
        F = L.fmt_span(C - time.time()) if C and C > time.time() else ''
        D, G = QInputDialog.getText(self, 'VIP time left', 'VIP time left, like 6d 4h (leave empty if not sure):', text=F)
        if not G:
            return None
        if not D.strip():
            B.set_vip_until(None)
        else:
            E = parse_span(D)
            if E is None:
                self.say('Not a time', 'Type it like 6d 4h, 12h or 90m')
                return None
            B.set_vip_until(time.time() + E)
        self.changed()
        return None

    def set_extra(self):
        B = self.desk
        if B is None:
            return None
        C, D = QInputDialog.getInt(self, 'Clan / district bonus', 'Extra laundering speed from your clan or district, in % (0 if none):', B.d['extra'], -50, 500)
        if D:
            B.set_extra(C)
            self.changed()
            return None
        return None

    def match(self):
        A = self.desk
        C = A.d.get('measured') if A else None
        if not C:
            return None
        if A.match(C['upgrades']):
            A.d['touched'] = True
            self.changed()
            return None
        self.say('No match', f'No counters add up to +{round(C["upgrades"] * 100)}%: check VIP and clan %')
        return None

    def open_snaps(self):
        os.makedirs(L.SNAPS, exist_ok=True)
        subprocess.Popen(['explorer', L.SNAPS])
