import os
import subprocess
import time
from datetime import datetime, timezone

from PySide6.QtCore import Qt, QRectF, Signal, QPointF, QUrl
from PySide6.QtGui import QColor, QPen, QFontMetricsF, QDesktopServices
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QStackedWidget,
    QScrollArea,
    QFrame,
    QMenu,
    QInputDialog,
)

import theme as th
import states as S
from widgets import (
    painter,
    draw_text,
    SubTabs,
    label,
    GroupBox,
    CheckRow,
    Row,
    button,
    FilterTabs,
    Segmented,
    search_field,
)
from launderpage import columns

POP_COLOR = {
    'Low': '#5BD68A',
    'Medium': '#F2A93B',
    'Large': '#EF5350',
    'High': '#EF5350',
    'Full': '#E5484D',
}
POP_FRESH = 3600
COLS_ALL = [
    ('id', 'ID', 0.13),
    ('name', 'NAME', 0.22),
    ('pop', 'POPULATION', 0.16),
    ('age', 'AGE', 0.11),
    ('raid', 'RAID IN', 0.15),
    ('sure', 'SURE', 0.1),
    ('status', '', 0.13),
]


def cols_for(sure):
    cols = [c for c in COLS_ALL if sure or c[0] != 'sure']
    total = sum(c[2] for c in cols)
    return [(c[0], c[1], c[2] / total) for c in cols]


def col_x(W, cols, pad=12):
    out = {}
    x = pad
    usable = W - 2 * pad
    for key, _title, frac in cols:
        w = usable * frac
        out[key] = (x, w)
        x += w
    return out


class StatesHero(QWidget):
    def __init__(self):
        super().__init__()
        self.cols = None
        self.setFixedHeight(118)

    def set_cols(self, cols, tips):
        self.cols = cols
        self.setToolTip(
            '<qt>' + '<br>'.join(t for t in tips if t) + '</qt>'
            if any(tips) else ''
        )
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        h = self.height()
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, h - 1), th.mr(4), th.mr(4))
        if not self.cols:
            return None
        x0 = 18
        usable = w - 2 * x0
        x = x0
        f_small = th.font(10.5, 'semibold')
        f_main = th.font(12, 'semibold')
        f_sub = th.font(11.5)
        for idx, (key, title, value, value_color, sub, sub_color) in enumerate(self.cols):
            cw = usable / 3
            if idx:
                p.fillRect(QRectF(x - 14, 16, 1, h - 32), QColor(th.LINE))
            draw_text(p, x, 22, key, f_small, th.MUTE)
            fm = QFontMetricsF(f_main)
            draw_text(
                p, x, 42,
                fm.elidedText(title, Qt.ElideRight, cw - 18),
                f_main, th.TEXT,
            )
            val_font = th.font(24, 'semibold', mono=True)
            while (
                QFontMetricsF(val_font).horizontalAdvance(value) > cw - 18
                and val_font.pointSizeF() > 13
            ):
                val_font = th.font(val_font.pointSizeF() - 1, 'semibold', mono=True)
            draw_text(p, x, 70, value, val_font, value_color)
            draw_text(
                p, x, 96,
                QFontMetricsF(f_sub).elidedText(sub, Qt.ElideRight, cw - 16),
                f_sub, sub_color,
            )
            x += cw
        return None


class TableHead(QWidget):
    sort_changed = Signal(str)

    def __init__(self):
        super().__init__()
        self.cols = cols_for(True)
        self.sort, self.desc = 'age', False
        self.setFixedHeight(24)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        bounds = col_x(self.width() - 10, self.cols)
        for key, (x, w) in bounds.items():
            if x - 4 <= e.position().x() < x + w:
                if key in ('sure', 'status'):
                    continue
                if self.sort == key:
                    self.desc = not self.desc
                else:
                    self.sort, self.desc = key, key == 'pop'
                self.update()
                self.sort_changed.emit(key)
                return None
        return None

    def paintEvent(self, e):
        p = painter(self)
        f = th.font(10, 'semibold')
        bounds = col_x(self.width() - 10, self.cols)
        for key, title, _frac in self.cols:
            x = bounds[key][0]
            active = key == self.sort
            adv = draw_text(p, x, 12, title, f, th.TEXT if active else th.MUTE)
            if not active:
                continue
            draw_text(
                p, x + adv + 4, 12,
                '▾' if self.desc else '▴',
                th.font(9), th.page_color('states'),
            )
        p.fillRect(
            QRectF(0, self.height() - 1, self.width() - 10, 1),
            QColor(th.LINE),
        )
        return None


class StatesTable(QWidget):
    row_clicked = Signal(str, object)
    RH = 32

    def __init__(self):
        super().__init__()
        self.rows = []
        self.cols = cols_for(True)
        self.now = time.time()
        self.hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def set_rows(self, rows, now, cols):
        self.rows, self.now, self.cols = rows, now, cols
        self.setFixedHeight(max(1, len(rows)) * self.RH + 4)
        self.update()

    def index_at(self, pos):
        idx = int(pos.y() // self.RH)
        if 0 <= idx < len(self.rows):
            return idx
        return -1

    def mouseMoveEvent(self, e):
        idx = self.index_at(e.position())
        if idx != self.hover:
            old = self.hover
            self.hover = idx
            for row in (old, idx):
                if row >= 0:
                    self.update(0, row * self.RH, self.width(), self.RH)
        if idx >= 0:
            self.setToolTip(self.tip(self.rows[idx]))
            return None
        self.setToolTip('')
        return None

    def leaveEvent(self, e):
        if self.hover >= 0:
            self.update(0, self.hover * self.RH, self.width(), self.RH)
        self.hover = -1
        return None

    def mousePressEvent(self, e):
        idx = self.index_at(e.position())
        if idx >= 0:
            self.row_clicked.emit(
                self.rows[idx]['id'],
                e.globalPosition().toPoint(),
            )
            return None
        return None

    def tip(self, r):
        hint_key = 'hint'
        now = self.now
        parts = [f'<b>{r["id"]}</b> {r["name"]}']
        if r['opened'] is not None:
            exact = r['err'] is not None and r['err'] <= S.EXACT / 2
            parts.append(
                f'Opened {S.when(r["opened"], now)}'
                + ('' if exact else f' ({S.fmt_err(r["err"])})')
            )
            parts.append(f'Federal Raid {S.when(r["raid"], now)}')
            if r[hint_key]:
                parts.append(
                    f'Most likely opened at {S.when(r[hint_key], now)}, '
                    f'the daily new-server time'
                )
        else:
            parts.append(
                "RUNKIT hasn't read its LIFETIME yet: open State Selection again to get its age"
            )
        if r['pop']:
            parts.append(
                f'Population in game: <b>{r["pop"]}</b>'
                + (f' ({S.ago(r["pop_at"], now)})' if r['pop_at'] else '')
            )
            if r['pop_at'] and now - r['pop_at'] > POP_FRESH:
                parts.append('That is over an hour old: it may have changed since')
            prev = [p for p in r['pops'] if p[1] != r['pop']]
            if prev:
                parts.append(
                    f'Before that: {prev[-1][1]} ({S.when(prev[-1][0], now)})'
                )
        else:
            parts.append(
                "Population: not seen yet. It shows once this server is on your screen in the game's server list (State Selection)"
            )
        if r['tab']:
            parts.append(f'Tab: {r["tab"]}')
        parts.append(
            f'Server data: {S.FEED_NAME}'
            if r['src'] == 'tracker'
            else (f'Read on screen {S.ago(r["seen"], now)}' if r['seen'] else '')
        )
        parts.append('Click: this is my server / forget it')
        return '<qt>' + '<br>'.join(x for x in parts if x) + '</qt>'

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        bounds = col_x(w, self.cols)
        f_id = th.font(12, mono=True)
        f_name = th.font(12)
        f_text = th.font(11)
        accent = th.page_color('states')
        first = max(0, int(e.rect().top() // self.RH))
        last = min(len(self.rows), int(e.rect().bottom() // self.RH) + 1)
        for idx in range(first, last):
            row = self.rows[idx]
            y0 = idx * self.RH
            rect = QRectF(0, y0 + 1, w, self.RH - 2)
            if idx == self.hover:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.HOVER))
                p.drawRoundedRect(rect, th.mr(3), th.mr(3))
            if row['mine']:
                p.fillRect(
                    QRectF(0, y0 + 6, 3, self.RH - 12),
                    QColor(accent),
                )
            mid = y0 + self.RH / 2
            draw_text(p, bounds['id'][0], mid, row['id'], f_id, th.TEXT)
            nx, nw = bounds['name']
            name = row['name']
            if row['mine']:
                badge = 'YOURS'
                badge_font = th.font(9.5, 'semibold')
                badge_w = QFontMetricsF(badge_font).horizontalAdvance(badge) + 10
                shown = QFontMetricsF(f_name).elidedText(
                    name, Qt.ElideRight, nw - badge_w - 16
                )
                adv = draw_text(
                    p, nx, mid, shown, f_name,
                    th.TEXT if row['name'] else th.MUTE,
                )
                self.pill(p, nx + adv + 6, mid, badge, accent, badge_font)
            elif name:
                draw_text(
                    p, nx, mid,
                    QFontMetricsF(f_name).elidedText(name, Qt.ElideRight, nw - 10),
                    f_name, th.TEXT,
                )
            px = bounds['pop'][0]
            if row['pop']:
                stale = (
                    row['pop_at'] is not None
                    and self.now - row['pop_at'] > POP_FRESH
                )
                color = th.col(
                    POP_COLOR.get(row['pop'], th.DIM),
                    0.45 if stale else 1.0,
                )
                level = S.POP_ORDER.get(row['pop'], 0)
                p.setPen(Qt.NoPen)
                for i in range(3):
                    p.setBrush(color if i < min(level, 3) else QColor(th.LINE))
                    p.drawEllipse(QPointF(px + 3 + i * 9, mid), 3, 3)
                adv = draw_text(p, px + 30, mid, row['pop'], f_text, color)
                if stale:
                    draw_text(
                        p, px + 30 + adv + 6, mid,
                        S.fmt_age(self.now - row['pop_at']),
                        f_text, th.MUTE,
                    )
            else:
                draw_text(p, px, mid, '-', f_text, th.MUTE)
            if row['age'] is not None:
                draw_text(
                    p, bounds['age'][0], mid,
                    S.fmt_age(row['age']),
                    f_name, th.DIM,
                )
                left = row['left']
                if left < 3600:
                    left_color = th.RED
                elif left < 86400:
                    left_color = th.page_color('launder')
                else:
                    left_color = th.TEXT
                draw_text(
                    p, bounds['raid'][0], mid,
                    'raided' if left <= 0 else S.fmt_left(left),
                    f_name,
                    th.MUTE if left <= 0 else left_color,
                )
            elif 'sure' in bounds:
                err_text = S.fmt_err(row['err'])
                is_exact = err_text == 'exact'
                self.pill(
                    p, bounds['sure'][0], mid, err_text,
                    th.GREEN if is_exact else th.DIM,
                    th.font(10.5, 'semibold' if is_exact else 'regular'),
                )
            else:
                draw_text(p, bounds['age'][0], mid, '-', f_name, th.MUTE)
                draw_text(
                    p, bounds['raid'][0], mid, 'no age yet',
                    f_text, th.MUTE,
                )
            sx = bounds['status'][0]
            if row['full']:
                self.pill(
                    p, sx, mid, 'FULL', th.RED, th.font(9.5, 'semibold')
                )
            elif row['new']:
                self.pill(
                    p, sx, mid, 'NEW', th.GREEN, th.font(9.5, 'semibold')
                )
            elif row['src'] != 'tracker' and row['seen']:
                draw_text(p, sx, mid, S.ago(row['seen'], self.now), f_text, th.MUTE)
            if idx < len(self.rows) - 1:
                p.fillRect(
                    QRectF(8, y0 + self.RH - 0.5, w - 16, 1),
                    QColor(th.LINE),
                )
        return None

    @staticmethod
    def pill(p, x, mid, text, color, f):
        base = color
        w = QFontMetricsF(f).horizontalAdvance(text) + 12
        rect = QRectF(x, mid - 9, w, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(th.col(base, 0.16))
        p.drawRoundedRect(rect, 9, 9)
        draw_text(p, x + 6, mid, text, f, base)
        return w


class EmptyStates(QWidget):
    def __init__(self):
        super().__init__()
        self.searching = False
        self.setMinimumHeight(150)

    def paintEvent(self, e):
        p = painter(self)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        p.setPen(QPen(QColor(th.LINE2), 1, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect, th.mr(4), th.mr(4))
        cx = rect.center().x()
        cy = rect.center().y()
        if self.searching:
            lines = [
                'No server matches that',
                'Search by the ID (48686) or the name (Los Sol).',
                '',
            ]
        else:
            lines = [
                'No servers yet',
                'Turn on the full list in Settings, or open State Selection in game:',
                'RUNKIT reads every server on the screen.',
            ]
        fonts = [th.font(14, 'semibold'), th.font(11.5), th.font(11.5)]
        colors = [th.DIM, th.MUTE, th.MUTE]
        y = cy - 22
        for text, font, color in zip(lines, fonts, colors):
            tw = QFontMetricsF(font).horizontalAdvance(text)
            draw_text(p, cx - tw / 2, y, text, font, color)
            y += 22
        return None


class StatesPage(QWidget):
    def __init__(self, ctx=None):
        super().__init__()
        self.ctx = ctx
        self.tab = None
        self.region = None
        self.header_action = button('Find my server', self.find_clicked)
        self.header_action.setMinimumWidth(112)
        self.header_action.setToolTip(
            '<qt>Click, then open the game menu (Esc): RUNKIT reads '
            '<b>SERVER: US-0 …</b> at the top of it and sets your server. '
            'It also does this by itself whenever you open the game menu.</qt>'
        )
        self.subtabs = SubTabs(['Servers', 'Settings'])
        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.subtabs.changed.connect(self.stack.setCurrentIndex)
        self.stack.addWidget(self.build_list())
        self.stack.addWidget(self.build_setup())

    @property
    def model(self):
        return getattr(self.ctx, 'states', None)

    def build_list(self):
        transparent = 'background:transparent;'
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(16, 14, 16, 12)
        outer.setSpacing(10)
        self.hero = StatesHero()
        outer.addWidget(self.hero)
        filters_row = QHBoxLayout()
        filters_row.setSpacing(10)
        self.filters = FilterTabs([('All', 0)])
        self.filters.changed.connect(self.pick_tab)
        filters_row.addWidget(self.filters, 1)
        self.region_seg = Segmented([
            S.REGION_NAMES['US'],
            S.REGION_NAMES['EU'],
        ])
        self.region_seg.changed.connect(self.pick_region)
        filters_row.addWidget(self.region_seg, 0, Qt.AlignVCenter)
        self.search = search_field('ID or name')
        self.search.setFixedWidth(150)
        self.search.textChanged.connect(lambda _: self.refresh())
        filters_row.addWidget(self.search, 0, Qt.AlignVCenter)
        outer.addLayout(filters_row)
        self.head = TableHead()
        cfg = self.ctx.cfg if self.ctx else {}
        if cfg.get('states_sort') in ('id', 'name', 'pop', 'age', 'raid'):
            self.head.sort = cfg['states_sort']
            self.head.desc = bool(cfg.get('states_desc', False))
        self.head.sort_changed.connect(self.sort_changed)
        table_layout = QVBoxLayout()
        table_layout.setSpacing(0)
        table_layout.addWidget(self.head)
        self.table = StatesTable()
        self.table.row_clicked.connect(self.row_menu)
        holder = QWidget()
        holder.setStyleSheet(transparent)
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 0, 10, 0)
        inner.setSpacing(0)
        inner.addWidget(self.table)
        inner.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidget(holder)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet('QScrollArea{background:transparent;}')
        self.scroll.viewport().setStyleSheet(transparent)
        table_layout.addWidget(self.scroll, 1)
        outer.addLayout(table_layout, 1)
        self.empty = EmptyStates()
        outer.addWidget(self.empty, 1)
        self.foot = label('', 10.5, th.MUTE)
        self.foot.setTextFormat(Qt.RichText)
        self.foot.linkActivated.connect(
            lambda url: QDesktopServices.openUrl(QUrl(url))
        )
        self.foot.setToolTip(
            "<qt>The full list, every Fresh Fish and Seasoned server in Europe "
            "and North America with its name, population and exact opening time, "
            "comes from metaforge.app (updated every 10 minutes). When the game's "
            "own server list is on your screen, RUNKIT also reads it, so what you "
            "see in game wins until the next update. RUNKIT never talks to the "
            "game's servers.</qt>"
        )
        outer.addWidget(self.foot)
        return page

    def build_setup(self):
        key_snaps = 'states_snaps'
        key_menu = 'states_menu'
        key_scroll = 'states_autoscroll'
        key_read = 'states_read'
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 14, 16, 16)
        left, right = columns(layout)
        cfg = self.ctx.cfg if self.ctx else {}

        box = GroupBox(
            'Where the list comes from',
            tip="<qt>When the State Selection screen is up, RUNKIT reads the list "
                "off the screen with Windows' own text reader every few seconds. "
                "It only checks a corner of the screen for the title until then. "
                "Nothing touches the game.</qt>",
        )
        row = box.add(CheckRow(
            'Read State Selection when it is on screen',
            cfg.get(key_read, True),
        ))
        row.toggled.connect(lambda val: self.ctx.set(key_read, val))
        row = box.add(CheckRow(
            'Scroll the server list for me',
            cfg.get(key_scroll, False),
        ))
        row.setToolTip(
            "<qt><b>Scroll the server list for me</b><br>When ROB RUN's server "
            "list is open and your mouse rests over it for a second, RUNKIT turns "
            "the mouse wheel for you, top to bottom, so it reads every name and "
            "population (under a minute a tab).<br><br>Mouse wheel only: it never "
            "moves the cursor, clicks or presses keys, and only while ROB RUN is "
            "in front. Move the mouse or press anything and it stops.</qt>"
        )
        row.toggled.connect(lambda val: self.ctx.set(key_scroll, val))
        row = box.add(CheckRow(
            'Read my server from the game menu (Esc)',
            cfg.get(key_menu, True),
        ))
        row.setToolTip(
            "<qt>When the game menu is open, RUNKIT reads <b>SERVER: US-0 …</b> "
            "under your name and sets your server. A pixel check of the menu's "
            "lime strip first, so it costs nothing in play.</qt>"
        )
        row.toggled.connect(lambda val: self.ctx.set(key_menu, val))
        row = box.add(CheckRow(
            'Get the full server list online',
            cfg.get('states_online', True),
        ))
        row.setToolTip(
            '<qt>Downloads the full server list (every Fresh Fish and Seasoned '
            "server with its name, population and exact opening time, from "
            'metaforge.app) when RUNKIT starts and every 2 minutes while this '
            'page is open. Turn it off and the page only shows what RUNKIT reads '
            'on your screen.</qt>'
        )
        row.toggled.connect(lambda val: self.ctx.set('states_online', val))
        row = box.add(CheckRow(
            'Keep a few pictures to tune the reader',
            cfg.get(key_snaps, True),
        ))
        row.toggled.connect(lambda val: self.ctx.set(key_snaps, val))
        self.read_label = label('not yet', 11, th.DIM, mono=True)
        box.add(Row('Last read', self.read_label))
        box.add(button('Open the pictures folder', self.open_snaps))
        left.addWidget(box)

        box = GroupBox(
            'Alerts',
            tip='Pop-ups show in the top right of the game. Counted from the '
                'earliest the raid can be, so they never come late.',
        )
        for key, text, default in (
            ('states_alert_hour', 'My server: 1 hour before the Federal Raid', True),
            ('states_alert_ten', 'My server: 10 minutes before', True),
            ('states_alert_new', 'Daily new servers in my region: 10 min before', False),
        ):
            row = box.add(CheckRow(text, cfg.get(key, default)))
            row.toggled.connect(
                lambda val, key=key: self.ctx.set(key, val)
            )
        left.addWidget(box)
        left.addStretch(1)

        box = GroupBox(
            'Daily new servers',
            tip="<qt>Every day at this time two new servers open in each region, "
                "one Fresh Fish and one Seasoned. More open at any time of day as "
                "needed. Change the time here if the game's calendar says "
                "otherwise.</qt>",
        )
        self.slot_btns = {}
        for region in ('US', 'EU'):
            btn = button('', lambda _=False, region=region: self.edit_slot(region))
            btn.setMinimumWidth(110)
            self.slot_btns[region] = btn
            box.add(Row(S.REGION_NAMES[region], btn))
        right.addWidget(box)

        box = GroupBox('How wipes work', 8)
        box.add(label(
            "Every server is wiped by the Federal Raid exactly 7 days after it "
            "opened; there is no shared wipe day. The full list gives each Fresh "
            "Fish and Seasoned server's real opening time, so every countdown is "
            "exact. Names and population only show in game: scroll State "
            "Selection and RUNKIT reads them. Open the game menu (Esc) and it "
            "reads your SERVER: line to know your server.",
            11.5, th.DIM, wrap=True,
        ))
        right.addWidget(box)
        right.addStretch(1)
        return page

    def pick_tab(self, i):
        items = self.filters.items
        self.tab = None if i == 0 else items[i][0]
        self.refresh()

    def sort_changed(self, key):
        self.ctx.set('states_sort', self.head.sort)
        self.ctx.set('states_desc', self.head.desc)
        self.refresh()

    def find_clicked(self):
        if self.ctx and hasattr(self.ctx, 'states_find'):
            self.ctx.states_find()
            return None
        return None

    def sync_find(self):
        watch = getattr(self.ctx, 'states_watch', None)
        armed = watch.armed() if isinstance(watch, S.StatesWatch) else False
        if armed:
            self.header_action.setText('Open game menu…')
            return None
        self.header_action.setText('Find my server')
        return None

    def pick_region(self, i):
        self.region = ('US', 'EU')[i]
        self.tab = None
        self.refresh()

    def row_menu(self, sid, pos):
        model = self.model
        if model is None:
            return None
        st = model.d['states'].get(sid)
        if not st:
            return None
        menu = QMenu(self)
        menu.addAction(f'{sid}  {st.get("name") or ""}'.strip()).setEnabled(False)
        menu.addSeparator()
        is_mine = model.d['mine'] == sid
        act_toggle = menu.addAction(
            'Not my server' if is_mine else 'This is my server'
        )
        menu.addSeparator()
        act_forget = menu.addAction('Forget this server')
        chosen = menu.exec(pos)
        if chosen is act_toggle:
            model.set_mine(None if is_mine else sid, 'hand')
        elif chosen is act_forget:
            model.forget(sid)
        self.refresh()
        return None

    def edit_slot(self, region):
        model = self.model
        if model is None:
            return None
        slot = model.d['slots'].get(region, S.SLOTS[region])
        current = time.strftime(
            '%I:%M %p',
            time.localtime(self.slot_today(slot)),
        ).lstrip('0')
        text, ok = QInputDialog.getText(
            self,
            'New server time',
            f'When does a new {S.REGION_NAMES[region]} server open (your time)?',
            text=current,
        )
        if not ok:
            return None
        parsed = parse_clock(text)
        if parsed is None:
            return None
        local = datetime.now().astimezone().replace(
            hour=parsed[0], minute=parsed[1], second=0, microsecond=0
        )
        utc = local.astimezone(timezone.utc)
        model.d['slots'][region] = [utc.hour, utc.minute]
        model.save()
        self.refresh()
        return None

    @staticmethod
    def slot_today(hm):
        return datetime.now(timezone.utc).replace(
            hour=hm[0], minute=hm[1], second=0, microsecond=0
        ).timestamp()

    def open_snaps(self):
        os.makedirs(S.SNAPS, exist_ok=True)
        subprocess.Popen(['explorer', S.SNAPS])
        return None

    def refresh(self):
        model = self.model
        if model is None:
            return None
        self.sync_find()
        now = time.time()
        if self.region is None:
            self.region = model.region()
        self.region_seg.setIndex(0 if self.region == 'US' else 1)
        self.region_seg.setVisible(
            len(model.regions()) > 1 or self.region not in model.regions()
        )
        all_rows = model.rows(None, now, self.region)
        tabs = model.tab_names(self.region)
        if self.tab not in tabs:
            self.tab = None
        counts = {
            tab: sum(1 for r in all_rows if r['tab'] == tab)
            for tab in tabs
        }
        items = [('All', len(all_rows))] + [(tab, counts[tab]) for tab in tabs]
        index = 0 if self.tab is None else tabs.index(self.tab) + 1
        if items != self.filters.items or index != self.filters.index:
            self.filters.items = items
            self.filters.index = index
            self.filters.update()
        rows = model.rows(self.tab, now, self.region, self.search.text())
        sort_key = self.head.sort
        desc = self.head.desc
        if sort_key != 'raid' or desc:
            sorters = {
                'id': lambda r: (
                    r['region'],
                    int(r['id'].split()[-1])
                    if r['id'].split()[-1].isdigit() else 0,
                ),
                'name': lambda r: r['name'].lower() or None,
                'pop': lambda r: (
                    (S.POP_ORDER.get(r['pop'], 0), r['pop_at'] or 0)
                    if r['pop'] else None
                ),
                'age': lambda r: r['age'],
                'raid': lambda r: r['raid'],
            }
            keyfn = sorters[sort_key]
            valid = [r for r in rows if keyfn(r) is not None]
            valid.sort(key=lambda r: (keyfn(r), r['id']), reverse=desc)
            rows = valid + [r for r in rows if keyfn(r) is None]
        show_sure = any(
            r['err'] is not None and r['err'] > S.EXACT / 2
            for r in rows
        )
        cols = cols_for(show_sure)
        if cols != self.head.cols:
            self.head.cols = cols
            self.head.update()
        self.table.set_rows(rows, now, cols)
        has_rows = bool(rows)
        self.scroll.setVisible(has_rows)
        self.head.setVisible(has_rows)
        self.empty.setVisible(not has_rows)
        searching_now = bool(self.search.text().strip()) and bool(all_rows)
        if self.empty.searching != searching_now:
            self.empty.searching = not self.empty.searching
            self.empty.update()
        mine_rows = (
            model.rows(None, now, None, model.d['mine'])
            if model.d['mine'] else []
        )
        self.hero.set_cols(*self.hero_cols(
            model,
            mine_rows,
            model.rows(self.tab, now, self.region),
            now,
        ))
        tracker = model.d.get('tracker') or {}
        last_read = model.d.get('last_read')
        foot = []
        named, total = model.names_known(self.region)
        fresh_pops = model.pops_known(self.region, now, POP_FRESH)
        if total:
            foot.append(
                f"<span style='color:{th.DIM}'>names {named}/{total}  ·  "
                f'population {fresh_pops} fresh</span>'
            )
        updated = (tracker.get('updated') or {}).get(self.region)
        if updated and self.ctx.cfg.get('states_online', True):
            stale = now - updated > S.FEED_STALE
            foot.append(
                f"<span style='color:{th.RED if stale else th.MUTE}'>"
                f'list updated {S.ago(updated, now)}</span>'
            )
            if tracker.get('source') == S.FEED_NAME:
                foot.append(
                    f"<span style='color:{th.MUTE}'>Server data: </span>"
                    f"<a href='{S.FEED_SITE}' style='color:{th.DIM}'>"
                    f'{S.FEED_NAME}</a>'
                )
        else:
            foot.append(
                f'last read on screen '
                f'{S.ago(last_read, now) if last_read else "never"}'
            )
        if (
            not show_sure
            and rows
            and any(r['err'] is not None for r in rows)
            and named == total
        ):
            foot.append('all times exact')
        self.foot.setText('  ·  '.join(foot))
        if hasattr(self, 'read_label'):
            self.read_label.setText(
                S.ago(last_read, now) if last_read else 'not yet'
            )
            for region, btn in self.slot_btns.items():
                slot = model.d['slots'].get(region, S.SLOTS[region])
                btn.setText(
                    time.strftime(
                        '%I:%M %p',
                        time.localtime(self.slot_today(slot)),
                    ).lstrip('0')
                )
        return None

    def hero_cols(self, m, allrows, rows, now):
        next_raid_title = 'NEXT RAID'
        mine_title = 'YOUR SERVER'
        accent = th.page_color('states')
        tips = []
        mine = next((r for r in allrows if r['mine']), None)
        if mine and mine['left'] is not None:
            left = mine['left']
            color = th.RED if left < 3600 else accent
            col_mine = (
                mine_title,
                f'{mine["id"]}  {mine["name"]}'.strip(),
                'raided' if left <= 0 else (
                    S.fmt_left(left) if left < 86400 else S.fmt_clock_long(left)
                ),
                color,
                f'raid {S.when(mine["raid"], now)}  ·  {S.fmt_err(mine["err"])}',
                th.DIM,
            )
            tips.append(f'Your server opened {S.when(mine["opened"], now)}')
        elif mine:
            col_mine = (
                mine_title,
                f'{mine["id"]}  {mine["name"]}'.strip(),
                'no age yet',
                th.MUTE,
                'open State Selection to read it',
                th.DIM,
            )
        else:
            col_mine = (
                mine_title,
                'not known yet',
                '-',
                th.MUTE,
                'open the game menu (Esc) to set it',
                th.DIM,
            )
        upcoming = [
            r for r in rows
            if r['left'] is not None and r['left'] > 0
        ]
        if upcoming:
            row = upcoming[0]
            col_raid = (
                next_raid_title + (
                    f'  ·  {self.tab.upper()}' if self.tab else ''
                ),
                f'{row["id"]}  {row["name"]}'.strip(),
                S.fmt_left(row['left']) if row['left'] < 86400
                else S.fmt_clock_long(row['left']),
                th.RED if row['left'] < 3600 else th.TEXT,
                f'at {S.when(row["raid"], now)}  ·  {S.fmt_err(row["err"])}',
                th.DIM,
            )
        else:
            col_raid = (
                next_raid_title,
                'no servers with an age yet',
                '-',
                th.MUTE,
                'open State Selection in game',
                th.DIM,
            )
        region = self.region or m.region()
        region_name = S.REGION_NAMES.get(region, region)
        next_slot = m.next_slot(region, now)
        per_day = 1 if self.tab else 2
        slot_time = (
            time.strftime('%I:%M %p', time.localtime(next_slot)).lstrip('0')
            if next_slot else ''
        )
        fresh = [
            r for r in rows
            if r['opened'] is not None and r['age'] >= 0
        ]
        if fresh:
            newest = max(fresh, key=lambda r: r['opened'])
            age = newest['age']
            col_new = (
                'NEWEST SERVER' + (
                    f'  ·  {self.tab.upper()}' if self.tab else ''
                ),
                f'{newest["id"]}  {newest["name"]}'.strip(),
                S.fmt_left(age) if age < 86400 else S.fmt_clock_long(age),
                th.GREEN if age < 3600 else th.TEXT,
                f'opened {S.when(newest["opened"], now)}' + (
                    f'  ·  +{per_day} at {slot_time}' if next_slot else ''
                ),
                th.DIM,
            )
            count = sum(1 for r in fresh if r['age'] < 86400)
            tips.append(
                f'{count} new {region_name} server'
                f'{"s" if count != 1 else ""} opened in the last 24 hours.'
            )
        else:
            col_new = (
                'NEXT NEW SERVERS',
                region_name,
                S.fmt_left(next_slot - now) if next_slot else '-',
                th.TEXT,
                f'{per_day} open at {S.when(next_slot, now)}' if next_slot else '',
                th.DIM,
            )
            if next_slot:
                tips.append(
                    f'Every day at {slot_time} two {region_name} servers open '
                    f'(one Fresh Fish, one Seasoned). The rest open at any time '
                    f'of day, so check back often.'
                )
        return [col_mine, col_raid, col_new], tips


def parse_clock(text):
    import re
    s = (text or '').strip().lower().replace('.', '')
    m = re.fullmatch(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', s)
    if not m:
        return None
    hour = int(m.group(1))
    minute = int(m.group(2) or 0)
    if m.group(3):
        if not (1 <= hour <= 12):
            return None
        hour = hour % 12 + (12 if m.group(3) == 'pm' else 0)
    if hour > 23 or minute > 59:
        return None
    return hour, minute
