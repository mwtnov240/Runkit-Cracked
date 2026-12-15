import math
import os
import time
from PySide6.QtCore import Qt, QRectF, QTimer, Signal
from PySide6.QtGui import QColor, QPen, QPainterPath, QPixmap, QFontMetricsF, QRadialGradient, QLinearGradient
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QGridLayout, QStackedWidget, QSizePolicy, QFileDialog, QScrollArea, QFrame
import sound
import edition as E
import lang
from vippage import VipPage, VipStrip, VipPill, vip_chip, GOLD
from settings_search import Finder
if E.VIP:
    import benches
    from benchpage import BenchPage
    from growpage import GrowPage, fmt_left
    from raidpage import RaidPage
import icons
import theme as th
import cargo
import gamescreen
from cardview import Card, key_pixmap
from config import SECTIONS
from cargopage import CargoPage
from launderpage import LaunderPage
from statespage import StatesPage
from guidepage import GuidePage, SetupStrip, HelpDot
import guide as G
import launder as LD
from colorpick import pick_colors
from overlays import paint_pop
from widgets import painter, label, CheckRow, Slider, Segmented, KeyBind, Row, GroupBox, button, search_field, Dropdown, SideTab, Wordmark, CloseButton, SubTabs, FilterTabs, KeyTile, Swatches, CardView, IconChip, draw_text, rarity_grid, fill_rarity_grid, confirm

VERSION = '0.1.0'
TYPES = [
    ('All', None),
    ('Room', 'Room Key'),
    ('Safe', 'Safe Key'),
    ('Keycard', 'Keycard'),
    ('ID card', 'ID Card'),
    ('Bank', ('Tool', 'Deposit Keys', 'Deposit Keys (filling)')),
]
PREVIEW_KEYS = ['vip_key_4', 'vip_key_2', 'room_key_6', 'room_key_1', 'safe_key_10']
PREVIEW_CARGO = ['golden-statue', 'expensive-safe', 'valuable-cargo', 'perfect-powder-bag']


def preview_items(ctx, recent=True):
    items = [('key', k, None) for k in PREVIEW_KEYS if k in ctx.keys]
    items += [('cargo', k, None, None, True) for k in PREVIEW_CARGO if k in cargo.BY_ID]
    if recent:
        return items + list(ctx.recent_items())
    return items + []


def preview_title(ctx, it):
    if it[0] == 'key':
        info = ctx.keys[it[1]]
        title = f"{ctx.short_name(it[1])} · {info.get('type', 'Key')}"
    else:
        title = cargo.BY_ID[it[1]]['name']
    if it[2] is None:
        return title
    return f"{title} · seen {ago(it[2])}"


HOTKEYS = [
    ('menu_key', 'Open or close this menu'),
    ('toggle_key', 'All hover cards on / off'),
    ('key_cards_key', 'Key cards on / off'),
    ('cargo_cards_key', 'Cargo cards on / off'),
    ('grow_key', 'Open Grow Timers'),
    ('bench_key', 'Open Workbenches'),
    ('launder_key', 'Open Laundering'),
    ('states_key', 'Open Servers'),
    ('quit_key', 'Quit RUNKIT'),
]


class PreviewNav(QWidget):
    changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.idx = 0
        self.items = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.lbl = label('', 11.5, th.DIM)
        lay.addWidget(self.lbl, 1)
        self.count = label('', 10.5, th.MUTE, mono=True)
        lay.addWidget(self.count)
        lay.addSpacing(4)
        for text, d in (('‹', -1), ('›', 1)):
            b = button(text, lambda _=False, d=d: self.step(d))
            b.setFixedWidth(30)
            lay.addWidget(b)

    def step(self, d):
        if self.items:
            self.idx = (self.idx + d) % len(self.items)
            self.changed.emit()
            return

    def current(self):
        self.items = preview_items(self.ctx)
        if not self.items:
            return None
        self.idx = min(self.idx, len(self.items) - 1)
        it = self.items[self.idx]
        self.lbl.setText(preview_title(self.ctx, it))
        self.count.setText(f"{self.idx + 1}/{len(self.items)}")
        return it


def ago(ts):
    d = int(time.time() - ts)
    if d < 60:
        return 'just now'
    if d < 3600:
        return f"{d // 60} min ago"
    return f"{d // 3600} h ago"


def columns(parent, top=14):
    lay = QHBoxLayout(parent)
    lay.setContentsMargins(16, top, 16, 16)
    lay.setSpacing(14)
    out = []
    for _ in range(2):
        col = QVBoxLayout()
        col.setSpacing(14)
        lay.addLayout(col, 1)
        out.append(col)
    return out


def wheel_scroll(w, bar=True):
    area = QScrollArea()
    area.setWidget(w)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if bar else Qt.ScrollBarAlwaysOff)
    area.setAutoFillBackground(False)
    area.viewport().setAutoFillBackground(False)
    w.setAutoFillBackground(False)
    w.setMinimumWidth(1)
    area.setMinimumHeight(0)
    return area


class PageStack(QStackedWidget):
    def __init__(self):
        super().__init__()
        self.wraps = {}

    def add_page(self, w):
        wrap = wheel_scroll(w)
        self.wraps[w] = wrap
        self.addWidget(wrap)

    def setCurrentWidget(self, w):
        super().setCurrentWidget(self.wraps.get(w, w))

    def currentWidget(self):
        w = super().currentWidget()
        if w is not None and w in self.wraps.values():
            return w.widget()
        return w


class SideHeader(QWidget):
    def __init__(self, text):
        super().__init__()
        self.text = text.upper()
        self.compact = False
        self.f = th.font(10.5, 'semibold', ls=8)
        self.setFixedHeight(24)

    def paintEvent(self, e):
        p = painter(self)
        if self.compact:
            p.fillRect(QRectF(20, self.height() - 12, self.width() - 41, 1), QColor(th.LINE2))
            return
        x = 16
        if th.brand():
            cy = self.height() - 11
            d = QRectF(16, cy - 4.5, 7, 9)
            p.fillPath(th.slant(d, 3), th.accent_brush(d, 'h'))
            x = 29
        draw_text(p, x, self.height() - 11, self.text, self.f, th.MUTE)


class Sidebar(QWidget):
    def __init__(self, on_tab):
        super().__init__()
        self.setFixedWidth(188)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 18, 1, 14)
        outer.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(16, 0, 16, 8)
        top.setSpacing(6)
        self.wordmark = Wordmark(21)
        top.addWidget(self.wordmark, 0, Qt.AlignBottom)
        self.mini = Wordmark(21, 'R')
        self.mini.hide()
        top.addWidget(self.mini, 0, Qt.AlignBottom)
        self.ver = label('v0.1', 10, th.MUTE, mono=True)
        top.addWidget(self.ver, 0, Qt.AlignBottom)
        self.get_vip = None
        if not E.VIP:
            self.ver.hide()
            self.get_vip = VipPill()
            top.addWidget(self.get_vip, 0, Qt.AlignBottom)
        self.top = top
        top.addStretch(1)
        outer.addLayout(top)
        self.tabs = {}
        self.heads = []
        outer.addSpacing(2)
        nav = QWidget()
        nav_lay = QVBoxLayout(nav)
        nav_lay.setContentsMargins(0, 0, 0, 0)
        nav_lay.setSpacing(0)
        rows = [
            ('Home', 'home'),
            ('Loot',),
            ('Hover Cards', 'cards'),
            ('Keys', 'browser'),
            ('Cargo', 'cargo'),
            ('Base',),
            ('Grow Timers', 'grow'),
            ('Workbenches', 'bench'),
            ('Laundering', 'launder'),
            ('Raid Alarm', 'raid'),
            ('World',),
            ('Servers', 'states'),
            ('App',),
            ('Get started', 'guide'),
            ('Settings', 'settings'),
            None,
        ]
        for row in rows:
            if row is None:
                nav_lay.addStretch(1)
                continue
            if len(row) == 1:
                head = SideHeader(row[0])
                self.heads.append(head)
                nav_lay.addWidget(head)
                continue
            text, pid = row
            tab = SideTab(text, pid=pid)
            tab.vip = (not E.VIP) and pid in E.VIP_PAGES
            tab.clicked.connect(lambda pid=pid: on_tab(pid))
            self.tabs[pid] = tab
            nav_lay.addWidget(tab)
        outer.addWidget(wheel_scroll(nav, bar=False), 1)
        outer.addSpacing(10)
        foot = QVBoxLayout()
        foot.setContentsMargins(16, 0, 16, 0)
        foot.setSpacing(4)
        status = QHBoxLayout()
        status.setSpacing(7)
        self.dot = QWidget()
        self.dot.setFixedSize(6, 6)
        status.addWidget(self.dot, 0, Qt.AlignVCenter)
        self.game_label = label('ROB RUN not running', 12, th.DIM)
        status.addWidget(self.game_label)
        status.addStretch(1)
        foot.addLayout(status)
        self.res_label = label('', 10, th.MUTE, mono=True)
        foot.addWidget(self.res_label)
        outer.addLayout(foot)
        self.set_status(False, None)

    def set_active(self, pid):
        for p, tab in self.tabs.items():
            tab.set_active(p == pid)

    def set_compact(self, on):
        self.setFixedWidth(64 if on else 188)
        self.wordmark.setVisible(not on)
        self.ver.setVisible((not on) and self.get_vip is None)
        self.mini.setVisible(on)
        if self.get_vip is not None:
            self.get_vip.setVisible(not on)
        self.top.setContentsMargins(20 if on else 16, 0, 0 if on else 16, 8)
        for head in self.heads:
            head.compact = on
            head.update()
        for tab in self.tabs.values():
            tab.compact = on
            tab.setToolTip(tab.text() if on else '')
            tab.update()
        self.game_label.setVisible(not on)
        self.res_label.setVisible(not on)
        self.dot.setToolTip(self.game_label.text() if on else '')

    def set_status(self, running, size):
        self.dot.setStyleSheet(f"background:{th.GREEN if running else '#3A3C44'}; border-radius:3px;")
        self.game_label.setText('ROB RUN running' if running else 'ROB RUN not running')
        self.dot.setToolTip(self.game_label.text() if self.game_label.isHidden() else '')
        self.res_label.setText(f"{size[0]}×{size[1]}" if running and size else 'start the game first')

    def paintEvent(self, e):
        p = painter(self)
        p.fillRect(self.rect(), th.col(th.SIDE, 0.62) if th.brand() else QColor(th.SIDE))
        p.fillRect(QRectF(self.width() - 1, 0, 1, self.height()), QColor(th.LINE))


class Header(QWidget):
    def __init__(self, on_close):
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
        self.lay.addSpacing(6)
        self.sub_slot = QHBoxLayout()
        self.sub_slot.setSpacing(0)
        self.lay.addLayout(self.sub_slot)
        self.lay.addStretch(1)
        self.act_slot = QHBoxLayout()
        self.act_slot.setSpacing(6)
        self.lay.addLayout(self.act_slot)
        self.lay.addSpacing(4)
        close = CloseButton()
        close.clicked.connect(on_close)
        self.lay.addWidget(close)
        self.subs = []
        self.acts = []

    def set_action(self, w):
        for b in self.acts:
            b.setVisible(b is w)
        if w is not None and w not in self.acts:
            self.acts.append(w)
            self.act_slot.addWidget(w)
            w.show()

    def set_page(self, title, sub, pid=None):
        self.chip.set_pid(pid)
        f = th.font(15.5, 'bold' if th.brand() else 'semibold')
        f.setItalic(th.brand())
        self.title.setFont(f)
        self.title.setText(lang.T(title))
        self.help.set_tip(G.help_html(pid))
        for d in self.subs:
            d.setVisible(d is sub)
        if sub is not None and sub not in self.subs:
            self.subs.append(sub)
            self.sub_slot.addWidget(sub)
            sub.show()

    def paintEvent(self, e):
        p = painter(self)
        line = QRectF(0, self.height() - 1, self.width(), 1)
        p.fillRect(line, QColor(th.LINE))
        if th.brand():
            grad = QLinearGradient(line.topLeft(), line.topRight())
            c1 = th.accent()
            c2 = th.accent_end()
            c1.setAlphaF(0.75)
            c2.setAlphaF(0.0)
            grad.setColorAt(0, c1)
            grad.setColorAt(0.55, c2)
            p.fillRect(line, grad)


def switch_track(p, r, on, color):
    p.setPen(Qt.NoPen)
    if on:
        p.setBrush(th.accent_brush(r, 'h') if color is None else QColor(color))
    else:
        p.setBrush(QColor(th.SEG))
    p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
    d = r.height() - 6
    x = r.right() - 3 - d if on else r.x() + 3
    p.setBrush(QColor('#0E0F12') if on else QColor('#8B8F98'))
    p.drawEllipse(QRectF(x, r.y() + 3, d, d))


def keycap(p, x, y_mid, text, h=22):
    f = th.font(11, 'semibold', mono=True)
    w = QFontMetricsF(f).horizontalAdvance(text) + 14
    r = QRectF(x + 0.5, (y_mid - h / 2) + 0.5, w - 1, h - 1)
    p.setPen(QPen(QColor('#34363E'), 1))
    p.setBrush(QColor(th.FIELD))
    p.drawRoundedRect(r, th.mr(4), th.mr(4))
    p.fillRect(QRectF(r.x() + 3, r.bottom() - 2.5, r.width() - 6, 2), QColor(th.SIDE))
    p.setFont(f)
    p.setPen(QColor(th.TEXT))
    p.drawText(r.adjusted(0, -1, 0, -1), Qt.AlignCenter, lang.T(text))
    return w


class StatusStrip(QWidget):
    toggled = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(62)
        self.setMouseTracking(True)
        self.running, self.size_, self.on, self.bind = False, None, True, 'F8'
        self.hit = QRectF()

    def setChecked(self, v):
        self.on = bool(v)
        self.update()

    def mousePressEvent(self, e):
        if self.hit.contains(e.position()):
            self.on = not self.on
            self.update()
            self.toggled.emit(self.on)
            return

    def mouseMoveEvent(self, e):
        if self.hit.contains(e.position()):
            self.setCursor(Qt.PointingHandCursor)
            return
        self.setCursor(Qt.ArrowCursor)

    def paintEvent(self, e):
        p = painter(self)
        w, h = self.width(), self.height()
        r = QRectF(0.5, 0.5, w - 1, h - 1)
        p.setPen(QPen(QColor(th.LINE), 1))
        p.setBrush(QColor(th.TILE))
        p.drawRoundedRect(r, th.mr(9), th.mr(9))
        dot = QColor(th.GREEN if self.running else '#4A4D55')
        if self.running:
            p.setPen(Qt.NoPen)
            p.setBrush(th.col(th.GREEN, 0.18))
            p.drawEllipse(QRectF(14, h / 2 - 9, 18, 18))
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QRectF(19, h / 2 - 4, 8, 8))
        draw_text(p, 42, h / 2 - 9, 'ROB RUN', th.font(14.5, 'semibold'), th.TEXT)
        if self.running:
            status = f"running  ·  {self.size_[0]}×{self.size_[1]}" if self.size_ else 'running'
        else:
            status = 'not running'
        draw_text(p, 42, h / 2 + 10, status, th.font(11.5), th.GREEN if self.running else th.MUTE)
        track = QRectF(w - 16 - 44, h / 2 - 12, 44, 24)
        switch_track(p, track, self.on, None)
        f = th.font(13.5, 'semibold')
        lbl = 'Hover cards ' + ('on' if self.on else 'off')
        lw = QFontMetricsF(f).horizontalAdvance(lbl)
        x0 = track.x() - 12
        p.setFont(th.font(11, 'semibold', mono=True))
        kw = QFontMetricsF(th.font(11, 'semibold', mono=True)).horizontalAdvance(self.bind) + 14
        keycap(p, x0 - kw, h / 2, self.bind)
        draw_text(p, x0 - kw - 10, h / 2, lbl, f, th.TEXT if self.on else th.DIM, right=True)
        left = x0 - kw - 10 - lw - 8
        self.hit = QRectF(left, 6, w - left - 6, h - 12)


class FeatureTile(QWidget):
    clicked = Signal()

    def __init__(self, pid, title, blurb):
        super().__init__()
        self.pid, self.title, self.blurb = pid, title, blurb
        self.cap, self.value, self.vcol = '', '', th.DIM
        self.art = None
        self.bars = []
        self.hover = False
        self.vip = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(200)

    def set_stat(self, cap, value, color=None):
        self.cap, self.value, self.vcol = cap, value, color or th.TEXT
        self.update()

    def set_art(self, pix=None, bars=None):
        self.art = pix if pix is not None and not pix.isNull() else None
        self.bars = bars or []
        self.update()

    def paint_middle(self, p, r, c):
        if self.bars:
            n = len(self.bars)
            gap = 16
            step = 34
            y = r.center().y() - (n * step + (n - 1) * gap) / 2
            narrow = r.width() < 110
            f = th.font(11 if narrow else 12, 'semibold')
            fmono = th.font(11 if narrow else 12, 'semibold', mono=True)
            for name, frac, value, color in self.bars:
                vw = QFontMetricsF(fmono).horizontalAdvance(value)
                if narrow and ' READY' in value and QFontMetricsF(f).horizontalAdvance(name) + vw + 6 > r.width():
                    value = 'READY'
                    vw = QFontMetricsF(fmono).horizontalAdvance(value)
                name = QFontMetricsF(f).elidedText(name, Qt.ElideRight, max(20.0, r.width() - vw - 6))
                draw_text(p, r.x(), y + 8, name, f, th.TEXT)
                draw_text(p, r.right(), y + 8, value, fmono, color, right=True)
                bar = QRectF(r.x(), y + 22, r.width(), 8)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(th.TRACK))
                p.drawRoundedRect(bar, 4, 4)
                if frac > 0:
                    p.setBrush(QColor(color))
                    p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(8, bar.width() * min(1, frac)), 8), 4, 4)
                y += step + gap
            return
        if self.art is not None:
            grad = QRadialGradient(r.center(), min(r.width(), r.height()) * 0.6)
            grad.setColorAt(0, th.col(c, 0.16))
            grad.setColorAt(1, th.col(c, 0.0))
            p.fillRect(r, grad)
            h = self.art.height()
            w = self.art.width()
            scale = min((r.width() - 20) / w, (r.height() - 10) / h, 1.6)
            th_ = h * scale
            tw = w * scale
            p.drawPixmap(QRectF(r.center().x() - tw / 2, r.center().y() - th_ / 2, tw, th_), self.art, QRectF(0, 0, w, h))
            return
        size = min(r.width(), r.height()) * 0.62
        if self.vip:
            size *= 0.8
            icons.draw(p, 'lock', QRectF(r.center().x() - size / 2, r.center().y() - size / 2, size, size), th.col(GOLD, 0.3), 1.6)
            return
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'), QRectF(r.center().x() - size / 2, r.center().y() - size / 2, size, size), th.col(c, 0.13), 1.4)

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
            return

    def paintEvent(self, e):
        p = painter(self)
        w, h = self.width(), self.height()
        accent = th.page_color(self.pid)
        r = QRectF(0.5, 0.5, w - 1, h - 1)
        path = QPainterPath()
        path.addRoundedRect(r, th.mr(10), th.mr(10))
        p.fillPath(path, QColor(th.TILE_HI if self.hover else th.TILE))
        p.save()
        p.setClipPath(path)
        grad = QRadialGradient(w - 10, 6, w * 0.75)
        grad.setColorAt(0, th.col(accent, 0.16 if self.hover else 0.1))
        grad.setColorAt(1, th.col(accent, 0.0))
        p.fillRect(r, grad)
        p.restore()
        p.setPen(QPen(th.col(accent, 0.55) if self.hover else QColor(th.LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        pad = 16 if w >= 140 else 13
        icon = QRectF(pad, 16, 46, 46)
        p.setPen(QPen(th.col(accent, 0.4), 1))
        p.setBrush(th.col(accent, 0.15))
        p.drawRoundedRect(icon, th.mr(12), th.mr(12))
        icons.draw(p, th.PAGE_ICON.get(self.pid, 'info'), icon.adjusted(11, 11, -11, -11), accent, 2.0)
        if self.vip:
            vip_chip(p, w - pad - 32, icon.center().y(), 'VIP', 9.5)
        tf = th.font(17 if w >= 140 else 15, 'semibold')
        draw_text(p, pad, 86, QFontMetricsF(tf).elidedText(self.title, Qt.ElideRight, (w - 2 * pad) + 2), tf, th.TEXT)
        p.setFont(th.font(12 if w >= 140 else 11.5))
        p.setPen(QColor(th.DIM))
        p.drawText(QRectF(pad, 100, w - 2 * pad, 40), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, lang.T(self.blurb))
        self.paint_middle(p, QRectF(pad, 136, w - 2 * pad, h - 62 - 136 - 10), accent)
        p.fillRect(QRectF(pad, h - 62, w - 2 * pad, 1), QColor(th.LINE))
        draw_text(p, pad, h - 42, self.cap, th.font(10, 'semibold', ls=8, caps=True), th.MUTE)
        vf = th.font(14, 'semibold')
        val = QFontMetricsF(vf).elidedText(self.value, Qt.ElideRight, w - 2 * pad - 24)
        draw_text(p, pad, h - 21, val, vf, self.vcol)
        arrow = QRectF(w - 34, h - 32, 18, 18)
        p.setPen(QPen(QColor(accent if self.hover else '#5A5E67'), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(arrow.x() + 3, arrow.center().y(), arrow.right() - 3, arrow.center().y())
        p.drawLine(arrow.right() - 8, arrow.y() + 4, arrow.right() - 3, arrow.center().y())
        p.drawLine(arrow.right() - 8, arrow.bottom() - 4, arrow.right() - 3, arrow.center().y())


class Keycaps(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(34)
        self.items = []

    def set_items(self, items):
        self.items = items
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        h = self.height()
        icons.draw(p, 'keyboard', QRectF(2, h / 2 - 9, 18, 18), th.MUTE, 1.9)
        x = 32
        for key, text in self.items:
            x += keycap(p, x, h / 2, key) + 8
            p.setFont(th.font(12))
            draw_text(p, x, h / 2, text, th.font(12), th.DIM)
            x += QFontMetricsF(th.font(12)).horizontalAdvance(text) + 22


class HomePage(QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx = ctx
        cfg = ctx.cfg
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 12)
        lay.setSpacing(14)
        self.strip = StatusStrip()
        self.strip.setChecked(cfg['cards_enabled'])
        self.strip.toggled.connect(lambda v: ctx.set('cards_enabled', v))
        lay.addWidget(self.strip)
        self.setup = SetupStrip()
        self.setup.clicked.connect(lambda: self.window().open_guide() if hasattr(self.window(), 'open_guide') else None)
        self.setup.hide_asked.connect(self.hide_setup)
        lay.addWidget(self.setup)
        if not E.VIP:
            lay.addWidget(VipStrip())
        row = QHBoxLayout()
        row.setSpacing(12)
        self.tiles = {}
        for pid, title, blurb in (
            ('browser', 'Keys', 'Hover a key in any inventory.'),
            ('cargo', 'Cargo', 'Hover cargo in a car or on a rack.'),
            ('grow', 'Grow Timers', 'Every grow table, timed.'),
            ('bench', 'Workbenches', 'Cargo opening timers.'),
            ('launder', 'Laundering', 'Dirty cash to credits.'),
        ):
            tile = FeatureTile(pid, title, blurb)
            tile.vip = (not E.VIP) and pid in E.VIP_PAGES
            if tile.vip:
                tile.set_stat('VIP feature', 'Get VIP', GOLD)
            tile.clicked.connect(lambda pid=pid: go(pid))
            self.tiles[pid] = tile
            row.addWidget(tile, 1)
        lay.addLayout(row, 1)
        self.keys = Keycaps()
        lay.addWidget(self.keys)
        self.switches = [('cards_enabled', self.strip)]

    def hide_setup(self):
        self.ctx.set('guide_strip_hidden', True)
        self.setup.hide()
        if hasattr(self.ctx, 'pop'):
            self.ctx.pop('Setup hidden', 'Get started is still in the menu, under App', 4)

    def refresh_setup(self):
        a, b, c = G.progress(self.ctx.cfg)
        self.setup.set_progress(a, b, c)
        self.setup.setVisible(c is not None and not self.ctx.cfg.get('guide_strip_hidden'))

    def refresh(self, running=None, size=None):
        caption = 'Next ready'
        cfg = self.ctx.cfg
        self.refresh_setup()
        self.keys.set_items([
            (cfg['menu_key'], 'Menu'),
            (cfg['toggle_key'], 'Cards on/off'),
            (cfg['quit_key'], 'Quit'),
        ])
        self.strip.bind = cfg['toggle_key']
        self.strip.setChecked(cfg['cards_enabled'])
        if running is not None:
            self.strip.running = running
            self.strip.size_ = size
            self.strip.update()
        recent = self.ctx.recent_items()
        latest = {}
        for q in recent:
            latest.setdefault(q[0], q)
        last_key = latest.get('key')
        if last_key:
            self.tiles['browser'].set_stat(f"Last key  ·  {ago(last_key[2])}", self.ctx.short_name(last_key[1]))
            self.tiles['browser'].set_art(key_pixmap(last_key[1]))
        else:
            self.tiles['browser'].set_stat('Last key', 'none yet', th.MUTE)
            self.tiles['browser'].set_art()
        last_cargo = latest.get('cargo')
        if last_cargo:
            self.tiles['cargo'].set_stat(f"Last cargo  ·  {ago(last_cargo[2])}", cargo.BY_ID.get(last_cargo[1], {}).get('name', last_cargo[1]))
            self.tiles['cargo'].set_art(key_pixmap('cargo:' + last_cargo[1]))
        else:
            self.tiles['cargo'].set_stat('Last cargo', 'none yet', th.MUTE)
            self.tiles['cargo'].set_art()
        if not E.VIP:
            self.refresh_launder()
            return
        model = getattr(self.ctx, 'grow_model', None)
        views = [v for v in (model.view() if model else []) if v.get('built')]
        next_ready = None
        ready_count = 0
        for view in views:
            times = [b[1] for b in view.get('bushes', []) if b]
            if not times:
                continue
            nxt = max(times)
            if nxt <= 0:
                ready_count += 1
                continue
            if next_ready is not None and nxt >= next_ready:
                continue
            next_ready = nxt
        bars = []
        farms = sorted({v.get('farm', 1) for v in views})
        for farm in farms:
            times = [
                max(t[1] for t in v['bushes'] if t)
                for v in views
                if v.get('farm', 1) == farm and any(v.get('bushes', []))
            ]
            cycles = [v.get('cycle') or 3600 for v in views if v.get('farm', 1) == farm]
            if not times:
                continue
            soonest = min(times)
            frac = 1 - max(0, soonest) / (max(cycles) if cycles else 3600)
            ready = soonest <= 0
            ready_n = sum(1 for t in times if t <= 0)
            bars.append((
                f"Farm {farm}" if len(farms) > 1 else f"{len(times)} tables",
                frac,
                f"{ready_n} READY" if ready else fmt_left(soonest),
                th.GREEN if ready else th.page_color('grow'),
            ))
        self.tiles['grow'].set_art(bars=bars)
        if not views:
            self.tiles['grow'].set_stat(caption, 'no tables yet', th.MUTE)
        elif ready_count:
            self.tiles['grow'].set_stat('Ready now', f"{ready_count} table" + ('s' if ready_count != 1 else ''), th.GREEN)
        elif next_ready is not None:
            self.tiles['grow'].set_stat(caption, f"in {fmt_left(next_ready)}", th.TEXT)
        else:
            self.tiles['grow'].set_stat('Tables', f"{len(views)} tracked", th.DIM)
        self.refresh_bench()
        self.refresh_launder()

    def refresh_launder(self):
        desk = getattr(self.ctx, 'desk', None)
        tile = self.tiles['launder']
        if desk is None:
            return
        data = desk.view()
        if data['amount'] <= 0:
            tile.set_art(bars=[])
            tile.set_stat('Desk', 'empty', th.MUTE)
            return
        frac = max(0.0, min(1.0, data['laundered'] / (data['laundered'] + data['amount'])))
        if data.get('paused'):
            eta = 'paused'
        elif math.isfinite(data['left']):
            eta = LD.fmt_clock(data['left'])
        else:
            eta = 'never'
        tile.set_art(bars=[('Desk', frac, eta, th.page_color('launder'))])
        tile.set_stat('On the desk', LD.short_money(data['amount']), th.TEXT)

    def refresh_bench(self):
        model = getattr(self.ctx, 'bench_model', None)
        views = model.view(self.ctx.cfg) if model else []
        tile = self.tiles['bench']
        bars = []
        cargo_count = 0
        next_open = None
        slot_total = 0
        for view in views:
            slots = [s for s in view['slots'] if not s.get('empty')]
            slot_total += len(slots)
            cargo_count += sum(1 for s in slots if s['left'] <= 0)
            waiting = [s['left'] for s in slots if s['left'] > 0]
            if waiting and (next_open is None or min(waiting) < next_open):
                next_open = min(waiting)
            if not slots:
                continue
            if not len(bars) < 3:
                continue
            first = min(slots, key=lambda s: s['left'])
            ready = first['left'] <= 0
            frac = 1.0 if ready else max(0.0, 1 - first['left'] / (first['total'] or 1))
            name = view['name'] if view['name'] != f"Workbench {view['num']}" else f"Bench {view['num']}"
            name = name if len(name) <= 13 else name[:12] + '…'
            bars.append((
                name,
                frac,
                'READY' if ready else benches.fmt_left(first['left']),
                th.GREEN if ready else th.page_color('bench'),
            ))
        tile.set_art(bars=bars)
        if not views:
            tile.set_stat('Workbenches', 'none yet', th.MUTE)
            return
        if cargo_count:
            tile.set_stat('Ready now', f"{cargo_count} cargo", th.GREEN)
            return
        if next_open is not None:
            tile.set_stat('Next open', f"in {benches.fmt_left(next_open)}", th.TEXT)
            return
        tile.set_stat('Workbenches', f"{len(views)} empty", th.DIM)


class HoverCardsPage(QWidget):
    def __init__(self, ctx, open_style):
        save_unsure = 'save_unsure_captures'
        min_score = 'min_score'
        still_ms = 'still_ms'
        game_screen = 'game_screen'
        auto_label = 'Auto'
        game_label = 'Game screen'
        cargo_cards = 'cargo_cards'
        card_side = 'card_side'
        key_cards = 'key_cards'
        auto = 'auto'
        super().__init__()
        self.ctx = ctx
        cfg = ctx.cfg
        self.subtabs = SubTabs(['Card', 'Keys', 'Cargo'])
        self.stack = QStackedWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.stack)
        self.subtabs.changed.connect(self.stack.setCurrentIndex)
        page = QWidget()
        left, right = columns(page)
        box = GroupBox('Hover cards', tip='Turns key and cargo cards on or off together. Keys and Cargo also have their own switch in their tabs.')
        self.enabled = box.add(CheckRow('Show hover cards', cfg['cards_enabled'], bind=cfg['toggle_key']))
        self.enabled.toggled.connect(lambda v: ctx.set('cards_enabled', v))
        box.add(button('Change style, colors and size', open_style))
        left.addWidget(box)
        box = GroupBox('Show on card', 11)
        for key, text in SECTIONS:
            c = box.add(CheckRow(text, cfg['show'].get(key, True)))
            c.toggled.connect(lambda v, key=key: ctx.set_show(key, v))
        left.addWidget(box)
        box = GroupBox(game_label, 11, tip="RUNKIT reads your game's resolution by itself: any shape (16:9, 16:10, ultrawide, stretched 4:3), windowed or with black bars. If cards still miss, pick the resolution you set in ROB RUN.")
        choices = [auto] + gamescreen.CHOICES
        self.screen_pick = Dropdown([auto_label] + [c.replace('x', '×') for c in gamescreen.CHOICES], 130)
        cur = cfg.get(game_screen, auto)
        self.screen_pick.setCurrentIndex(choices.index(cur) if cur in choices else 0)
        self.screen_pick.currentIndexChanged.connect(lambda i: ctx.set(game_screen, choices[i]))
        box.add(Row('Resolution', self.screen_pick))
        self.screen_seen = label('game not running', 11, th.DIM, mono=True)
        box.add(Row('Detected', self.screen_seen))
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox('Preview', 10)
        self.preview = box.add(CardView(), 1)
        self.nav = PreviewNav(ctx)
        self.nav.changed.connect(self.refresh_preview)
        box.add(self.nav)
        right.addWidget(box, 1)
        self.stack.addWidget(page)
        page = QWidget()
        left, right = columns(page)
        box = GroupBox('Key cards', tip='Hold the mouse on a key in any inventory and its card shows beside it.')
        self.key_on = box.add(CheckRow('Show a card when you hover a key', cfg.get(key_cards, True)))
        self.key_on.toggled.connect(lambda v: ctx.set(key_cards, v))
        sides = ['auto', 'left', 'right']
        seg = Segmented(['Auto', 'Left', 'Right'], sides.index(cfg[card_side]) if cfg[card_side] in sides else 0)
        seg.changed.connect(lambda i: ctx.set(card_side, sides[i]))
        box.add(Row('Side of the key', seg))
        d = box.add(Slider('Wait before showing', 50, 400, 10, cfg[still_ms], lambda v: f"{int(v)} ms"))
        d.changed.connect(lambda v: ctx.set(still_ms, int(v)))
        left.addWidget(box)
        box = GroupBox('Recognition (advanced)', 11, tip='Strictness: higher means fewer wrong cards, but some keys may be missed.')
        e = box.add(Slider('Strictness', 0.7, 0.95, 0.01, cfg[min_score], lambda v: f"{v:.2f}"))
        e.changed.connect(lambda v: ctx.set(min_score, round(v, 2)))
        f = box.add(CheckRow('Save unsure captures', cfg[save_unsure]))
        f.toggled.connect(lambda v: ctx.set(save_unsure, v))
        box.add(button('Open samples folder', ctx.open_samples))
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox('This session')
        self.res_value = label('-', 11, th.DIM, mono=True)
        box.add(Row(game_label, self.res_value))
        self.stat_labels = {}
        for key, title in (
            ('identified', 'Keys identified'),
            ('unsure', 'Unsure hovers'),
            ('last_key', 'Last key'),
            ('last_score', 'Last match score'),
            ('last_ms', 'Last match time'),
        ):
            lbl = label('-', 11, th.DIM, mono=True)
            self.stat_labels[key] = lbl
            box.add(Row(title, lbl))
        right.addWidget(box)
        right.addStretch(1)
        self.stack.addWidget(page)
        page = QWidget()
        left, right = columns(page)
        box = GroupBox('Cargo cards', tip="Hold the mouse on a cargo tile in your car's CARGO tab or on a rack at your base and its card shows beside it. Aiming at cargo or picking it up never shows a card.")
        self.aim_on = box.add(CheckRow('Show a card when you hover cargo', cfg.get(cargo_cards, True)))
        self.aim_on.toggled.connect(lambda v: ctx.set(cargo_cards, v))
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox('Seen in your game')
        self.seen_rows = []
        for i in range(9):
            lbl = label('', 11.5, th.DIM)
            self.seen_rows.append(lbl)
            box.add(lbl)
        right.addWidget(box)
        right.addStretch(1)
        self.stack.addWidget(page)
        self.switches = [('cards_enabled', self.enabled), (key_cards, self.key_on), (cargo_cards, self.aim_on)]
        self.refresh_preview()

    def refresh_preview(self, reset=False):
        it = self.nav.current()
        if it:
            card = self.ctx.item_card(it, flat=True)
        else:
            card = self.ctx.hover_card('vip_key_4', flat=True)
        self.preview.set_card(card, self.ctx.card_view_scale())
        self.refresh_seen()

    def refresh_seen(self):
        last = 'last'
        entries = sorted(self.ctx.cargo_log.seen.items(), key=lambda kv: -kv[1].get(last, 0))
        for i, row in enumerate(self.seen_rows):
            if i < len(entries):
                kid, data = entries[i]
                cid = data.get('id')
                if cid in cargo.BY_ID:
                    name = cargo.BY_ID[cid]['name']
                else:
                    name = f"unknown ({kid})"
                row.setText(f"{name}  ·  {ago(data[last])}" if data.get(last) else name)
            else:
                row.setText('Cargo you look at in game shows here.' if i == 0 and not entries else '')

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.refresh_preview)

    def refresh_stats(self, stats, game_size):
        formats = {
            'last_key': lambda v: self.ctx.short_name(v) if v else '-',
            'last_score': lambda v: f"{v:.2f}" if v is not None else '-',
            'last_ms': lambda v: f"{v:.0f} ms" if v is not None else '-',
        }
        for k, lbl in self.stat_labels.items():
            lbl.setText(formats.get(k, str)(stats.get(k)))
        text = gamescreen.describe() if game_size else 'game not running'
        self.res_value.setText(text)
        self.screen_seen.setText(text)
        self.enabled.setChecked(self.ctx.cfg['cards_enabled'])
        self.enabled.set_bind(self.ctx.cfg['toggle_key'])


class BrowserPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        outer = QHBoxLayout(self)
        outer.setContentsMargins(16, 16, 16, 16)
        outer.setSpacing(14)
        left = QWidget()
        left.setFixedWidth(378)
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.search = search_field('Search keys or places')
        self.search.textChanged.connect(self.apply_filter)
        row.addWidget(self.search, 1)
        areas = sorted({k['area'] for k in ctx.keys.values()})
        self.area = Dropdown(['All areas'] + areas, 112)
        self.area.currentIndexChanged.connect(self.apply_filter)
        row.addWidget(self.area)
        left_lay.addLayout(row)
        counts = {}
        for k in ctx.keys.values():
            counts[k['type']] = counts.get(k['type'], 0) + 1
        self.filters = FilterTabs([
            (label, len(ctx.keys) if value is None else sum(counts.get(t, 0) for t in (value if isinstance(value, tuple) else (value,))))
            for label, value in TYPES
        ])
        self.filters.changed.connect(self.apply_filter)
        left_lay.addWidget(self.filters)
        self.grid = rarity_grid(left_lay)
        self.heads = {}
        self.empty = label('No keys match.', 12, th.MUTE)
        self.empty.hide()
        left_lay.addWidget(self.empty)
        outer.addWidget(left)
        self.detail = CardView()
        outer.addWidget(self.detail, 1)
        rank = {'exotic': 0, 'legendary': 1, 'epic': 2, 'rare': 3, 'uncommon': 4, 'common': 5}
        self.order = sorted(ctx.keys.values(), key=lambda k: (rank.get(k['rarity'], 9), -k['haul'][1]))
        self.tiles = {}
        for k in self.order:
            tile = KeyTile(k['id'], k['rarity'])
            tile.clicked.connect(self.select)
            self.tiles[k['id']] = tile
        self.selected = None
        self.apply_filter()
        self.select(self.order[0]['id'])

    def matches(self, k):
        typ = TYPES[self.filters.index][1]
        if typ:
            if k['type'] not in (typ if isinstance(typ, tuple) else (typ,)):
                return False
        if self.area.currentIndex() > 0 and k['area'] != self.area.currentText():
            return False
        q = self.search.text().strip().lower()
        if q:
            hay = ' '.join([
                k['place'], k['area'], k['type'], k['opens'], k['id'],
            ] + k['inside'] + [s['name'] for s in k.get('star', [])]).lower()
            return all(word in hay for word in q.split())
        return True

    def apply_filter(self, *args):
        for tile in self.tiles.values():
            self.grid.removeWidget(tile)
            tile.hide()
        keys = fill_rarity_grid(
            self.grid,
            self.heads,
            [k for k in self.order if self.matches(k)],
            lambda k: self.tiles[k['id']],
            lambda k: k['rarity'],
        )
        self.empty.setVisible(not keys)
        if keys:
            if self.selected is None or not any(k['id'] == self.selected for k in keys):
                self.select(keys[0]['id'])

    def select(self, kid):
        if self.selected in self.tiles:
            self.tiles[self.selected].set_selected(False)
        self.selected = kid
        self.tiles[kid].set_selected(True)
        self.refresh_detail()

    def refresh_detail(self):
        if self.selected:
            w = max(220, self.detail.width() or 262)
            self.detail.set_card(Card(self.ctx.keys[self.selected], W=w, flat=True))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.refresh_detail)


HUD_DEFAULTS = {
    'hud_style': 'runkit',
    'hud_colors': 'rarity',
    'hud_corners': 'soft',
    'hud_opacity': 0.94,
    'hud_icons': True,
    'hud_shadow': True,
    'card_layout': 'compact',
    'card_scale': 1.0,
}
MENU_DEFAULTS = {
    'menu_theme': 'runkit',
    'menu_colors': 'colorful',
    'menu_corners': 'soft',
    'menu_sidebar': 'full',
    'menu_size': 'normal',
    'menu_opacity': 0.96,
}


class HudPreview(QWidget):
    def __init__(self):
        super().__init__()
        self.card = None
        self.scale = 1.0
        self.bg = QPixmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'hud_preview_bg.jpg'))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_card(self, card, scale=1.0):
        self.card = card
        self.scale = scale
        self.update()

    def paintEvent(self, e):
        p = painter(self)
        w, h = self.width(), self.height()
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, w, h), 3, 3)
        p.setClipPath(path)
        if not self.bg.isNull():
            s = max(w / self.bg.width(), h / self.bg.height())
            sw, sh = w / s, h / s
            p.drawPixmap(
                QRectF(0, 0, w, h),
                self.bg,
                QRectF((self.bg.width() - sw) / 2, (self.bg.height() - sh) / 2, sw, sh),
            )
        p.fillRect(QRectF(0, 0, w, h), QColor(0, 0, 0, 40))
        card_w, card_h = 318, 62
        k = min(1.0, (w - 24) / card_w)
        if self.card:
            card = self.card
            sc = min(self.scale, (w - 36) / card.w, (h - card_h * k - 44) / card.h)
            p.save()
            p.translate((w - card.w * sc) / 2, 16)
            p.scale(sc, sc)
            if th.HUD['shadow']:
                card.paint_shadow(p)
            card.paint(p)
            p.restore()
        p.save()
        p.translate((w - card_w * k) / 2, h - card_h * k - 14)
        p.scale(k, k)
        paint_pop(p, QRectF(0.5, 0.5, card_w - 1, card_h - 1), {
            'kind': 'ready',
            'title': 'Farm 1 is ready',
            'line': 'All 6 tables done  ·  go harvest',
            'meta': '1:23 AM',
            'life': 8,
        }, 2.5)
        p.restore()


BG_DEFAULT = '#16131F'
BG_PRESETS = ['#0E0F12', '#060607', '#111720', '#16131F', '#1F0F14', '#0F1A14', '#1A150C', '#0C1A1D', '#14161F', '#1D0F1F', '#101A26', '#1A1A1A']


class AccentChips(QWidget):
    picked = Signal(object)
    STEP = 23

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.hover = -1
        self.setFixedSize(7 * self.STEP - 7, 16)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

    def grad(self):
        return E.look_cfg(self.ctx.cfg).get('accent_mode') in ('gradient', 'animated')

    def items(self):
        if self.grad():
            return [('grad', (b, c), a) for a, b, c in th.GRADIENTS]
        return [('solid', c, c.upper()) for c in th.ACCENTS]

    def current(self):
        cfg = self.ctx.cfg
        accent = cfg.get('accent', '').lower()
        accent2 = (cfg.get('accent2') or '').lower()
        for i, (kind, value, _label) in enumerate(self.items()):
            if kind == 'solid':
                if value.lower() == accent:
                    return i
            elif kind == 'grad':
                if (value[0].lower(), value[1].lower()) == (accent, accent2):
                    return i
        return len(self.items())

    def index_at(self, x):
        i = int(x // self.STEP)
        if 0 <= i <= len(self.items()):
            return i
        return -1

    def mouseMoveEvent(self, e):
        i = self.index_at(e.position().x())
        if i != self.hover:
            self.hover = i
            items = self.items()
            if 0 <= i < len(items):
                tip = items[i][2]
            elif i >= 0:
                tip = 'Any colour: open the picker'
            else:
                tip = ''
            self.setToolTip(tip)
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        i = self.index_at(e.position().x())
        items = self.items()
        if 0 <= i < len(items):
            self.picked.emit(items[i][:2])
            return
        if i == len(items):
            self.picked.emit(('custom', None))

    def paintEvent(self, e):
        p = painter(self)
        cur = self.current()
        items = self.items()
        for i in range(len(items) + 1):
            x = i * self.STEP
            r = QRectF(x + 2, 2, 12, 12)
            if i == cur or i == self.hover:
                p.setPen(QPen(QColor(th.TEXT if i == cur else th.DIM), 1))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(x + 0.5, 0.5, 15, 15), 2, 2)
            if i < len(items):
                kind, value, _label = items[i]
                if kind == 'grad':
                    g = QLinearGradient(r.topLeft(), r.topRight())
                    g.setColorAt(0, QColor(value[0]))
                    g.setColorAt(1, QColor(value[1]))
                    p.fillRect(r, g)
                else:
                    p.fillRect(r, QColor(value))
                continue
            if cur == len(items):
                p.fillRect(r, th.accent_brush(r, 'h'))
                continue
            g = QLinearGradient(r.topLeft(), r.topRight())
            for j in range(7):
                g.setColorAt(j / 6, QColor.fromHsvF(min(j / 6, 0.999), 0.85, 1.0))
            p.fillRect(r, g)
            p.fillRect(QRectF(x + 4, 4, 8, 8), QColor(th.solid('WIN')))
            p.fillRect(QRectF(x + 7.5, 5.5, 1, 5), QColor(th.TEXT))
            p.fillRect(QRectF(x + 5.5, 7.5, 5, 1), QColor(th.TEXT))


class ColorChip(QWidget):
    clicked = Signal()

    def __init__(self, color):
        super().__init__()
        self.color = QColor(color)
        self.setFixedSize(96, 20)
        self.setCursor(Qt.PointingHandCursor)

    def set_color(self, c):
        self.color = QColor(c)
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
            return

    def paintEvent(self, e):
        p = painter(self)
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(self.color)
        p.drawRoundedRect(QRectF(0.5, 2.5, 15, 15), 3, 3)
        draw_text(p, 23, 10, self.color.name().upper(), th.font(12, mono=True), th.TEXT)


def lock_box(box, what):
    box.vip = True
    from PySide6.QtWidgets import QGraphicsOpacityEffect

    def dim(w):
        w.setEnabled(False)
        eff = QGraphicsOpacityEffect(w)
        eff.setOpacity(0.38)
        w.setGraphicsEffect(eff)

    for i in range(box.body.count()):
        item = box.body.itemAt(i)
        if item.widget() is not None:
            dim(item.widget())
        elif item.layout() is not None:
            for j in range(item.layout().count()):
                w = item.layout().itemAt(j).widget()
                if w is not None:
                    dim(w)
    row_w = QWidget()
    row_lay = QHBoxLayout(row_w)
    row_lay.setContentsMargins(0, 0, 0, 0)
    row_lay.setSpacing(8)
    row_lay.addWidget(label(f"{what}: VIP", 11.5, GOLD, 'semibold'), 1)
    from vippage import vip_button
    row_lay.addWidget(vip_button('Get VIP', h=24))
    box.body.insertWidget(0, row_w)


class SettingsPage(QWidget):
    def __init__(self, ctx):
        only_over_game = 'only_over_game'
        corner = 'corner'
        watermark = 'watermark'
        panel_toasts = 'panel_toasts'
        startup = 'Startup'
        layout = 'Layout'
        background = 'Background'
        round_ = 'round'
        sharp = 'sharp'
        round_lbl = 'Round'
        soft_lbl = 'Soft'
        sharp_lbl = 'Sharp'
        corners = 'Corners'
        glass = 'Glass'
        hud_style = 'HUD style'
        lang_key = 'lang'
        language = 'Language'
        super().__init__()
        self.ctx = ctx
        cfg = ctx.cfg
        self.subtabs = SubTabs([hud_style, 'Menu style', 'Audio', 'General', language])
        self.stack = QStackedWidget()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        search_row = QHBoxLayout()
        search_row.setContentsMargins(16, 14, 16, 0)
        self.search_field = search_field('Search settings')
        self.search_field.setToolTip(lang.T('Search every setting in RUNKIT (Ctrl+F)'))
        search_row.addWidget(self.search_field, 1)
        root.addLayout(search_row)
        root.addWidget(self.stack)
        self.subtabs.changed.connect(self.stack.setCurrentIndex)

        # --- HUD style page ---
        page = QWidget()
        left, right = columns(page)
        box = GroupBox(hud_style)
        self.hud_w = {}

        def L(key, text, labels, values, sub=None):
            cur = cfg.get(key)
            seg = Segmented(labels, values.index(cfg.get(key, HUD_DEFAULTS[key])) if cur in values else 0)
            seg.changed.connect(lambda i: ctx.set(key, values[i]))
            box.add(Row(text, seg, sub))
            self.hud_w[key] = (seg, values)

        L('hud_style', 'Style', ['RUNKIT', 'Tactical', 'Clean', glass], th.STYLES)
        L('hud_colors', 'Edge color', ['Rarity', 'Accent'], ['rarity', 'accent'])
        self.accent_ws = []
        self.accent_rows(box)
        L('hud_corners', corners, [sharp_lbl, soft_lbl, round_lbl], [sharp, 'soft', round_])
        c = box.add(Slider(background, 0.6, 1.0, 0.02, cfg.get('hud_opacity', 0.94), lambda v: f"{round(v * 100)}%"))
        c.changed.connect(lambda v: ctx.set('hud_opacity', round(v, 2)))
        self.hud_w['hud_opacity'] = (c, None)
        for key, text in (('hud_icons', 'Icons'), ('hud_shadow', 'Drop shadow')):
            m = box.add(CheckRow(text, cfg.get(key, True)))
            m.toggled.connect(lambda v, key=key: ctx.set(key, v))
            self.hud_w[key] = (m, None)
        left.addWidget(box)
        box = GroupBox('Card size')
        L('card_layout', layout, ['Compact', 'Full'], ['compact', 'full'])
        d = box.add(Slider('Size', 0.6, 1.5, 0.05, cfg['card_scale'], lambda v: f"{round(v * 100)}%"))
        d.changed.connect(lambda v: ctx.set('card_scale', v))
        self.hud_w['card_scale'] = (d, None)
        box.add(button('Reset the HUD to default', self.reset_hud))
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox('Preview', 10)
        self.preview = box.add(HudPreview(), 1)
        self.nav = PreviewNav(ctx)
        self.nav.changed.connect(self.refresh_preview)
        box.add(self.nav)
        right.addWidget(box, 1)
        self.stack.addWidget(page)

        # --- Menu style page ---
        page = QWidget()
        left, right = columns(page)
        self.menu_w = {}

        def N(g, key, text, labels, values):
            cur = cfg.get(key, MENU_DEFAULTS[key])
            seg = Segmented(labels, values.index(cur) if cur in values else 0)
            seg.changed.connect(lambda i: ctx.set(key, values[i]))
            g.add(Row(text, seg))
            self.menu_w[key] = (seg, values)

        box = GroupBox('Colors', tip='Changes apply to this menu right away.')
        themes = ['runkit', 'charcoal', 'black', 'slate', 'glass', 'custom']
        cur_theme = cfg.get('menu_theme', 'runkit')
        seg = Segmented(['RUNKIT', 'Charcoal', 'Black', 'Slate', glass, 'Custom'], themes.index(cur_theme) if cur_theme in themes else 0)
        seg.setToolTip('<qt>RUNKIT: night navy with your accent glowing in from the corners, like the logo. Glass: the menu is frosted glass over the game behind it.</qt>')
        seg.changed.connect(lambda i: self.set_background(themes[i]))
        box.add(Row(background, seg))
        self.menu_w['menu_theme'] = (seg, themes)
        self.bg_chip = ColorChip(cfg.get('menu_bg') or BG_DEFAULT)
        self.bg_chip.clicked.connect(self.pick_background)
        self.bg_row = box.add(Row('Background color', self.bg_chip))
        self.bg_row.setVisible(cur_theme == 'custom')
        self.accent_rows(box)
        N(box, 'menu_colors', 'Section colors', ['Colorful', 'Accent'], ['colorful', 'accent'])
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox(layout)
        N(box, 'menu_corners', corners, [sharp_lbl, soft_lbl, round_lbl], [sharp, 'soft', round_])
        N(box, 'menu_sidebar', 'Sidebar', ['Full', 'Icons only'], ['full', 'icons'])
        N(box, 'menu_size', 'Size', ['Normal', 'Large'], ['normal', 'large'])
        f = box.add(Slider('Opacity', 0.6, 1.0, 0.02, cfg['menu_opacity'], lambda v: f"{round(v * 100)}%"))
        f.changed.connect(lambda v: ctx.set('menu_opacity', v))
        self.menu_w['menu_opacity'] = (f, None)
        box.add(button('Reset the menu look', self.reset_menu))
        right.addWidget(box)
        right.addStretch(1)
        self.stack.addWidget(page)

        # --- Audio page ---
        page = QWidget()
        left, right = columns(page)
        self.sound_w = {}

        def T(which, title, tip, toggles):
            g = GroupBox(title, tip=tip)
            for key, text, default in toggles:
                c = g.add(CheckRow(text, cfg.get(key, default)))
                c.toggled.connect(lambda v, key=key: ctx.set(key, v))
            info = sound.SOUNDS[which]
            s = g.add(Slider('Volume', 0.0, 1.0, 0.05, sound.sound_volume(cfg, which), lambda v: f"{round(v * 100)}%"))
            s.changed.connect(lambda v: ctx.set(info['volume'], v))
            lbl = label('', 12.5, th.TEXT, 'semibold')
            g.add(Row('Sound', lbl))
            row_w = QWidget()
            row_lay = QHBoxLayout(row_w)
            row_lay.setContentsMargins(0, 0, 0, 0)
            row_lay.setSpacing(6)
            row_lay.addWidget(button('Choose file', lambda: self.choose_sound(which)), 1)
            k = button(f"Use {info['name'].lower()}", lambda: self.reset_sound(which))
            row_lay.addWidget(k, 1)
            row_lay.addWidget(button('Play', lambda: ctx.test_sound(which)), 1)
            g.add(row_w)
            self.sound_w[which] = (lbl, k)
            return g

        alert_box = T('alert', 'Timer alerts', '<qt>Plays with the grow timer pop-ups. mp3, wav or wma; RUNKIT keeps its own copy of a file you choose.</qt>', [
            ('sound_ready', 'A timer is done', True),
            ('sound_soon', 'Heads-up before ready', False),
            ('sound_harvest', 'A harvest started the timers', False),
        ])
        left.addWidget(alert_box)
        left.addStretch(1)
        right.addWidget(T(startup, 'Startup', '<qt>Plays once when RUNKIT starts up. mp3, wav or wma.</qt>', [
            ('start_sound', 'Play when RUNKIT starts', True),
        ]))
        raid_box = T('raid', 'Raid alarm', '<qt>Plays when the red raid shield shows up next to your minimap (Raid Alarm page). mp3, wav or wma.</qt>', [
            ('raid_sound', 'Play when my base is under attack', True),
        ])
        right.addWidget(raid_box)
        if not E.VIP:
            for locked, what in (
                (alert_box, 'Grow and workbench timer sounds'),
                (raid_box, 'The raid alarm sound'),
            ):
                lock_box(locked, what)
        right.addStretch(1)
        self.stack.addWidget(page)
        self.refresh_sound()

        # --- General page ---
        page = QWidget()
        left, right = columns(page)
        box = GroupBox('Hotkeys', tip='Click a hotkey, then press the new key (Ctrl, Alt and Shift combos work). Esc cancels, Backspace clears it. They only work while ROB RUN or this menu is in front, and the game does not get a key you bind here.')
        self.binds = {}
        for key, text in HOTKEYS:
            bind = KeyBind(cfg.get(key, ''), clearable=(key != 'menu_key'))
            bind.started.connect(ctx.bind_started)
            bind.cancelled.connect(ctx.bind_finished)
            bind.bound.connect(lambda v, key=key: ctx.set_bind(key, v))
            self.binds[key] = bind
            box.add(Row(text, bind))
        left.addWidget(box)
        if E.VIP:
            box = GroupBox('Surrender', 11, tip="Surrendering to the feds makes ROB RUN take your base. This starts RUNKIT's farms, workbenches and laundering desk over to match.")
            box.add(label('Surrendered to the feds? Start your farms, workbenches and laundering desk over. Your look, alerts, hotkeys and phone setup stay.', 11.5, th.MUTE, wrap=True))
            btn = box.add(button('I surrendered: start my base over', self.surrender))
            btn.setObjectName('danger')
            left.addWidget(box)
        left.addStretch(1)
        box = GroupBox(startup, 11)
        for key, text in (
            ('start_with_windows', 'Start with Windows'),
            ('startup_popup', 'Show the startup popup'),
            ('open_menu_on_launch', 'Open the menu on launch'),
        ):
            m = box.add(CheckRow(text, cfg[key]))
            m.toggled.connect(lambda v, key=key: ctx.set(key, v))
        right.addWidget(box)
        in_panel = cfg.get('display', 'overlay') == 'panel'
        box = GroupBox('Overlay', tip='Over the game: hover cards and alerts pop up on top of ROB RUN. In RUNKIT: nothing is ever drawn over the game. Cards and alerts show in a panel on the side of the RUNKIT window instead, on whatever monitor it is on. Best with a second monitor: with one screen the game covers the window, but sounds and Windows notifications still reach you.')
        k = Segmented(['Over the game', 'In RUNKIT'], 1 if in_panel else 0)
        k.changed.connect(lambda i: ctx.set('display', 'panel' if i else 'overlay'))
        box.add(Row('Cards and alerts', k))
        if in_panel:
            a8 = box.add(CheckRow('Also send Windows notifications', cfg.get(panel_toasts, True)))
            a8.toggled.connect(lambda v: ctx.set(panel_toasts, v))
            box.add(label('Nothing is drawn over the game. Keep the RUNKIT window open, ideally on a second monitor.', 11, th.MUTE, wrap=True))
        l = Segmented(['Off', 'Corner'], 1 if cfg[watermark] == corner else 0)
        l.changed.connect(lambda i: ctx.set(watermark, corner if i else 'off'))
        a9 = box.add(Row('Watermark', l))
        m = box.add(CheckRow('Only show over ROB RUN', cfg[only_over_game]))
        m.toggled.connect(lambda v: ctx.set(only_over_game, v))
        if in_panel:
            from PySide6.QtWidgets import QGraphicsOpacityEffect
            for w in (a9, m):
                w.setEnabled(False)
                eff = QGraphicsOpacityEffect(w)
                eff.setOpacity(0.38)
                w.setGraphicsEffect(eff)
        right.addWidget(box)
        box = GroupBox('About', 10)
        about_row = QHBoxLayout()
        about_row.setSpacing(8)
        about_row.addWidget(Wordmark(17), 0, Qt.AlignBottom)
        about_row.addWidget(label(f"v{VERSION}", 10.5, th.MUTE, mono=True), 0, Qt.AlignBottom)
        about_row.addStretch(1)
        box.body.addLayout(about_row)
        box.add(label("Reads the screen and the game's log file only. Never touches game memory or your inputs.", 11.5, th.MUTE, wrap=True))
        links = QHBoxLayout()
        links.setSpacing(6)
        for text, fn in (('Open logs', ctx.open_logs), ('Open config', ctx.open_config), ('Quit', ctx.quit)):
            links.addWidget(button(text, fn), 1)
        box.body.addLayout(links)
        right.addWidget(box)
        right.addStretch(1)
        self.stack.addWidget(page)

        # --- Language page ---
        page = QWidget()
        left, _right = columns(page)
        box = GroupBox(language)
        box.add(label('The language RUNKIT shows its menu and cards in.', 12.5, th.DIM, wrap=True))
        codes = [code for code, name in lang.LANGS]
        pick = Dropdown([name for code, name in lang.LANGS], 180)
        pick.setCurrentIndex(codes.index(cfg.get(lang_key, 'en')) if cfg.get(lang_key, 'en') in codes else 0)
        pick.currentIndexChanged.connect(lambda i: ctx.set(lang_key, codes[i]))
        box.add(Row(language, pick))
        box.add(label('This changes only RUNKIT. It does not change ROB RUN, and RUNKIT still reads a game that is in any language.', 11, th.MUTE, wrap=True))
        left.addWidget(box)
        left.addStretch(1)
        self.stack.addWidget(page)
        self.refresh_preview()


    def surrender(self):
        if not confirm(
            self,
            'Surrendered to the feds?',
            "Your grow tables and farms, workbenches, car trunks and laundering desk are cleared, so you can set up your new base. Your menu look, HUD, alerts, hotkeys and phone setup stay. A copy is kept in RUNKIT's backups folder.",
            'Start over',
        ):
            return
        self.ctx.surrender()

    def refresh_sound(self):
        for which, (lbl, k) in self.sound_w.items():
            lbl.setText(sound.sound_name(self.ctx.cfg, which))
            k.setEnabled(not sound.is_default(self.ctx.cfg, which))

    def choose_sound(self, which):
        kind = {'start': 'startup', 'raid': 'raid alarm'}.get(which, 'timer alert')
        path, _filter = QFileDialog.getOpenFileName(
            self.window(),
            f"Choose a {kind} sound",
            os.path.join(os.path.expanduser('~'), 'Downloads'),
            sound.TYPES,
        )
        if path:
            self.ctx.choose_sound(path, which)
            self.refresh_sound()

    def reset_sound(self, which):
        self.ctx.set(sound.SOUNDS[which]['file'], None)
        self.refresh_sound()

    def accent_rows(self, g):
        cfg = self.ctx.cfg
        items = ['solid', 'gradient', 'animated', 'rainbow']
        mode = E.look_cfg(cfg).get('accent_mode')
        mode = mode if mode in items else 'solid'
        if E.VIP:
            seg = Segmented(['Solid', 'Gradient', 'Animated', 'Rainbow'], items.index(mode))
            seg.setToolTip('<qt>Animated: your gradient slowly flows along the accent and a soft glow drifts across the menu and HUD panels. Rainbow: the same, round the whole colour wheel.</qt>')
            seg.changed.connect(lambda i: self.set_accent_mode(items[i]))
            g.add(Row('Accent', seg))
        else:
            seg = Segmented(['RUNKIT Free'], 0)
            seg.setToolTip('Gradient, Animated and Rainbow looks come with VIP')
            wrap = QWidget()
            wrap_lay = QHBoxLayout(wrap)
            wrap_lay.setContentsMargins(0, 0, 0, 0)
            wrap_lay.setSpacing(8)
            wrap_lay.addWidget(VipPill('VIP looks', 66), 0, Qt.AlignVCenter)
            wrap_lay.addWidget(seg)
            g.add(Row('Accent', wrap))
        chips = AccentChips(self.ctx)
        chips.picked.connect(self.pick_accent)
        g.add(Row('Color', chips)).setVisible(mode != 'rainbow')
        speeds = ['slow', 'normal', 'fast']
        speed_seg = Segmented(['Slow', 'Normal', 'Fast'], speeds.index(cfg.get('accent_speed', 'normal')) if cfg.get('accent_speed', 'normal') in speeds else 1)
        speed_seg.changed.connect(lambda i: (self.ctx.set('accent_speed', speeds[i]), self.sync_accent()))
        speed_row = g.add(Row('Speed', speed_seg))
        speed_row.setVisible(mode in ('animated', 'rainbow'))
        self.accent_ws.append((seg, chips, speed_seg, speed_row))

    def sync_accent(self):
        cfg = self.ctx.cfg
        items = ['solid', 'gradient', 'animated', 'rainbow']
        speeds = ['slow', 'normal', 'fast']
        mode = E.look_cfg(cfg).get('accent_mode')
        mode = mode if mode in items else 'solid'
        for seg, chips, speed_seg, speed_row in self.accent_ws:
            seg.setIndex(items.index(mode) if E.VIP else 0)
            seg.update()
            chips.update()
            speed_seg.setIndex(speeds.index(cfg.get('accent_speed', 'normal')) if cfg.get('accent_speed') in speeds else 1)
            speed_seg.update()
            speed_row.setVisible(mode in ('animated', 'rainbow'))
            chips.parentWidget().setVisible(mode != 'rainbow')

    def set_accent_mode(self, mode):
        cfg = self.ctx.cfg
        if mode in ('gradient', 'animated') and not cfg.get('accent2'):
            c = QColor(cfg.get('accent', '#FFC83D'))
            hue = c.hsvHueF() if c.hsvHueF() >= 0 else 0.0
            self.ctx.set('accent2', QColor.fromHsvF((hue + 0.12) % 1.0, max(c.hsvSaturationF(), 0.5), c.valueF()).name().upper())
        self.ctx.set('accent_mode', mode)
        self.sync_accent()

    def pick_accent(self, item):
        kind, value = item
        if kind == 'solid':
            self.ctx.set('accent', value)
        elif kind == 'grad':
            self.ctx.set('accent2', value[1])
            self.ctx.set('accent', value[0])
        else:
            self.custom_accent()
        self.sync_accent()

    def custom_accent(self):
        cfg = self.ctx.cfg
        is_grad = E.look_cfg(cfg).get('accent_mode') in ('gradient', 'animated')
        initial = [cfg.get('accent', '#FFC83D')] + ([cfg.get('accent2') or cfg.get('accent', '#FFC83D')] if is_grad else [])
        res = pick_colors(
            self,
            'Gradient' if is_grad else 'Accent color',
            initial,
            on_preview=lambda c: self.ctx.preview_look(c[0], c[1] if len(c) > 1 else None),
            recents=cfg.get('recent_colors', []),
            note='Click Start or End to edit that side.' if is_grad else None,
        )
        if res:
            if is_grad:
                self.ctx.set('accent2', res[1])
            self.ctx.set('accent', res[0])
            self.remember_colors(res)
        self.ctx.preview_look()

    def remember_colors(self, hexes):
        old = [h for h in self.ctx.cfg.get('recent_colors', []) if h not in hexes]
        self.ctx.set('recent_colors', (list(hexes) + old)[:12])

    def set_background(self, v):
        if v == 'custom':
            missing = not self.ctx.cfg.get('menu_bg')
            if missing:
                self.ctx.set('menu_bg', BG_DEFAULT)
            self.ctx.set('menu_theme', 'custom')
            self.bg_row.setVisible(True)
            if missing:
                self.pick_background()
            return
        self.ctx.set('menu_theme', v)
        self.bg_row.setVisible(False)

    def pick_background(self):
        cfg = self.ctx.cfg
        res = pick_colors(
            self,
            'Background color',
            [cfg.get('menu_bg') or BG_DEFAULT],
            on_preview=lambda c: self.ctx.preview_look(bg=c[0]),
            presets=BG_PRESETS,
            recents=cfg.get('recent_colors', []),
            note='Any colour works: RUNKIT keeps it dark, so text stays easy to read.',
        )
        if res:
            self.ctx.set('menu_bg', res[0])
            self.remember_colors(res)
            self.bg_chip.set_color(res[0])
        self.ctx.preview_look()

    def reset_menu(self):
        self.bg_row.setVisible(False)
        for key, value in MENU_DEFAULTS.items():
            self.ctx.set(key, value)
            w, values = self.menu_w[key]
            if values is not None:
                w.setIndex(values.index(value))
            else:
                w.setValue(value)
                w.update()

    def reset_hud(self):
        for key, value in HUD_DEFAULTS.items():
            self.ctx.set(key, value)
            w, values = self.hud_w[key]
            if values is not None:
                w.setIndex(values.index(value))
            elif isinstance(w, CheckRow):
                w.setChecked(value)
            else:
                w.setValue(value)
                w.update()
        self.refresh_preview()

    def refresh_preview(self):
        it = self.nav.current()
        if it:
            card = self.ctx.item_card(it, flat=False)
        else:
            card = self.ctx.hover_card('vip_key_4')
        self.preview.set_card(card, self.ctx.card_view_scale())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.refresh_preview)

    def set_bind_state(self, key, value, error):
        self.binds[key].set_value(value, error)


class MenuWindow(QWidget):
    def __init__(self, ctx):
        detached = ctx.cfg.get('display', 'overlay') == 'panel'
        super().__init__(None, Qt.FramelessWindowHint if detached else Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.ctx = ctx
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle('RUNKIT')
        self.setFixedSize(860, 560)
        self.backdrop = None
        outer = QHBoxLayout(self)
        outer.setContentsMargins(1, 3, 1, 1)
        outer.setSpacing(0)
        self.sidebar = Sidebar(self.show_page)
        outer.addWidget(self.sidebar)
        right = QVBoxLayout()
        right.setSpacing(0)
        outer.addLayout(right, 1)
        self.header = Header(ctx.close_menu)
        right.addWidget(self.header)
        self.stack = PageStack()
        right.addWidget(self.stack, 1)
        self.home = HomePage(ctx, self.show_page)
        self.cards = HoverCardsPage(ctx, self.open_style)
        self.browser = BrowserPage(ctx)
        self.settings = SettingsPage(ctx)
        self.cargo = CargoPage(ctx)
        self.launder = LaunderPage(ctx)
        self.states = StatesPage(ctx)
        self.guide = GuidePage(ctx, self.show_page)
        self.pages = {
            'home': (self.home, 'Home', None),
            'guide': (self.guide, 'Get started', None),
            'cards': (self.cards, 'Hover Cards', self.cards.subtabs),
            'browser': (self.browser, 'Keys', None),
            'cargo': (self.cargo, 'Cargo', self.cargo.subtabs),
            'launder': (self.launder, 'Laundering', self.launder.subtabs),
            'states': (self.states, 'Servers', self.states.subtabs),
            'settings': (self.settings, 'Settings', self.settings.subtabs),
        }
        if E.VIP:
            self.grow = GrowPage(ctx)
            self.bench = BenchPage(ctx)
            self.raid = RaidPage(ctx)
            self.pages['grow'] = (self.grow, 'Grow Timers', self.grow.subtabs)
            self.pages['bench'] = (self.bench, 'Workbenches', self.bench.subtabs)
            self.pages['raid'] = (self.raid, 'Raid Alarm', self.raid.subtabs)
        else:
            for pid, title in (('grow', 'Grow Timers'), ('bench', 'Workbenches'), ('raid', 'Raid Alarm')):
                self.pages[pid] = (VipPage(pid), title, None)
        for pid in ('home', 'guide', 'cards', 'browser', 'cargo', 'grow', 'bench', 'launder', 'raid', 'states', 'settings'):
            self.stack.add_page(self.pages[pid][0])
        self.show_page('home')
        self.finder = Finder(self, self.settings.search_field)

    def apply_look(self):
        self.sidebar.set_compact(th.MENU['sidebar'] == 'icons')
        w, h = th.MENU_SIZES.get(th.MENU['size'], th.MENU_SIZES['normal'])
        if (w, h) != (self.width(), self.height()):
            self.setFixedSize(w, h)
        for child in self.findChildren(QWidget):
            child.update()
        self.update()

    def open_style(self):
        self.show_page('settings')
        self.settings.subtabs.set_index(0)
        self.settings.stack.setCurrentIndex(0)

    def open_audio(self):
        self.show_page('settings')
        self.settings.subtabs.set_index(2)
        self.settings.stack.setCurrentIndex(2)

    def sync_switches(self):
        for page in (self.home, self.cards):
            for key, sw in page.switches:
                sw.setChecked(self.ctx.cfg.get(key, True))

    def open_guide(self, step=None):
        self.show_page('guide')
        self.guide.start_at(step)

    def guide_changed(self):
        self.home.refresh_setup()
        self.guide.refresh()

    def show_page(self, pid):
        if getattr(self, 'finder', None) is not None:
            self.finder.hide()
        page, title, subtabs = self.pages[pid]
        if pid == 'guide':
            self.guide.refresh()
        elif pid == 'home':
            self.home.refresh_setup()
        self.stack.setCurrentWidget(page)
        self.header.set_page(title, subtabs, pid)
        self.header.set_action(getattr(page, 'header_action', None))
        self.sidebar.set_active(pid)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            if self.windowHandle():
                self.windowHandle().startSystemMove()
                return
            return

    def moveEvent(self, e):
        self.ctx.menu_moved(self.pos())
        if th.glass():
            self.update()

    def set_backdrop(self, b):
        self.backdrop = b
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.ctx.close_menu()
            return

    def paintEvent(self, e):
        p = painter(self)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), th.mr(6), th.mr(6))
        glass = th.glass()
        if glass:
            th.glass_window(p, path, QRectF(0, 0, self.width(), self.height()), self.backdrop, self.pos())
        else:
            p.fillPath(path, QColor(th.WIN))
        if th.brand():
            p.save()
            p.setClipPath(path)
            th.siren_glow(p, QRectF(0, 0, self.width(), self.height()), 0.15)
            p.restore()
        th.anim_glow(p, path, QRectF(0, 0, self.width(), self.height()), 0.14 if glass else 0.2)
        p.save()
        p.setClipPath(path)
        bar = QRectF(0, 0, self.width(), 3)
        p.fillRect(bar, th.accent_brush(bar))
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 44) if glass else QColor(th.LINE2), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
