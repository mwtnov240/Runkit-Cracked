import os
from PySide6.QtCore import Qt, QRectF, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QLinearGradient, QPixmap, QPainterPath
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton
import edition as E
import lang
import icons
import theme as th
from widgets import painter, draw_text, label

HERE = os.path.dirname(os.path.abspath(__file__))
GOLD = '#FFC24B'
GOLD_DEEP = '#E89A1C'
TITLES = {'grow': 'Grow Timers', 'bench': 'Workbenches', 'raid': 'Raid Alarm'}
COVERS = {
    'grow': {'Grow timers'},
    'bench': {'Workbench timers'},
    'raid': {'Raid alarm', 'Phone alerts', 'Anti-AFK'},
}
IN_TEXT = {
    'Grow timers': 'grow timers',
    'Workbench timers': 'workbench timers',
    'Raid alarm': 'the raid alarm',
    'Phone alerts': 'phone alerts',
    'Anti-AFK': 'Anti-AFK',
    'VIP looks': 'the VIP looks',
}


def open_get_vip():
    QDesktopServices.openUrl(QUrl(E.GET_VIP_URL))


def vip_chip(p, x, y_mid, text='VIP', px=9.5):
    A = y_mid
    B = th.font(px, 'bold', ls=6)
    from PySide6.QtGui import QFontMetricsF
    E = QFontMetricsF
    F = E(B).horizontalAdvance(text) + 10
    C = px + 7
    D = QRectF(x, A - C / 2, F, C)
    p.setPen(Qt.NoPen)
    p.setBrush(th.col(GOLD, 0.16))
    p.drawRoundedRect(D, 3, 3)
    draw_text(p, x + 5, A, text, B, GOLD)
    return D.right()


def vip_button(text=None, cb=None, h=34):
    A = QPushButton(text if text else 'Get VIP')
    A.setFont(th.font(13, 'bold'))
    A.setFixedHeight(h)
    A.setCursor(Qt.PointingHandCursor)
    A.setFocusPolicy(Qt.NoFocus)
    A.setStyleSheet(
        f'QPushButton{{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {GOLD},stop:1 {GOLD_DEEP});color:#1B1306;border:0;border-radius:{max(3, round(th.mr(6)))}px;padding:0 18px;}}QPushButton:hover{{background:#FFD47A;}}QPushButton:pressed{{background:{GOLD_DEEP};}}'
    )
    A.clicked.connect(cb if cb else open_get_vip)
    return A


class Check(QWidget):
    def __init__(self, color=GOLD, size=16):
        super().__init__()
        self.color = color
        self.setFixedSize(size, size)

    def paintEvent(self, e):
        B = painter(self)
        icons.draw(B, 'check', QRectF(0, 0, self.width(), self.height()), self.color, 2.6)


class Panel(QWidget):
    def paintEvent(self, e):
        A = painter(self)
        C = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        F = th.mr(12)
        D = QPainterPath()
        D.addRoundedRect(C, F, F)
        A.fillPath(D, QColor(10, 12, 24, 236))
        B = QLinearGradient(C.topLeft(), C.bottomRight())
        B.setColorAt(0, th.col(GOLD, 0.55))
        B.setColorAt(0.5, th.col(GOLD, 0.12))
        B.setColorAt(1, th.col(GOLD, 0.35))
        from PySide6.QtGui import QPen
        A.setPen(QPen(B, 1))
        A.setBrush(Qt.NoBrush)
        A.drawPath(D)


class VipPage(QWidget):
    def __init__(self, pid):
        B = pid
        super().__init__()
        self.pid = B
        self.subtabs = None
        self.pic = QPixmap(os.path.join(HERE, 'assets', 'vip', f'{B}.png'))
        _, L, M = E.PITCH[pid]
        F = QVBoxLayout(self)
        F.setContentsMargins(0, 0, 0, 0)
        F.addStretch(3)
        G = QHBoxLayout()
        G.addStretch(1)
        J = Panel()
        J.setFixedWidth(440)
        A = QVBoxLayout(J)
        A.setContentsMargins(26, 22, 26, 22)
        A.setSpacing(0)
        H = QHBoxLayout()
        H.setSpacing(8)
        H.addWidget(LockTag(), 0, Qt.AlignVCenter)
        H.addStretch(1)
        A.addLayout(H)
        A.addSpacing(12)
        A.addWidget(label(TITLES[pid], 24, th.TEXT, 'bold'))
        A.addSpacing(4)
        A.addWidget(label(L, 13, th.DIM, wrap=True))
        A.addSpacing(14)
        for N in M:
            I = QHBoxLayout()
            I.setSpacing(9)
            I.addWidget(Check(), 0, Qt.AlignTop)
            I.addWidget(label(N, 12.5, th.TEXT, wrap=True), 1)
            A.addLayout(I)
            A.addSpacing(7)
        A.addSpacing(10)
        C = QHBoxLayout()
        C.setSpacing(12)
        C.addWidget(vip_button())
        C.addWidget(label(E.PRICE_NOTE, 11.5, th.MUTE), 0, Qt.AlignVCenter)
        C.addStretch(1)
        A.addLayout(C)
        A.addSpacing(12)
        K = [IN_TEXT[A] for A in E.PERKS if A not in COVERS[B]]
        A.addWidget(label(
            f'VIP also gets {", ".join(K[:-1])} and {K[-1]}, plus every VIP feature added later.',
            11,
            th.MUTE,
            wrap=True,
        ))
        A.addSpacing(6)
        A.addWidget(label(
            'Bought VIP? Restart RUNKIT from the loader and it switches over.',
            11,
            th.MUTE,
            wrap=True,
        ))
        G.addWidget(J)
        G.addStretch(1)
        F.addLayout(G)
        F.addStretch(4)

    def paintEvent(self, e):
        B = painter(self)
        D = self.height()
        E = self.width()
        if not self.pic.isNull():
            F = max(E / self.pic.width(), D / self.pic.height())
            G = self.pic.width() * F
            H = self.pic.height() * F
            B.setOpacity(0.42)
            B.drawPixmap(QRectF(0, 0, G, H), self.pic, QRectF(self.pic.rect()))
            B.setOpacity(1)
        C = QLinearGradient(0, 0, 0, D)
        C.setColorAt(0, QColor(8, 10, 20, 70))
        C.setColorAt(0.55, QColor(8, 10, 20, 150))
        C.setColorAt(1, QColor(8, 10, 20, 225))
        B.fillRect(QRectF(0, 0, E, D), C)

    def refresh(self, *args, **kwargs):
        return None


class LockTag(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(120, 22)

    def paintEvent(self, e):
        A = painter(self)
        A.setPen(Qt.NoPen)
        A.setBrush(th.col(GOLD, 0.14))
        A.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 4, 4)
        icons.draw(A, 'lock', QRectF(7, 4, 14, 14), GOLD, 2.2)
        draw_text(A, 26, self.height() / 2, 'VIP FEATURE', th.font(10, 'bold', ls=8), GOLD)


class VipPill(QWidget):
    def __init__(self, text='Get VIP', w=60):
        super().__init__()
        self.hover = False
        self.text = text
        self.setFixedSize(w, 20)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip('Get VIP in the RUNKIT Discord')

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            open_get_vip()

    def paintEvent(self, e):
        B = painter(self)
        C = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        from PySide6.QtGui import QPen
        B.setPen(QPen(th.col(GOLD, 0.8 if self.hover else 0.5), 1))
        B.setBrush(th.col(GOLD, 0.24 if self.hover else 0.12))
        B.drawRoundedRect(C, C.height() / 2, C.height() / 2)
        B.setFont(th.font(10.5, 'bold'))
        B.setPen(QColor(GOLD))
        B.drawText(C, Qt.AlignCenter, lang.T(self.text))


class VipStrip(QWidget):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        B = QHBoxLayout(self)
        B.setContentsMargins(16, 0, 10, 0)
        B.setSpacing(12)
        B.addSpacing(64)
        A = QVBoxLayout()
        A.setSpacing(1)
        A.addStretch(1)
        A.addWidget(label("You're on RUNKIT Free", 13, th.TEXT, 'semibold'))
        A.addWidget(label('VIP adds grow and workbench timers, the raid alarm, phone alerts and more', 11, th.DIM))
        A.addStretch(1)
        B.addLayout(A, 1)
        B.addWidget(vip_button(h=30), 0, Qt.AlignVCenter)

    def paintEvent(self, e):
        A = painter(self)
        B = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        E = th.mr(8)
        C = QLinearGradient(B.topLeft(), B.topRight())
        C.setColorAt(0, th.col(GOLD, 0.13))
        C.setColorAt(1, th.col(GOLD, 0.03))
        A.setPen(Qt.NoPen)
        A.setBrush(C)
        A.drawRoundedRect(B, E, E)
        A.setBrush(th.col(GOLD, 0.9))
        A.drawRoundedRect(QRectF(0, 10, 3, B.height() - 20), 1.5, 1.5)
        vip_chip(A, 16, B.height() / 2, 'VIP', 10)
