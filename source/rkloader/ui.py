"""The loader's windows, drawn with RUNKIT's look. They only show what the controller (app.py) hands them and send
back what was clicked: no network or file work happens here."""

from PySide6.QtCore import Qt, Signal, QRectF, QPointF, QTimer
from PySide6.QtGui import QColor, QPen, QPainterPath, QFontMetricsF, QIcon, QPixmap, QPainter
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QStackedWidget, QApplication
from . import VERSION
from .kit import icons
from .kit import theme as th
from .kit.widgets import painter, draw_text, label, explain, pill, pill_at, chip, Btn, KeyField, Segmented, Switch, SideTab, SideHeader, Wordmark, WinButton, Header, FeatureTile, ListTile, paint_wordmark

BLURPLE = '#5865F2'
PURPLE = '#A47BFF'
th.PAGE_ICON.update({'ld_launch': 'bolt', 'ld_news': 'tag', 'ld_account': 'lock', 'ld_settings': 'gear', 'ld_runkit': 'bolt', 'ld_free': 'bolt', 'ld_getvip': 'key', 'ld_checks': 'shield', 'ld_beta': 'flask', 'ld_none': 'lock'})
th.PAGE_COLOR.update({'ld_news': th.BLUE, 'ld_account': PURPLE, 'ld_settings': '#9AA0AA', 'ld_free': PURPLE, 'ld_checks': th.GREEN, 'ld_beta': th.BLUE, 'ld_none': th.AMBER})

def gold():
    return th.accent().name()

def app_icon():
    """RUNKIT's app icon (the RK logo, synced from RUNKIT/runkit.png into kit/logo.py)."""
    import base64
    from rkloader.kit import logo
    pm = QPixmap()
    pm.loadFromData(base64.b64decode(logo.PNG), 'PNG')
    return QIcon(pm)

def frame(p, w, h):
    path = QPainterPath()
    path.addRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), th.mr(6), th.mr(6))
    p.fillPath(path, QColor(th.WIN))
    p.save()
    p.setClipPath(path)
    if th.brand():
        th.siren_glow(p, QRectF(0, 0, w, h), 0.15)
    top = QRectF(0, 0, w, 3)
    p.fillRect(top, th.accent_brush(top))
    p.restore()
    p.setPen(QPen(QColor(th.LINE2), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)

class Window(QWidget):
    """Frameless, RUNKIT-framed, dragged from any empty spot."""
    closed = Signal()
    def __init__(self, w, h):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(w, h)
        self.setWindowTitle('RUNKIT Loader')
        self.setWindowIcon(app_icon())
    def paintEvent(self, e):
        frame(painter(self), self.width(), self.height())
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()
    def closeEvent(self, e):
        self.closed.emit()
        super().closeEvent(e)

class SignInWindow(Window):
    """Sign in with Discord: Authorize opens in the Discord app when it's running (Discord's Social SDK), otherwise in
the browser (one Authorize click); or approved in a Discord DM (type your Discord name once; the loader opens the
Discord app on your DMs and you tap the number it shows).
/link CODE is the backup when a DM can't get through.
Modes: 'choose', 'browser' (waiting for the browser to come back), 'dm' (your Discord name), 'dm_wait' (the number
to tap) and 'code' (waiting for /link)."""
    discord = Signal()
    dm = Signal()
    send_dm = Signal(str)
    resend_dm = Signal()
    use_link = Signal()
    reopen = Signal()
    copy_link = Signal()
    copy_code = Signal()
    open_discord = Signal()
    open_app = Signal()
    use_browser = Signal()
    cancel_code = Signal()
    def __init__(self):
        super().__init__(420, 540)
        self.mode = 'choose'
        self.error = ''
        self.code = ''
        self.number = None
        self.offer = set()
        self.left = 0
        self.busy = False
        self.status = ('Checking the server', '', th.MUTE)
        self.spin = 0.0
        m = 28
        full = self.width() - 2 * m
        self.x_btn = WinButton('close')
        self.x_btn.setParent(self)
        self.x_btn.move(self.width() - 40, 19)
        self.x_btn.clicked.connect(self.close)

        def btn(text, kind, y, color=None, fg=None, h=40, px=13, slot=None):
            b = Btn(text, kind, color, fg, h=h, px=px)
            b.setParent(self)
            b.setFixedWidth(full)
            b.move(m, y)
            b.clicked.connect(slot)
            return b

        self.discord_btn = btn('Sign in with Discord', 'primary', 238, BLURPLE, '#FFFFFF', 44, 14, self.discord)
        self.dm_btn = btn('Approve it in a Discord DM', 'dark', 320, h=38, slot=self.dm)
        self.reopen_btn = btn('Open it again', 'primary', 296, BLURPLE, '#FFFFFF', slot=self.reopen)
        self.link_copy_btn = btn('Copy the link', 'dark', 296, slot=self.copy_link)
        half = (full - 10) // 2
        for i, b in enumerate((self.reopen_btn, self.link_copy_btn)):
            b.setFixedWidth(half)
            b.move(m + i * (half + 10), 296)
        self.to_dm_btn = btn('Approve in a Discord DM instead', 'dark', 346, h=38, slot=self.dm)
        self.browser_btn = btn('Use my browser instead', 'dark', 296, h=38, slot=self.use_browser)
        self.name = KeyField('your Discord username', icon='@')
        self.name.setParent(self)
        self.name.setFixedWidth(full)
        self.name.move(m, 236)
        self.name.returnPressed.connect(self.send_clicked)
        self.send_btn = btn('Send me a DM', 'primary', 290, BLURPLE, '#FFFFFF', 42, 14, self.send_clicked)
        self.link_btn = btn('Use a /link code instead', 'dark', 404, h=36, slot=self.use_link)
        self.join_btn = btn('Join the RUNKIT Discord', 'dark', 404, h=36, slot=self.open_discord)
        self.resend_btn = btn('Send the DM again', 'dark', 372, h=38, slot=self.resend_dm)
        self.app_btn = btn('Open Discord', 'primary', 372, BLURPLE, '#FFFFFF', h=38, slot=self.open_app)
        half = (full - 10) // 2
        for i, b in enumerate((self.app_btn, self.resend_btn)):
            b.setFixedWidth(half)
            b.move(m + i * (half + 10), 372)
        self.copy_btn = Btn('Copy /link', 'primary', BLURPLE, '#FFFFFF', h=40)
        self.copy_btn.setParent(self)
        self.copy_btn.clicked.connect(self.copy_code)
        self.open_btn = Btn('Open Discord', 'dark', h=40)
        self.open_btn.setParent(self)
        self.open_btn.clicked.connect(self.open_discord)
        self.back_btn = btn('Back', 'dark', 432, h=38, slot=self.cancel_code)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.animate)
        self.set_mode('choose')

    def animate(self):
        self.spin = (self.spin + 0.04) % 1.0
        self.update()

    def send_clicked(self):
        if not self.busy:
            self.send_dm.emit(self.name.text().strip())

    def set_offer(self, *what):
        """In 'dm' mode after a problem: 'link' (the /link backup) and/or 'join' (the Discord invite)."""
        self.offer = set(what)
        self.link_btn.setVisible(self.mode == 'dm' and 'link' in self.offer)
        self.join_btn.setVisible(self.mode == 'dm' and 'join' in self.offer and 'link' not in self.offer)

    def set_mode(self, mode, code='', seconds=0, number=None):
        (self.mode, self.code, self.left, self.number) = (mode, code, seconds, number)
        for w in (self.discord_btn, self.dm_btn):
            w.setVisible(mode == 'choose')
        self.reopen_btn.setVisible(mode == 'browser')
        self.link_copy_btn.setVisible(mode == 'browser')
        if mode == 'browser':
            self.link_copy_btn.set(text='Copy the link')
        self.browser_btn.setVisible(mode == 'app')
        self.to_dm_btn.setVisible(mode in ('browser', 'app'))
        for w in (self.name, self.send_btn):
            w.setVisible(mode == 'dm')
        self.resend_btn.setVisible(mode == 'dm_wait')
        self.app_btn.setVisible(mode == 'dm_wait')
        for w in (self.copy_btn, self.open_btn):
            w.setVisible(mode == 'code')
        self.set_offer()
        self.back_btn.setVisible(mode != 'choose')
        self.back_btn.move(self.back_btn.x(), 452 if mode == 'dm' else 432)
        if mode == 'dm':
            QTimer.singleShot(0, self.name.setFocus)
        if mode == 'code':
            self.copy_btn.set(text=f'Copy /link {code}' if code else 'Copy /link')
            w1, w2 = self.copy_btn.width(), self.open_btn.width()
            x = (self.width() - (w1 + 10 + w2)) / 2
            self.copy_btn.move(int(x), 378)
            self.open_btn.move(int(x + w1 + 10), 378)
        if mode in ('choose', 'dm'):
            self.tick.stop()
        else:
            self.tick.start(33)
        self.update()

    def set_busy(self, busy):
        self.busy = busy
        for w in (self.discord_btn, self.dm_btn, self.send_btn, self.resend_btn, self.name):
            w.setEnabled(not busy)
        if self.mode == 'choose':
            self.discord_btn.set(text='Opening Discord\u2026' if busy else 'Sign in with Discord')
        self.send_btn.set(text='Sending\u2026' if busy and self.mode == 'dm' else 'Send me a DM')
        self.resend_btn.set(text='Sending\u2026' if busy and self.mode == 'dm_wait' else 'Send the DM again')
        self.update()

    def set_error(self, text):
        self.error = text or ''
        self.update()

    def set_status(self, text, sub, color):
        self.status = (text, sub, color)
        self.update()

    def set_left(self, seconds):
        self.left = seconds
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        W, H = self.width(), self.height()
        frame(p, W, H)
        wm = paint_wordmark(p, 20, 33, 21)
        draw_text(p, 20 + wm + 4, 36, 'loader', th.font(10, mono=True), th.MUTE)
        p.fillRect(QRectF(1, 59, W - 2, 1), QColor(th.LINE))
        m = 28
        if self.mode == 'choose':
            chip(p, QRectF(W / 2 - 28, 92, 56, 56), 'lock', gold())
            self.center(p, 172, 'Sign in', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(44, 188, W - 88, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'RUNKIT runs on your Discord account. Sign in through your browser, or approve it from a Discord DM.')
            f = th.font(11)
            t = 'or'
            tw = QFontMetricsF(f).horizontalAdvance(t)
            p.fillRect(QRectF(m, 302, (W - 2 * m - tw) / 2 - 12, 1), QColor(th.LINE))
            p.fillRect(QRectF(W / 2 + tw / 2 + 12, 302, (W - 2 * m - tw) / 2 - 12, 1), QColor(th.LINE))
            draw_text(p, W / 2 - tw / 2, 302, t, f, th.MUTE)
            if self.error:
                self.error_line(p, 380)
            else:
                info = QRectF(m, 384, W - 2 * m, 96)
                p.setPen(QPen(QColor(th.LINE), 1))
                p.setBrush(QColor(th.TILE))
                p.drawRoundedRect(info.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(9), th.mr(9))
                f = th.font(12)
                x = info.x() + 14
                rows = [('Free', PURPLE, 'Free for everyone in the RUNKIT Discord.'), ('VIP', gold(), 'On your Discord account, for 1 PC.'), ('Code', th.BLUE, 'Got a VIP code? Redeem it once signed in.')]
                pw = max(QFontMetricsF(th.font(10, 'bold', ls=6)).horizontalAdvance(r[0].upper()) for r in rows) + 14
                for i, (tag, col, text) in enumerate(rows):
                    y = info.y() + 22 + i * 26
                    pill_at(p, x, y, tag, col)
                    draw_text(p, x + pw + 10, y, text, f, th.DIM)
        elif self.mode == 'dm':
            chip(p, QRectF(W / 2 - 28, 84, 56, 56), 'lock', BLURPLE)
            self.center(p, 166, 'Approve in Discord', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(40, 182, W - 80, 44), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'Type your Discord username. RUNKIT BOT DMs you in the Discord app, and you tap the number this PC shows.')
            if self.error:
                self.error_line(p, 346)
        elif self.mode == 'dm_wait':
            chip(p, QRectF(W / 2 - 28, 84, 56, 56), 'lock', BLURPLE)
            self.center(p, 166, 'Check your Discord DMs', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(40, 182, W - 80, 44), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'Discord is open on your DMs. Tap this number in the message from RUNKIT BOT:')
            box = QRectF(W / 2 - 70, 222, 140, 84)
            p.setPen(QPen(th.col(BLURPLE, 0.55), 1))
            p.setBrush(th.col(BLURPLE, 0.1))
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(9), th.mr(9))
            f = th.font(40, 'bold', mono=True, ls=8)
            n = str(self.number or '')
            draw_text(p, W / 2 - QFontMetricsF(f).horizontalAdvance(n) / 2, box.center().y(), n, f, th.TEXT)
            self.waiting(p, 340, 'Waiting for you to tap it')
            if self.error:
                self.error_line(p, 422)
        elif self.mode == 'app':
            chip(p, QRectF(W / 2 - 28, 84, 56, 56), 'lock', BLURPLE)
            self.center(p, 166, 'Finish in Discord', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(40, 182, W - 80, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'Discord opened an Authorize window. Click Authorize there, and the loader carries on by itself.')
            self.waiting(p, 260, 'Waiting for Discord')
            if self.error:
                self.error_line(p, 488)
        elif self.mode == 'browser':
            chip(p, QRectF(W / 2 - 28, 84, 56, 56), 'lock', BLURPLE)
            self.center(p, 166, 'Finish in your browser', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(40, 182, W - 80, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'Discord opened in your browser. Click Authorize there, and the loader carries on by itself.')
            self.waiting(p, 260, 'Waiting for your browser')
            if self.error:
                self.error_line(p, 392)
        else:
            chip(p, QRectF(W / 2 - 28, 84, 56, 56), 'key', BLURPLE)
            self.center(p, 166, 'Type this in Discord', th.font(21, 'bold'), th.TEXT, italic=True)
            p.setFont(th.font(12.5))
            p.setPen(QColor(th.DIM))
            p.drawText(QRectF(40, 182, W - 80, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, 'In any channel of the RUNKIT server, send this command. The loader carries on by itself.')
            box = QRectF(m, 236, W - 2 * m, 72)
            p.setPen(QPen(th.col(BLURPLE, 0.55), 1))
            p.setBrush(th.col(BLURPLE, 0.1))
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), th.mr(9), th.mr(9))
            f = th.font(30, 'bold', mono=True, ls=12)
            slash = th.font(30, 'regular', mono=True)
            sw = QFontMetricsF(slash).horizontalAdvance('/link ')
            cw = QFontMetricsF(f).horizontalAdvance(self.code)
            x = W / 2 - (sw + cw) / 2
            draw_text(p, x, box.center().y(), '/link ', slash, th.DIM)
            draw_text(p, x + sw, box.center().y(), self.code, f, th.TEXT)
            self.waiting(p, 336, 'Waiting for Discord')
            if self.error:
                self.error_line(p, 488)
        text, sub, color = self.status
        p.setPen(Qt.NoPen)
        p.setBrush(th.col(color, 0.18))
        p.drawEllipse(QPointF(m + 4, 516), 6, 6)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(m + 4, 516), 3, 3)
        x = m + 16 + draw_text(p, m + 16, 516, text, th.font(12), th.DIM)
        if sub:
            draw_text(p, x + 10, 516, sub, th.font(10, mono=True), th.MUTE)
        draw_text(p, W - m, 516, f'v{VERSION}', th.font(10, mono=True), th.MUTE, right=True)

    def waiting(self, p, y, text):
        W = self.width()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(th.col(BLURPLE, 0.25), 2))
        f, fm_ = th.font(12.5), th.font(11.5, mono=True)
        mm, ss = divmod(max(0, int(self.left)), 60)
        clock = f'{mm}:{ss:02d}'
        row = 23 + QFontMetricsF(f).horizontalAdvance(text) + 16 + QFontMetricsF(fm_).horizontalAdvance(clock)
        cx = W / 2 - row / 2 + 7
        p.drawEllipse(QPointF(cx, y), 7, 7)
        p.setPen(QPen(QColor(BLURPLE), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(cx - 7, y - 7, 14, 14), int((90 - self.spin * 360) * 16), -3680)
        draw_text(p, cx + 16, y, text, f, th.TEXT)
        draw_text(p, W / 2 + row / 2, y, clock, fm_, th.MUTE, right=True)

    def error_line(self, p, y):
        p.setFont(th.font(12))
        p.setPen(QColor('#FF8A8D'))
        p.drawText(QRectF(28, y, self.width() - 56, 60), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.error)

    def center(self, p, y, text, f, color, italic=False):
        if italic and th.brand():
            f.setItalic(True)
        draw_text(p, self.width() / 2 - QFontMetricsF(f).horizontalAdvance(text) / 2, y, text, f, color)

class StatusFoot(QWidget):
    def __init__(self):
        super().__init__()
        self.text, self.sub, self.color = 'Checking the server', '', th.MUTE
        self.setFixedHeight(38)
    def set(self, text, sub, color):
        self.text, self.sub, self.color = text, sub, color
        self.update()
    def paintEvent(self, e):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(th.col(self.color, 0.18))
        p.drawEllipse(QPointF(19, 11), 6, 6)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QPointF(19, 11), 3, 3)
        draw_text(p, 31, 11, self.text, th.font(12), th.DIM)
        draw_text(p, 16, 29, QFontMetricsF(th.font(10, mono=True)).elidedText(self.sub, Qt.ElideRight, self.width() - 26), th.font(10, mono=True), th.MUTE)

class LSidebar(QWidget):
    picked = Signal(str)
    ITEMS = [('Launch', 'ld_launch'), ("What's new", 'ld_news'), 'App', ('Account', 'ld_account'), ('Settings', 'ld_settings')]
    def __init__(self):
        super().__init__()
        self.setFixedWidth(188)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 18, 1, 14)
        lay.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(16, 0, 16, 8)
        top.setSpacing(6)
        top.addWidget(Wordmark(21), 0, Qt.AlignBottom)
        top.addWidget(label('loader', 10, th.MUTE, mono=True), 0, Qt.AlignBottom)
        top.addStretch(1)
        lay.addLayout(top)
        lay.addSpacing(6)
        self.tabs = {}
        for it in self.ITEMS:
            if isinstance(it, str):
                lay.addWidget(SideHeader(it))
            else:
                t = SideTab(it[0], it[1])
                t.clicked.connect(lambda pid=it[1]: self.picked.emit(pid))
                self.tabs[it[1]] = t
                lay.addWidget(t)
        lay.addStretch(1)
        lay.addSpacing(6)
        self.foot = StatusFoot()
        lay.addWidget(self.foot)
    def set_active(self, pid):
        for k, t in self.tabs.items():
            t.set_active(k == pid)
    def paintEvent(self, e):
        p = painter(self)
        p.fillRect(self.rect(), th.col(th.SIDE, 0.62) if th.brand() else QColor(th.SIDE))
        p.fillRect(QRectF(self.width() - 1, 0, 1, self.height()), QColor(th.LINE))

class AccountStrip(QWidget):
    def __init__(self):
        super().__init__()
        self.name, self.sub, self.badges, self.note = '', [], [], ''
        self.setFixedHeight(62)
    def set(self, name, sub, badges, note=''):
        self.name, self.sub, self.badges, self.note = name, sub, badges, note
        self.update()
    def paintEvent(self, e):
        p = painter(self)
        W, H = self.width(), self.height()
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, W - 1, H - 1), th.mr(9), th.mr(9))
        av = QRectF(14, H / 2 - 17, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BLURPLE))
        p.drawEllipse(av)
        p.setFont(th.font(15, 'bold'))
        p.setPen(QColor('#FFFFFF'))
        p.drawText(av, Qt.AlignCenter, (self.name or '?')[0].upper())
        d = QRectF(av.right() - 10, av.bottom() - 10, 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(th.TILE))
        p.drawEllipse(d)
        p.setBrush(QColor(th.GREEN))
        p.drawEllipse(d.adjusted(2.5, 2.5, -2.5, -2.5))
        draw_text(p, 60, H / 2 - 9, self.name or 'Signed in', th.font(14.5, 'semibold'), th.TEXT)
        x, f = 60, th.font(11.5)
        for i, (t, c) in enumerate(self.sub):
            if i:
                x += draw_text(p, x, H / 2 + 10, '  \u00b7  ', f, th.MUTE)
            x += draw_text(p, x, H / 2 + 10, t, f, c)
        right = W - 16
        for t, c in reversed(self.badges):
            right -= pill(p, right, H / 2, t, c) + 6
        if self.note:
            draw_text(p, right - 6, H / 2, self.note, th.font(11, mono=True), th.DIM, right=True)

class LaunchStrip(QWidget):
    """The bar at the bottom of Launch: what happens next, and its buttons. action(id) when one is clicked."""
    action = Signal(str)
    def __init__(self):
        super().__init__()
        self.setFixedHeight(66)
        self.v = {}
        self.btns = []
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 15, 0)
        self.lay.setSpacing(8)
        self.lay.addStretch(1)
    def set(self, v):
        """v: title, sub, tint, icon (name, colour), buttons [(id, text, kind, colour, fg, icon)], progress, mono."""
        self.v = v
        for b in self.btns:
            b.setParent(None)
            b.deleteLater()
        self.btns = []
        for bid, text, kind, color, fg, icon in v.get('buttons', []):
            b = Btn(text, kind, color, fg, icon)
            b.clicked.connect(lambda bid=bid: self.action.emit(bid))
            self.lay.addWidget(b)
            self.btns.append(b)
        self.update()
    def set_progress(self, frac, sub=None):
        self.v['progress'] = frac
        if sub is not None:
            self.v['sub'] = sub
        self.update()
    def paintEvent(self, e):
        v = self.v
        p = painter(self)
        W, H = self.width(), self.height()
        box = QRectF(0.5, 0.5, W - 1, H - 1)
        if v.get('tint'):
            c = QColor(v['tint'])
            p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 80), 1))
            p.setBrush(QColor(c.red(), c.green(), c.blue(), 16))
        else:
            p.setPen(QPen(QColor(th.LINE), 1))
            p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(box, th.mr(9), th.mr(9))
        x0 = 18
        if v.get('icon'):
            chip(p, QRectF(14, H / 2 - 17, 34, 34), *v['icon'])
            x0 = 60
        ft, fs = th.font(14, 'semibold'), (th.font(11.5, mono=True) if v.get('mono', True) else th.font(12))
        right = W - 15 - sum(b.width() + 8 for b in self.btns)
        room = right - x0 - 12
        title = QFontMetricsF(ft).elidedText(v.get('title', ''), Qt.ElideRight, room)
        sub = QFontMetricsF(fs).elidedText(v.get('sub', ''), Qt.ElideRight, room)
        draw_text(p, x0, H / 2 - 10, title, ft, th.TEXT)
        draw_text(p, x0, H / 2 + 10, sub, fs, th.DIM)
        if v.get('progress') is not None:
            bx = x0 + max(QFontMetricsF(ft).horizontalAdvance(title), QFontMetricsF(fs).horizontalAdvance(sub)) + 26
            bw = right - 14 - bx
            if bw > 40:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.LINE2))
                p.drawRoundedRect(QRectF(bx, H / 2 - 3, bw, 6), 3, 3)
                p.setBrush(th.accent())
                p.drawRoundedRect(QRectF(bx, H / 2 - 3, max(6, bw * v['progress']), 6), 3, 3)
                draw_text(p, bx + bw, H / 2 - 15, f'{round(v["progress"] * 100)}%', th.font(11.5, 'semibold', mono=True), gold(), right=True)

class Page(QWidget):
    def __init__(self):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(16, 14, 16, 16)
        self.v.setSpacing(14)

class LaunchPage(Page):
    def __init__(self):
        super().__init__()
        self.acct = AccountStrip()
        self.v.addWidget(self.acct)
        row = QHBoxLayout()
        row.setSpacing(14)
        self.left = FeatureTile('ld_runkit', 'RUNKIT', '', clickable=False)
        self.right = ListTile('ld_news', "What's new", '')
        row.addWidget(self.left, 1)
        row.addWidget(self.right, 1)
        self.v.addLayout(row, 1)
        self.strip = LaunchStrip()
        self.v.addWidget(self.strip)

class NewsPage(Page):
    def __init__(self):
        super().__init__()
        self.tile = ListTile('ld_news', "What's new", '')
        self.v.addWidget(self.tile, 1)

class AccountPage(Page):
    sign_out = Signal()
    open_discord = Signal()
    redeem = Signal(str)
    def __init__(self):
        super().__init__()
        self.acct = AccountStrip()
        self.v.addWidget(self.acct)
        self.tile = ListTile('ld_account', 'Your access', '')
        self.v.addWidget(self.tile, 1)
        rd = QHBoxLayout()
        rd.setSpacing(8)
        self.code = KeyField('RKV-XXXX-XXXX-XXXX-XXXX')
        self.code.returnPressed.connect(self.send_code)
        rd.addWidget(self.code, 1)
        self.redeem_btn = Btn('Redeem VIP code', 'primary', gold(), '#FFFFFF', icon='key', h=42)
        self.redeem_btn.clicked.connect(self.send_code)
        rd.addWidget(self.redeem_btn)
        self.redeem_row = rd
        self.v.addLayout(rd)
        self.redeem_note = label('Bought or got a VIP code? It goes on your Discord account.', 11.5, th.MUTE)
        self.v.addWidget(self.redeem_note)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        d = Btn('Open the Discord', 'dark', icon='info')
        d.clicked.connect(self.open_discord)
        row.addWidget(d)
        b = Btn('Sign out on this PC', 'dark', fg='#FF8A8D', icon='lock')
        b.clicked.connect(self.sign_out)
        row.addWidget(b)
        self.v.addLayout(row)
    def send_code(self):
        if self.code.text().strip() and self.redeem_btn.enabled:
            self.redeem.emit(self.code.text().strip())
    def show_redeem(self, on):
        """Lifetime VIP has nothing to redeem: the code box goes."""
        for w in (self.code, self.redeem_btn):
            w.setVisible(on)
        if not on and self.redeem_btn.enabled:
            self.redeem_note.hide()
            return
        if on:
            self.redeem_note.show()
            return
    def set_redeem(self, busy=False, note=None, color=None):
        self.redeem_btn.setEnabled(not busy)
        self.redeem_btn.set(text='Checking\u2026' if busy else 'Redeem VIP code')
        if note is not None:
            self.redeem_note.setText(note)
            self.redeem_note.setStyleSheet(f'color:{color or th.MUTE}; background:transparent;')

class SettingsPage(Page):
    changed = Signal(str, object)
    open_folder = Signal()
    clear_cache = Signal()
    def __init__(self):
        super().__init__()
        box = QWidget()
        bl = QVBoxLayout(box)
        bl.setContentsMargins(18, 8, 18, 8)
        bl.setSpacing(0)
        self.auto = Switch('Start RUNKIT when the loader opens', sub='Skips this window when everything is up to date.')
        self.auto.toggled.connect(lambda on: self.changed.emit('autolaunch', on))
        bl.addWidget(self.auto)
        self.box = box
        self.v.addWidget(box)
        row = QHBoxLayout()
        row.setSpacing(8)
        f = Btn("Open RUNKIT's folder", 'dark', icon='box')
        f.clicked.connect(self.open_folder)
        row.addWidget(f)
        c = Btn('Delete downloaded builds', 'dark')
        c.setToolTip(explain('Delete downloaded builds', 'Frees the space. The current build downloads again next launch. Your RUNKIT settings stay.'))
        c.clicked.connect(self.clear_cache)
        row.addWidget(c)
        row.addStretch(1)
        self.v.addLayout(row)
        self.about = label('', 11.5, th.MUTE, mono=True)
        self.v.addStretch(1)
        self.v.addWidget(self.about)
    def paintEvent(self, e):
        p = painter(self)
        r = QRectF(self.box.geometry()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(r, th.mr(9), th.mr(9))

class MainWindow(Window):
    channel_picked = Signal(str)
    TITLES = {'ld_launch': 'Launch', 'ld_news': "What's new", 'ld_account': 'Account', 'ld_settings': 'Settings'}
    TIPS = {'ld_launch': explain('Launch', 'The loader checks your access, gets the newest build, checks its signature, then starts RUNKIT.'), 'ld_account': explain('Account', 'Your Discord account is your RUNKIT account. Free works while you are in the RUNKIT Discord on up to 2 PCs. VIP works on 1 PC; a new PC can take over once a week.')}
    def __init__(self):
        super().__init__(780, 540)
        root = QHBoxLayout(self)
        root.setContentsMargins(1, 3, 1, 1)
        root.setSpacing(0)
        self.side = LSidebar()
        self.side.picked.connect(self.show_page)
        root.addWidget(self.side)
        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        self.header = Header(self.close, self.showMinimized)
        main.addWidget(self.header)
        self.stack = QStackedWidget()
        self.launch, self.news, self.account, self.settings = LaunchPage(), NewsPage(), AccountPage(), SettingsPage()
        self.pages = {'ld_launch': self.launch, 'ld_news': self.news, 'ld_account': self.account, 'ld_settings': self.settings}
        for w in self.pages.values():
            self.stack.addWidget(w)
        main.addWidget(self.stack, 1)
        root.addLayout(main, 1)
        self.beta = QWidget()
        h = QHBoxLayout(self.beta)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        h.addWidget(label('Build', 12, th.DIM))
        self.seg = Segmented(['Release', 'Beta'], 0)
        self.seg.changed.connect(lambda i: self.channel_picked.emit('beta' if i else 'stable'))
        self.seg.setToolTip(explain('Build', 'Testers only. Beta builds come first and may break: report bugs in #bug-reports.'))
        h.addWidget(self.seg)
        self.show_tester(False, 'stable')
        self.show_page('ld_launch')
    def show_tester(self, on, channel):
        self.seg.setIndex(1 if channel == 'beta' else 0)
        self.header.set_action(self.beta if on else None)
    def show_page(self, pid):
        self.stack.setCurrentWidget(self.pages[pid])
        self.header.set_page(self.TITLES[pid], pid, self.TIPS.get(pid, ''))
        self.side.set_active(pid)
