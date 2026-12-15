import webbrowser
from PySide6.QtCore import Qt, QRectF, QPointF, QEvent, Signal
from PySide6.QtGui import QColor, QPen, QFontMetricsF
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QToolTip
import icons
import theme as th
import guide as G
import lang
from widgets import painter, draw_text, label, IconChip, tip_html

PAGE_NAMES = {
    'home': 'Home',
    'cards': 'Hover Cards',
    'grow': 'Grow Timers',
    'bench': 'Workbenches',
    'launder': 'Laundering',
    'raid': 'Raid Alarm',
    'states': 'Servers',
}
PAGES = [G.WELCOME] + G.STEPS + [G.DONE_PAGE]


def nav_button(text, cb, primary=False):
    btn = QPushButton(text)
    btn.setFont(th.font(12.5, 'semibold' if primary else 'regular'))
    btn.setFixedHeight(30)
    btn.setCursor(Qt.PointingHandCursor)
    btn.setFocusPolicy(Qt.NoFocus)
    if primary:
        accent = th.accent()
        color = '#111' if accent.lightness() > 140 else '#fff'
        btn.setStyleSheet(
            f'QPushButton{{background:{accent.name()};color:{color};border:none;'
            f'border-radius:2px;padding:0 16px;}}QPushButton:hover'
            f'{{background:{accent.lighter(112).name()};}}')
    btn.clicked.connect(cb)
    return btn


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
        if e.type() == QEvent.Enter:
            self.hover = True
            self.update()
        elif e.type() == QEvent.Leave:
            self.hover = False
            self.update()
        return super().event(e)

    def paintEvent(self, e):
        p = painter(self)
        icons.draw(p, 'info', QRectF(2, 2, 14, 14),
                   th.DIM if self.hover else '#6E727B', 2.3)


class SetupStrip(QWidget):
    clicked = Signal()
    hide_asked = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(54)
        self.setCursor(Qt.PointingHandCursor)
        self.n, self.total, self.next_title = 0, len(G.STEPS), ''
        self.hover = False
        self.x_rect = QRectF()

    def set_progress(self, n, total, nxt):
        self.n, self.total = n, total
        self.next_title = nxt['title'] if nxt else ''
        self.update()

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.x_rect.adjusted(-6, -6, 6, 6).contains(QPointF(e.position())):
            self.hide_asked.emit()
            return
        self.clicked.emit()

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        h = self.height()
        rect = QRectF(0.5, 0.5, w - 1, h - 1)
        accent = th.accent()
        p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(),
                             110 if self.hover else 70), 1))
        p.setBrush(QColor(accent.red(), accent.green(), accent.blue(),
                          22 if self.hover else 14))
        p.drawRoundedRect(rect, th.mr(5), th.mr(5))
        draw_text(p, 18, 18, 'Get set up', th.font(13, 'semibold'), th.TEXT)
        draw_text(p, 18, 37, f'{self.n} of {self.total} done',
                  th.font(11.5, mono=True), th.DIM)
        bar_x = 150
        bar_w = 150
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(th.LINE2))
        p.drawRoundedRect(QRectF(bar_x, h / 2 - 3, bar_w, 6), 3, 3)
        if self.n:
            p.setBrush(accent)
            p.drawRoundedRect(
                QRectF(bar_x, h / 2 - 3, bar_w * self.n / max(1, self.total), 6), 3, 3)
        if self.next_title:
            draw_text(p, bar_x + bar_w + 22, 18, 'NEXT',
                      th.font(10, 'semibold', ls=1.2), th.MUTE)
            draw_text(p, bar_x + bar_w + 22, 37, self.next_title,
                      th.font(12.5), th.TEXT)
        self.x_rect = QRectF(w - 26, h / 2 - 5, 10, 10)
        draw_text(p, w - 40, h / 2, 'Continue  \u2192', th.font(12.5, 'semibold'),
                  accent.name(), right=True)
        p.setPen(QPen(QColor(th.MUTE), 1.4))
        xr = self.x_rect
        p.drawLine(xr.topLeft(), xr.bottomRight())
        p.drawLine(xr.topRight(), xr.bottomLeft())


class StepList(QWidget):
    picked = Signal(int)
    RH = 34

    def __init__(self):
        super().__init__()
        self.setFixedWidth(196)
        self.setCursor(Qt.PointingHandCursor)
        self.done = set()
        self.index = 0
        self.hover = -1
        self.setMouseTracking(True)
        self.setFixedHeight(self.RH * len(PAGES))

    def set_state(self, index, done):
        self.index, self.done = index, done
        self.update()

    def mouseMoveEvent(self, e):
        i = int(e.position().y() // self.RH)
        if i != self.hover:
            self.hover = i
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = int(e.position().y() // self.RH)
        if not (0 <= i < len(PAGES)):
            return
        self.picked.emit(i)

    def paintEvent(self, e):
        p = painter(self)
        accent = th.accent()
        for i, step in enumerate(PAGES):
            top = i * self.RH
            row = QRectF(0, top + 2, self.width(), self.RH - 4)
            if i == self.index:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.SEL))
                p.drawRoundedRect(row, th.mr(4), th.mr(4))
                p.fillRect(QRectF(0, top + 9, 3, self.RH - 18), accent)
            elif i == self.hover:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.HOVER))
                p.drawRoundedRect(row, th.mr(4), th.mr(4))
            cy = top + self.RH / 2
            cx = 22
            known = step['id'] in G.BY_ID
            done = step['id'] in self.done
            if done:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.GREEN))
                p.drawEllipse(QPointF(cx, cy), 9, 9)
                icons.draw(p, 'check', QRectF(cx - 6, cy - 6, 12, 12), '#0B0C0E', 2.6)
            else:
                p.setPen(QPen(QColor(accent if i == self.index else th.LINE2), 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, cy), 9, 9)
                if known:
                    num = str(G.STEPS.index(G.BY_ID[step['id']]) + 1)
                elif step['id'] == 'end':
                    num = '\u2605'
                else:
                    num = '\u2022'
                f_num = th.font(10.5, 'semibold', mono=True)
                fm = QFontMetricsF(f_num)
                draw_text(p, cx - fm.horizontalAdvance(num) / 2, cy, num, f_num,
                          accent.name() if i == self.index else th.DIM)
            if i == self.index:
                color = th.TEXT
            elif done:
                color = '#A3A7AF'
            else:
                color = th.DIM
            draw_text(p, 42, cy, step['title'],
                      th.font(12.5, 'semibold' if i == self.index else 'regular'),
                      color)


class GuidePage(QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx = ctx
        self.go = go
        self.index = 0
        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(18)
        left = QVBoxLayout()
        left.setSpacing(0)
        self.list = StepList()
        self.list.picked.connect(self.show_step)
        left.addWidget(self.list)
        left.addStretch(1)
        root.addLayout(left)
        right = QVBoxLayout()
        right.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.chip = IconChip(None, 40)
        head.addWidget(self.chip, 0, Qt.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.kicker = label('', 10.5, th.MUTE, 'semibold', caps=True, ls=1.2)
        titles.addWidget(self.kicker)
        self.title = label('', 19, th.TEXT, 'semibold')
        titles.addWidget(self.title)
        head.addLayout(titles, 1)
        right.addLayout(head)
        self.what = label('', 13, th.DIM, wrap=True)
        right.addWidget(self.what)
        right.addSpacing(4)
        self.how_head = label('IN GAME', 10.5, th.MUTE, 'semibold', ls=1.2)
        right.addWidget(self.how_head)
        self.lines = []
        for _ in range(3):
            line = label('', 12.5, th.TEXT, wrap=True)
            right.addWidget(line)
            self.lines.append(line)
        right.addSpacing(6)
        self.state = label('', 12, th.DIM, wrap=True)
        right.addWidget(self.state)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.watch = nav_button('\u25b6  Watch how', self.open_video)
        actions.addWidget(self.watch)
        self.open_btn = nav_button('', self.open_page)
        actions.addWidget(self.open_btn)
        actions.addStretch(1)
        right.addLayout(actions)
        right.addStretch(1)
        nav = QHBoxLayout()
        nav.setSpacing(8)
        self.back = nav_button('Back', lambda: self.show_step(self.index - 1))
        nav.addWidget(self.back)
        nav.addStretch(1)
        self.next = nav_button('Next', self.next_step, primary=True)
        nav.addWidget(self.next)
        right.addLayout(nav)
        root.addLayout(right, 1)
        self.show_step(0)

    def start_at(self, step_id=None):
        target = step_id
        if target is None:
            done_count, total, nxt = G.progress(self.ctx.cfg)
            if nxt and done_count:
                target = nxt['id']
            elif done_count:
                target = 'end'
            else:
                target = 'welcome'
        ids = [p['id'] for p in PAGES]
        if target in ids:
            self.show_step(ids.index(target))
        else:
            self.show_step(0)

    def next_step(self):
        if self.index >= len(PAGES) - 1:
            self.go('home')
            return
        self.show_step(self.index + 1)

    def show_step(self, i):
        self.index = max(0, min(len(PAGES) - 1, i))
        self.refresh()

    def refresh(self):
        N = 'color: #F2A93B; background: transparent;'
        M = 'steps'
        page = PAGES[self.index]
        done = G.done(self.ctx.cfg)
        self.list.set_state(self.index, done)
        pid = page['id']
        if pid in G.BY_ID:
            num = G.STEPS.index(page) + 1
            self.kicker.setText(f'Step {num} of {len(G.STEPS)}')
        else:
            n, total, nxt = G.progress(self.ctx.cfg)
            self.kicker.setText(
                'Get started' if pid == 'welcome' else f'{n} of {total} set up')
        self.chip.set_pid(
            page['page'] if pid in G.BY_ID and page['page'] != 'home' else 'guide')
        self.title.setText(lang.T(page['title']))
        self.what.setText(lang.T(page['what']))
        self.how_head.setText(
            lang.T('IN GAME') if pid in G.BY_ID else lang.T('HOW IT WORKS'))
        cfg = self.ctx.cfg
        for i, line in enumerate(self.lines):
            text = page[M][i] if i < len(page[M]) else ''
            text = text.replace('{menu}', cfg.get('menu_key', 'F4')).replace(
                '{cards}', cfg.get('toggle_key', 'F10'))
            line.setText(f'{i + 1}.  {lang.T(text)}' if text else '')
            line.setVisible(bool(text))
        if pid in G.BY_ID:
            if pid in done:
                self.state.setText('\u2713  Done: RUNKIT saw this.')
                self.state.setStyleSheet(f'color: {th.GREEN}; background: transparent;')
            else:
                self.state.setText(
                    f'Not yet: {page["waiting"]}. It ticks itself when RUNKIT sees it.')
                self.state.setStyleSheet(N)
            self.state.show()
        elif pid == 'end':
            n, total, nxt = G.progress(self.ctx.cfg)
            if nxt:
                self.state.setText(
                    f'{total - n} still to do. They stay on Home until RUNKIT sees them.')
                self.state.setStyleSheet(N)
            else:
                self.state.setText('\u2713  Everything is set up.')
                self.state.setStyleSheet(f'color: {th.GREEN}; background: transparent;')
            self.state.show()
        else:
            self.state.hide()
        self.watch.setVisible(bool(G.VIDEOS.get(pid)))
        page_id = page['page']
        self.open_btn.setVisible(
            bool(page_id) and page_id != 'home' and pid != 'end')
        if page_id in PAGE_NAMES:
            self.open_btn.setText(f'Open {PAGE_NAMES[page_id]}')
        self.back.setVisible(self.index > 0)
        if pid == 'welcome':
            self.next.setText(lang.T('Start'))
            return
        if pid == 'end':
            self.next.setText(lang.T('Finish'))
            return
        self.next.setText(lang.T('Next'))

    def open_video(self):
        url = G.VIDEOS.get(PAGES[self.index]['id'])
        if url:
            webbrowser.open(url)

    def open_page(self):
        page = PAGES[self.index]['page']
        if page:
            self.go(page)
            if PAGES[self.index]['id'] == 'phone':
                win = self.window()
                if hasattr(win, 'raid'):
                    win.raid.go_tab(1)
