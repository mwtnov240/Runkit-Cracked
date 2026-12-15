import json
import os
import subprocess
import sys
import threading
import time
import traceback
from PySide6.QtCore import Qt, QObject, Signal, QTimer, QPoint, QRectF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QGuiApplication
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QMenu, QWidget
from PySide6.QtNetwork import QLocalServer, QLocalSocket
import config
import edition as E
import lang
import guide
import serverscroll
from widgets import QuickTips
import theme as th
import winapi
import gamescreen
from cardview import Card, ensure_png_icons, split_place
from engine import Engine, log
from logwatch import LogWatcher, TRUNK, SHELF
import cargo
import cargohover
import cv2
import numpy as np
import tidy
from menu import MenuWindow
import overlays
from overlays import CardWindow, Watermark, PopStack
from livepanel import LivePanel
from timefmt import clock
import launder
import states
import taskbar
import glass
import sound

if E.VIP:
    import afk
    import benchread
    import benches
    import phone
    import raid
    import surrender
    from growalerts import GrowAlerts, alert_flags
    from growpage import fmt_left
    from growread import GrowModel, farm_of
    from growscan import GrowScan, describe, money, table_value
    from growwatch import GrowRecorder, OUT as GROW_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
BINDS = ('menu_key', 'toggle_key', 'quit_key', 'key_cards_key', 'cargo_cards_key',
         'grow_key', 'bench_key', 'launder_key', 'states_key')
IPC = 'RUNKIT_ipc'
NOTICE_GAP = 12.0
UNDO_SECONDS = 20


def agree(a, b):
    if a is None or b is None or len(a) != len(b):
        return None
    out = []
    for x, y in zip(a, b):
        if x is not None and y is not None and x != y:
            return None
        out.append(x if x is not None else y)
    return tuple(out)


class HotkeyBridge(QObject):
    fired = Signal(str)


def tray_icon():
    return QIcon(os.path.join(HERE, 'runkit.ico'))


class Runkit(QObject):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.cfg = config.load()
        gamescreen.set_choice(self.cfg.get('game_screen', 'auto'))
        lang.set_lang(self.cfg.get('lang', 'en'))
        th.apply_accent(E.look_cfg(self.cfg))
        th.set_hud(self.cfg)
        th.set_menu(self.cfg)
        app.setStyleSheet(th.app_qss())
        self.keys = json.load(open(os.path.join(HERE, 'keys.json'), encoding='utf-8'))
        ensure_png_icons()
        self.recent = []
        self.return_hwnd = None
        self.binding = False
        self.game_hwnd = 0
        self.game_size = None
        self.game_k = 1.0
        self.game_fg = False
        self.game_fg_hwnd = 0
        self.wm_front_at = 0.0
        self.card_cache = {}
        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.timeout.connect(lambda: config.save(self.cfg))
        self.engine = Engine(self.cfg)
        self.engine.show_card.connect(self.on_show_card)
        self.engine.hide_card.connect(lambda: self.card_win.hide())
        self.engine.identified.connect(self.on_identified)
        self.logw = LogWatcher()
        try:
            log(tidy.tidy_all())
        except Exception as G:
            log(f'tidy error {G}')
        self.scan = None
        self.player = sound.Player(log)
        self.start_player = sound.Player(log, 'runkit_start')
        self.raid_player = sound.Player(log, 'runkit_raid')
        self.raid_repeats = []
        self.botlink_note = None
        self.awake_on = False
        self.game_seen = False
        self.game_gone_at = None
        self.min_warned = False
        self.grow_toasts = 0
        self.burst = None
        self.start_player.load(sound.sound_path(self.cfg, 'start'))
        if E.VIP:
            self.grow = GrowRecorder(self.cfg)
            self.raids = raid.Raids()
            self.raid_watch = raid.RaidWatch(self.raids, self.cfg, log)
            self.phone = phone.Phone(self.cfg, log)
            self.pager = phone.Pager()
            self.linker = phone.Linker()
            self.botlink = phone.BotLink()
            if not phone.valid_topic(self.cfg.get('phone_ntfy_topic', '')):
                self.cfg['phone_ntfy_topic'] = phone.new_topic()
                config.save(self.cfg)
            self.grow.role = self.logw.role
            self.logw.event.connect(self.grow.on_event)
            self.grow.session_started.connect(self.on_grow_session)
            self.grow.changed.connect(lambda: self.menu.grow.refresh() if self.menu.isVisible() else None)
            self.grow_model = GrowModel()
            self.grow_model.here = self.cfg.get('grow_farm_here', 1) if self.cfg.get('grow_farms', 1) == 2 else 1
            self.farm_hist = [(0.0, self.grow_model.here)]
        self.card_win = CardWindow()
        self.cargo_win = CardWindow()
        self.tile_win = CardWindow()
        self.tiles = cargohover.CargoTiles()
        self.tiles_lock = threading.Lock()
        self.trunk_busy = False
        self.trunk_checked = 0.0
        self.timer_busy = False
        self.timer_checked = 0.0
        self.timer_result = None
        self.timer_prev = None
        self.trunk_result = None
        self.trunk_pending = None
        self.tile_at = None
        self.tile_since = 0.0
        self.tile_busy = False
        self.tile_result = None
        self.tile_shown = None
        self.tile_checked = 0.0
        self.cargo_log = cargo.CargoLog()
        self.cargo_history = []
        self.cargo_hide_at = 0.0
        self.cargo_ref = None
        self.cargo_check_at = 0.0
        self.cargo_moved = 0
        self.cargo_gen = 0
        self.cargo_busy = False
        self.cargo_diff = None
        self.cargo_pending = None
        self.cargo_shown = None
        self.logw.event.connect(self.on_log_event)
        self.bench_last = None
        if E.VIP:
            self.bench_model = benches.BenchModel()
            self.bench_watch = benches.BenchWatch(self.bench_model, self.cfg, self.on_bench_change, log)
            self.logw.event.connect(self.on_bench_event)
            self.bench_alerts = benches.BenchAlerts()
        self.desk = launder.Desk()
        self.desk_alerts = launder.DeskAlerts()
        self.desk_watch = launder.DeskWatch(self.desk, self.cfg, self.pop, log, self.desk.save)
        self.logw.event.connect(self.desk_watch.on_event)
        self.states = states.States()
        self.states_alerts = states.StatesAlerts()
        self.states_watch = states.StatesWatch(self.states, self.cfg, log, self.on_states_change)
        self.states_feed = states.TrackerFeed(self.states, self.cfg, log, self.on_states_change)
        self.states_watch.on_mine = self.on_states_mine
        for D in getattr(self.logw, 'primed', []):
            if D['kind'] in ('role', 'net'):
                self.states_watch.on_event(D)
        self.states_watch.picked = None
        self.logw.event.connect(self.states_watch.on_event)
        self.states_watch.scroll = serverscroll.ServerScroll(
            self.cfg, log, self.pop, front=self.game_in_front, model=self.states)
        if E.VIP:
            self.afk = afk.AntiAfk(self.cfg, log, self.pop, front=self.game_in_front, kicked=self.afk_kicked)
            self.afk.prime(getattr(self.logw, 'primed', []))
            self.logw.event.connect(self.afk.on_event)
            if self.cfg.get('bench_watch', True):
                try:
                    H = self.bench_watch.replay(getattr(self.logw, 'primed', []))
                    self.bench_model.save()
                    log(f'bench: caught up on {H} log events from before start')
                except Exception:
                    log('bench replay error ' + traceback.format_exc())
        self.watermark = Watermark()
        self.watermark.set_user(E.USER)
        if E.USER:
            log(f'signed in as {E.USER} ({E.label()})')
        self.pops = PopStack()
        if E.VIP:
            self.alerts = GrowAlerts()
        self.alert_at = 0
        self.menu = MenuWindow(self)
        self.menu.apply_look()
        self.menu.setWindowOpacity(self.cfg['menu_opacity'])
        self.panel = None
        self.apply_display()
        self.bridge = HotkeyBridge()
        self.bridge.fired.connect(self.on_hotkey)
        self.hotkeys = winapi.Hotkeys(self.bridge.fired.emit)
        self.hotkeys.start()
        self.hotkeys_active = None
        self.tray = QSystemTrayIcon(tray_icon(), self)
        self.tray.setToolTip('RUNKIT')
        tray_menu = QMenu()
        tray_menu.setStyleSheet(
            f"QMenu{{background:{th.solid('FIELD')};color:{th.TEXT};"
            f"border:1px solid {th.solid('LINE2')};padding:4px;}}"
            "QMenu::item{padding:5px 18px;}"
            "QMenu::item:selected{background:#2A2C33;}")
        tray_menu.setFont(th.font(12.5))
        tray_menu.addAction('Open menu', self.open_menu)
        self.tray_toggle = tray_menu.addAction('Hover cards on / off', self.toggle_cards)
        tray_menu.addSeparator()
        tray_menu.addAction('Quit RUNKIT', self.quit)
        self.tray_menu = tray_menu
        self.tray.setContextMenu(tray_menu)
        self.tray.activated.connect(lambda r: self.toggle_menu() if r == QSystemTrayIcon.Trigger else None)
        self.tray.show()
        QLocalServer.removeServer(IPC)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self.on_ipc)
        self.server.listen(IPC)
        self.log_polled = 0.0
        self.fast = QTimer(self)
        self.fast.timeout.connect(self.tick)
        self.fast.start(30)
        self.slow = QTimer(self)
        self.slow.timeout.connect(self.sync)
        self.slow.start(250)
        self.anim = QTimer(self)
        self.anim.setTimerType(Qt.PreciseTimer)
        self.anim.timeout.connect(self.anim_tick)
        self.sync_anim()
        self.sync()
        log(f'RUNKIT start, dpr {self.dpr()}, config {self.cfg}')
        if self.cfg.get('start_sound', True):
            QTimer.singleShot(400, lambda: self.test_sound('start'))
        if self.cfg['startup_popup']:
            QTimer.singleShot(400, lambda: self.pop(
                'RUNKIT is running',
                f'[{self.short(self.cfg["menu_key"])}] menu   [{self.cfg["toggle_key"]}] hover cards'))
        if self.cfg['open_menu_on_launch']:
            QTimer.singleShot(300, self.open_menu)

    def on_ipc(self):
        conn = self.server.nextPendingConnection()
        if conn is None:
            return
        conn.waitForReadyRead(500)
        cmd = bytes(conn.readAll()).decode('utf-8', 'ignore').strip()
        reason = cmd == 'quit-safe' and self.busy_reason()
        conn.write((f'busy: {reason}' if reason else 'ok').encode())
        conn.flush()
        conn.waitForBytesWritten(500)
        conn.disconnectFromServer()
        log(f'ipc {cmd}' + (f' refused ({reason})' if reason else ''))
        if reason:
            return
        if cmd in ('quit', 'quit-safe'):
            self.quit()
            return
        if cmd == 'toggle':
            self.toggle_menu()
            return
        if cmd.startswith('page:') and cmd[5:] in self.menu.pages:
            if not self.menu.isVisible() or self.menu.stack.currentWidget() is not self.menu.pages[cmd[5:]][0]:
                self.open_page(cmd[5:])
            return
        self.open_menu()

    def busy_reason(self):
        if self.scan is not None:
            return f'grow scan running (farm {self.scan.farm}, {len(self.scan.done)} tables so far)'
        return ''

    def dpr(self):
        return QGuiApplication.primaryScreen().devicePixelRatio()

    def short(self, bind):
        if bind == 'INSERT':
            return 'INS'
        return bind

    def short_name(self, kid):
        B, C = split_place(self.keys[kid])
        return B

    def save_soon(self):
        self.save_timer.start(400)

    def anchor_rect(self):
        A = self.dpr()
        if self.game_hwnd:
            D, E_, F, G = gamescreen.picture(self.game_hwnd)
            return (D / A, E_ / A, F / A, G / A)
        B = QGuiApplication.primaryScreen().geometry()
        return (B.left(), B.top(), B.right(), B.bottom())

    def wm_game_front(self, menu_front):
        B = time.monotonic()
        if self.game_fg or menu_front or winapi.is_own_window(winapi.foreground()[0]):
            self.wm_front_at = B
        return B - self.wm_front_at < 1.5

    def wm_anchor(self):
        B = self.game_fg_hwnd
        if not winapi.usable_window(B):
            B = self.game_hwnd if winapi.usable_window(self.game_hwnd) else 0
        if B:
            C = self.dpr()
            D, E_, F, G = winapi.window_rect(B)
            return (D / C, E_ / C, F / C, G / C)
        return self.anchor_rect()

    def place_pops(self):
        E_, B, C, F = self.wm_anchor()
        D = B + 14 + (self.watermark.height() + 8 if self.watermark.isVisible() else 0)
        self.pops.place(C - 16, D)

    def pop(self, title, line, seconds=4.0):
        self.place_pops()
        self.pops.push('info', title, line, seconds)

    def play_alert(self, kind):
        B, C = {
            'harvest': ('sound_harvest', False),
            'soon': ('sound_soon', False),
            'ready': ('sound_ready', True),
        }.get(kind, (None, False))
        if B:
            if self.cfg.get(B, C):
                self.test_sound('alert')
                return
            return

    def sync_anim(self):
        if th.animated() and not self.anim.isActive():
            self.anim.start(60)
            return
        if not th.animated():
            if self.anim.isActive():
                self.anim.stop()
                return

    def anim_tick(self):
        for B in (self.menu, self.card_win, self.cargo_win, self.tile_win, self.watermark, self.panel):
            if B is not None:
                if B.isVisible():
                    B.update()

    def repaint_accent(self):
        self.card_cache.clear()
        self.refresh_card_views()
        for B in (self.menu, self.card_win, self.watermark, self.pops, self.panel):
            if B is not None:
                B.update()
        for B in self.menu.findChildren(QWidget):
            B.update()

    def preview_look(self, accent=None, end=None, bg=None):
        B = accent
        if B:
            th.set_accent(B, end, E.look_cfg(self.cfg).get('accent_mode') == 'animated')
        else:
            th.apply_accent(E.look_cfg(self.cfg))
        th.set_menu(dict(self.cfg, menu_theme='custom', menu_bg=bg) if bg else self.cfg)
        QApplication.instance().setStyleSheet(th.app_qss())
        self.menu.apply_look()
        self.repaint_accent()

    def test_sound(self, which='alert'):
        B = which
        C = {'start': self.start_player, 'raid': self.raid_player}.get(B, self.player)
        try:
            C.play(sound.sound_path(self.cfg, B), sound.sound_volume(self.cfg, B))
            return
        except Exception as D:
            log(f'sound error {D}')

    def choose_sound(self, path, which='alert'):
        A = which
        try:
            B = sound.keep_copy(path)
            self.set(sound.SOUNDS[A]['file'], B)
        except OSError as D:
            log(f'sound: copy failed {D}')
            B = path
        log(f'sound: {A} now {B}')
        self.test_sound(A)

    def notify(self, kind, title, line):
        D = kind
        C = line
        B = title
        self.play_alert(D)
        log(f'alert {D}: {B} | {C}')
        if self.panel_mode():
            self.pops.push(D, B, C, self.cfg.get('grow_alert_seconds', 9), clock(time.time()))
            if self.cfg.get('panel_toasts', True) and QSystemTrayIcon.supportsMessages():
                self.tray.showMessage(B, C, QSystemTrayIcon.Information, int(self.cfg.get('grow_alert_seconds', 9) * 1000))
            return
        if not self.game_fg and self.cfg.get('grow_alert_windows', True) and QSystemTrayIcon.supportsMessages():
            self.tray.showMessage(B, C, QSystemTrayIcon.Information, int(self.cfg.get('grow_alert_seconds', 9) * 1000))
            return
        self.place_pops()
        self.pops.push(D, B, C, self.cfg.get('grow_alert_seconds', 9), clock(time.time()))

    def raid_alert(self, test=False):
        B = test
        C = time.time()
        E_ = 'Your base is under attack!'
        F = self.raids.current()
        if B:
            D = 'Test: this is what the raid alarm looks like'
        else:
            D = f'Raid shield by your minimap since {raid.clock(F["start"] if F else C)}'
        log(f'raid: {"test " if B else ""}alarm{"" if self.game_fg else " (ROB RUN in the background)"}')
        self.place_pops()
        self.pops.push('raid', E_, D, self.cfg.get('raid_pop_seconds', 20), clock(C))
        if self.cfg.get('raid_sound', True):
            self.test_sound('raid')
        if not B and not self.game_fg and self.cfg.get('raid_repeat', True):
            self.raid_repeats = [C + 9, C + 18]
        G = self.cfg.get('panel_toasts', True) if self.panel_mode() else False
        if (G or (not B and not self.game_fg and self.cfg.get('raid_windows', True))) and QSystemTrayIcon.supportsMessages():
            self.tray.showMessage(E_, D, QSystemTrayIcon.Critical, 15000)
        if not B:
            if not self.game_fg:
                if self.cfg.get('raid_flash', True):
                    if self.game_hwnd:
                        winapi.flash_window(self.game_hwnd)

    def phone_away(self):
        return self.cfg.get('phone_when', 'away') == 'always' or self.afk.real_idle() >= phone.AWAY

    def game_in_front(self):
        return bool(self.game_hwnd) and winapi.user32.GetForegroundWindow() == self.game_hwnd

    def afk_kicked(self, at):
        B = 'kick'
        if self.phone.ready() and self.afk.real_idle() >= phone.AWAY and phone.wants(self.cfg, B):
            self.phone.send(
                'ROB RUN: kicked to the main menu',
                "You're not in a server, so raids can't be seen. Join again to stay online.",
                B, urgent=False)
            log('phone: kicked to the main menu, told the phone')

    def phone_link_send(self, ch):
        A = ch
        C = phone.link_key(self.cfg, A)
        if not C:
            self.pop('Link your phone',
                     'Paste your Discord webhook link first' if A == 'discord'
                     else 'The ntfy topic is missing: make a new one', 5)
            return False
        D = self.linker.start(A, C, time.time())
        self.phone.send_one(
            A,
            f'RUNKIT link code: {D}',
            f'Type {D} in RUNKIT (Raid Alarm > Phone) to link this phone.',
            'link')
        log(f'phone: link code sent to {A}')
        return True

    def phone_link_check(self, text):
        D = self.linker.waiting(time.time())
        C = self.linker.check(text, self.cfg, time.time())
        if C == 'linked':
            B = D[0]
            self.set('phone_links', self.cfg['phone_links'])
            self.set(f'phone_{B}', True)
            log(f'phone: {B} linked')
            self.pop('Phone linked', f"Raid alerts will go to {phone.NAMES[B]} while you're away", 6)
        return C

    def phone_link_bot(self):
        self.botlink_note = None
        self.botlink.start()
        log('phone: asked RUNKIT BOT for a link code')

    def phone_link_bot_cancel(self):
        self.botlink.cancel()
        self.botlink_note = None

    def phone_unlink(self, ch, tell=True):
        B = dict(self.cfg.get('phone_links') or {})
        B.pop(ch, None)
        self.set('phone_links', B)
        if ch == 'bot':
            C = self.cfg.get('phone_bot_key', '')
            if C and tell:
                threading.Thread(target=lambda: self._quiet(phone.bot_call, '/v1/unlink', None, C), daemon=True).start()
        self.set('phone_bot_key', '')
        self.set('phone_bot_name', '')
        log(f'phone: {ch} unlinked')

    @staticmethod
    def _quiet(fn, *args):
        try:
            fn(*args)
        except Exception:
            return

    def phone_forward(self, source, title, line):
        B = source
        if not E.VIP:
            return
        if phone.wants(self.cfg, B) and self.phone.ready() and self.phone_away():
            self.phone.send(title, line, B, urgent=False)
            log(f'phone: {B} alert sent')

    def phone_test(self):
        B = 'Phone alerts'
        if not self.phone.ready():
            self.pop(B, 'Link your phone first (Raid Alarm > Phone)', 5)
            return
        self.phone.send('RUNKIT test: alerts work',
                        'This is how a raid or timer alert will look and sound.', 'test')
        self.pop(B, 'Sending a test to your phone…', 4)

    def phone_tick(self):
        Q = 'error'
        P = 'expired'
        D = time.time()
        J = self.phone.ready()
        C = self.raids.current()
        if J:
            K = self.pager.step(D, self.raids.active(), C['start'] if C else None,
                                self.phone_away(), self.cfg.get('phone_repeat', True))
            if K == 'first':
                self.phone.send('ROB RUN: your base is under attack!',
                                f'Raid shield up since {raid.clock(C["start"])}.')
                log('phone: raid alert sent')
            elif K == 'again':
                self.phone.send('ROB RUN: still under attack',
                                f'Raid shield up for {raid.span(D - C["start"])} (since {raid.clock(C["start"])}).')
                log('phone: raid reminder sent')
        for B in self.botlink.drain():
            if B[0] == 'linked':
                S, R, L = B
                self.set('phone_bot_key', R)
                self.set('phone_bot_name', L)
                M = dict(self.cfg.get('phone_links') or {})
                M['bot'] = phone.link_key(self.cfg, 'bot')
                self.set('phone_links', M)
                self.set('phone_bot', True)
                self.botlink_note = None
                log('phone: Discord DM linked')
                self.pop('Discord linked', f"Alerts will DM @{L} while you're away", 6)
            elif B[0] == P:
                self.botlink_note = (P, 'The code ran out. Get a new one.')
            elif B[0] == Q:
                self.botlink_note = (Q, f"Couldn't reach RUNKIT BOT: {B[1]}")
                log(f'phone: link code failed: {B[1]}')
        for T, E_, F in self.phone.drain():
            I = '  ·  '.join(f'{A} {"sent" if B else C}' for A, B, C in F)
            log(f'phone: {E_}: {I}')
            if any(phone.NAMES['bot'] == A and B == phone.BOT_ERRORS['unlinked']
                   for A, C, B in F):
                self.phone_unlink('bot', tell=False)
                self.pop('Discord unlinked',
                         'Stop alerts was pressed in Discord. Link again in Raid Alarm > Phone.', 8)
            if E_ == 'link':
                N = all(B for A, B, C in F)
                self.pop('Link code sent' if N else 'Link code not sent',
                         'Check your phone and type the code in RUNKIT' if N else I, 6)
            elif E_ == 'test' or not all(B for A, B, C in F):
                self.pop('Phone test' if E_ == 'test' else 'Phone alert', I, 6)
        G = self.cfg.get('raid_watch', True) if J else False
        if self.game_hwnd:
            self.game_seen = True
            self.game_gone_at = None
            O = bool(winapi.user32.IsIconic(self.game_hwnd))
            if O and G and not self.min_warned:
                self.pop('ROB RUN is minimized',
                         "Raids can't be seen while it's minimized. Leave it open (tabbed out is fine).", 10)
                log('phone: warned that the game is minimized')
            self.min_warned = O
        elif self.game_seen:
            if self.game_gone_at is None:
                self.game_gone_at = D
            elif D - self.game_gone_at > 20:
                self.game_seen = False
                if G and self.cfg.get('phone_game_closed', True) and self.afk.real_idle() >= phone.AWAY:
                    self.phone.send('ROB RUN closed',
                                    "RUNKIT can't see raids until the game is open again.",
                                    'closed', urgent=False)
                    log('phone: game closed while away, told the phone')
                elif G:
                    self.pop('Raid alarm paused',
                             'ROB RUN closed. You need to be online in the game for raids to be seen.', 10)
                    log('phone: game closed, raid alarm paused')
        H = bool((G and self.cfg.get('phone_keep_awake', True) or self.afk.on()) and self.game_hwnd)
        if H != self.awake_on:
            winapi.keep_awake(H)
            self.awake_on = H
            log(f'phone: keep the PC awake {"on" if H else "off"}')

    def raid_tick(self):
        D = 'end'
        if not E.VIP:
            return
        self.raid_watch.tick(self.game_hwnd, self.game_fg)
        for B in self.raid_watch.events():
            C = self.raids.current()
            if B == 'start':
                self.raid_alert()
                continue
            if B == 'resume':
                log('raid: shield back, same raid (no second alarm)')
                continue
            if B == D and C:
                log(f'raid: shield gone, raid over (lasted {raid.span(C["end"] - C["start"])})')
                self.raid_repeats = []
        if self.raid_repeats and not self.game_fg:
            if not self.raids.active():
                self.raid_repeats = []
            elif time.time() >= self.raid_repeats[0]:
                self.raid_repeats.pop(0)
                self.test_sound('raid')
        self.phone_tick()

    def check_alerts(self):
        B = time.time()
        if B - self.alert_at < 1.0:
            return
        self.alert_at = B
        if B - getattr(self, 'guide_at', 0) >= 3:
            self.guide_at = B
            self.guide_tick()
        F = [('grow', self.alerts.check(self.grow_model.view(B), self.cfg, B)),
             ('bench', self.bench_alerts.check(self.bench_model.view(self.cfg, B), self.cfg, B))] if E.VIP else []
        F += [('launder', self.desk_alerts.check(self.desk, self.cfg, B)),
              ('servers', self.states_alerts.check(self.states, self.cfg, B))]
        for G, H in F:
            for I, C, D in H:
                self.notify(I, C, D)
                self.phone_forward(G, C, D)

    def states_find(self):
        C = 'Find my server'
        B = self.states_watch
        if B.armed():
            B.arm(0)
        elif not self.game_hwnd:
            self.pop(C, 'Start ROB RUN first', 4)
        else:
            B.arm(120)
            self.pop(C, 'Open the game menu (Esc): RUNKIT reads SERVER: from it', 8)
        if getattr(self, 'menu', None) is not None:
            self.menu.states.sync_find()

    def on_states_mine(self, sid, how, armed):
        B = self.states
        C = B.d['states'].get(sid)
        D = 'Not in the server list yet'
        if C:
            E_, G = B.opened(C)
            F = B.tab_of(C)
            if E_ is not None:
                D = f'{F + "  ·  " if F else ""}Federal Raid {states.when(E_ + states.RAID, time.time())}'
                self.pop(f'Your server: {sid}', D, 7 if armed else 5)
        if getattr(self, 'menu', None) is not None:
            self.menu.states.sync_find()
            if self.menu.isVisible():
                self.menu.states.refresh()

    def on_states_change(self):
        A = getattr(self, 'menu', None)
        if A is not None and A.isVisible():
            A.states.refresh()

    def on_bench_event(self, ev):
        if self.cfg.get('bench_watch', True):
            self.bench_watch.on_event(ev)

    def on_bench_change(self, kind, info, quiet=False):
        G = quiet
        F = info
        E_ = kind
        D = self.bench_model
        D.save()
        if E_ == 'placed':
            C, H = F
            B = C['slots'][H]
            self.bench_last = (benches.sure_cid(B), B['start'])
            if G:
                return
            if self.cfg.get('bench_pop_placed', True):
                K = (f'  ·  slot {benches.slot_name(D.num, C["id"])}'
                     if len(C['slots']) > 1 else '')
                self.pop(f'{benches.shown_name(B)} on {D.label(C["id"])}',
                         f'Opens at {clock(B["start"] + B["total"])}{K}', 5)
        elif E_ == 'collected' and not G and self.cfg.get('bench_pop_placed', True):
            C, H, B = F
            self.pop(f'{benches.shown_name(B)} collected',
                     f'{D.label(C["id"])} is free', 4)
        elif E_ == 'full' and not G:
            self.pop('Cargo on a workbench', 'Every slot looks busy  ·  check Workbenches (F4)', 6)
        elif E_ == 'named' and F and not G and self.cfg.get('bench_pop_placed', True):
            I = [A for A in F if not benches.sure_cid(A[2])]
            if I:
                C, H, B = I[0]
                L = f'  ·  and {len(I) - 1} more' if len(I) > 1 else ''
                self.pop(f'{D.label(C["id"])}: {benches.shown_name(B)}',
                         f"Worked out from your car's CARGO tab{L}", 5)
        J = getattr(self, 'menu', None)
        if J is not None and J.isVisible():
            J.bench.refresh()

    def table_label(self, tid):
        return self.grow_model.label(tid)

    def on_harvest(self, tid, at, ago=0.0, manual=False):
        D = tid
        E_ = ago
        B = self.grow_model
        F = at - ago
        C = []
        if self.cfg.get('grow_sync_harvest', True):
            C = B.harvest_round(D, F, self.cfg.get('grow_harvest_gap', 7.0))
        B.save()
        G = self.table_label(D)
        H = next((A for A in B.tables if A['id'] == D), None)
        I = clock(F + B.cycle(H)) if H else '?'
        J = (f'{G} was harvested ~{round(E_ / 60)} min ago' if E_ > 180
             else f'{G} harvested')
        K = (f'Timers started for {len(C) + 1} tables  ·  ready at {I}' if C
             else f'Timer started  ·  ready at {I}')
        log(f'harvest {G} at {clock(F)} ({"you marked it" if manual else "seen"}), also restarted {[A["id"] for A in C]}')
        if alert_flags(self.cfg)[2]:
            self.notify('harvest', J, K)

    def farm_at(self, at):
        B = self.farm_hist[0][1]
        for C, D in self.farm_hist:
            if C <= at:
                B = D
        return B

    def on_harvest_seen(self, at, aim):
        H = 'aim'
        G = 'live'
        F = 'n'
        E_ = 'farm'
        D = 'last'
        B = at
        C = self
        A = self.burst
        if A is None or B - A[D] > NOTICE_GAP:
            A = self.burst = {D: B, 'first': B, F: 0, E_: self.farm_at(B), H: aim, G: False}
            log(f'harvest notice at {clock(B)}: new burst for farm {A[E_]}')
        A[D] = max(A[D], B)
        A[F] += 1
        if A[F] < 2:
            return
        if not A[G]:
            A[G] = True
            return self.harvest_burst(A['first'], A[H], A[E_])
        self.harvest_burst(B, aim, A[E_])

    def harvest_burst(self, at, aim, farm):
        E_ = farm
        D = at
        A = self.grow_model
        G = self.cfg.get('grow_harvest_gap', 7.0)
        F = next((A for A in A.tables if A.get('last_aim') == aim and farm_of(A) == E_), None)
        C = []
        if F is not None:
            H = A.left(F, D)
            if H is not None and H <= 0:
                A.mark_harvested(F['id'], D, kind='assumed', start_min=D - 2)
                C.append(F)
            if self.cfg.get('grow_sync_harvest', True):
                C += A.harvest_round(F['id'], D, G)
        elif self.cfg.get('grow_sync_harvest', True):
            C = A.harvest_round(None, D, G, E_)
        if not C:
            if A.extend_round(D):
                A.save()
                log(f'still harvesting at {clock(D)}: round timers moved to {clock(A.round["until"])}')
            return
        A.save()
        J = C[0]
        I = clock(max(t['readings'][0][0] + A.cycle(t) for t in C))
        log(f'harvest seen at {clock(D)}, restarted {[A["id"] for A in C]}')
        if not alert_flags(self.cfg)[2]:
            return
        if len(C) == 1:
            self.notify('harvest', f'{self.table_label(J["id"])} harvested',
                        f'Timer started  ·  ready at {I}')
            return
        E_ = f'Farm {E_} harvested' if self.cfg.get('grow_farms', 1) == 2 else 'Harvest seen'
        self.notify('harvest', f'{E_}: timers started', f'{len(C)} tables  ·  ready at about {I}')

    def grow_harvested(self, tid):
        self.grow_reset([tid], tid)

    def grow_reset(self, tids, source):
        A = self.grow_model
        B = time.time()
        E_ = {t['id']: json.loads(json.dumps(t)) for t in A.tables if t['id'] in tids}
        C = [t for t in (A.mark_harvested(tid, B) for tid in tids) if t]
        if not C:
            return
        self.grow_undo = {
            'at': B,
            'source': source,
            'tables': E_,
            'farms': sorted({farm_of(t) for t in E_.values()}),
        }
        A.save()
        F = clock(max(B + A.cycle(t) for t in C))
        log(f'marked harvested {[t["id"] for t in C]} at {clock(B)}, ready at {F}')

    def grow_undo_source(self, farm=None):
        B = farm
        A = getattr(self, 'grow_undo', None)
        if not A:
            return
        if time.time() - A['at'] >= UNDO_SECONDS:
            return
        if B is not None and B not in A.get('farms', [B]):
            return
        return A['source']

    def grow_undo_reset(self, farm=None):
        C = farm
        A = getattr(self, 'grow_undo', None)
        if not A or C is None or C not in A.get('farms', [C]):
            return
        self.grow_undo = None
        if A and time.time() - A['at'] >= UNDO_SECONDS:
            return
        D = self.grow_model
        D.tables = [A['tables'].get(B['id'], B) for B in D.tables]
        D.save()
        log(f'undid harvest mark {list(A["tables"])}')

    def test_alert(self):
        self.place_pops()
        self.pops.push('ready', 'Table 1 is ready', '6 bushes ready  ·  1 of 6 tables done (test)',
                       self.cfg.get('grow_alert_seconds', 9), clock(time.time()))

    def set(self, key, value):
        B = key
        C = value
        D = 'menu_theme'
        self.cfg[B] = C
        self.save_soon()
        if B == 'game_screen':
            gamescreen.set_choice(C)
            log(f'game screen: {gamescreen.choice}')
        if B == 'lang':
            self.relang(C)
            return
        if B == 'display':
            log(f'display: cards and alerts {"in the RUNKIT panel (no overlays)" if C == "panel" else "over the game"}')
            self.rebuild_menu(3)
            return
        if B.startswith('hud_'):
            th.set_hud(self.cfg)
            self.card_cache.clear()
            self.card_win.hide()
            self.cargo_cancel()
            self.tile_hide()
            self.refresh_card_views()
            if self.panel is not None:
                self.panel.restyle()
            for F in (self.watermark, self.pops):
                F.update()
        if B in ('accent', 'accent2', 'accent_mode', 'accent_speed'):
            th.apply_accent(E.look_cfg(self.cfg))
            self.repaint_accent()
            self.tray.setIcon(tray_icon())
            self.sync_anim()
        elif B in ('menu_colors', 'menu_corners', 'menu_sidebar', 'menu_size', 'menu_bg'):
            th.set_menu(self.cfg)
            QApplication.instance().setStyleSheet(th.app_qss())
            self.menu.apply_look()
            if B == D and C == 'glass' and self.menu.isVisible():
                self.refresh_backdrop()
        elif B in ('grow_farm_here', 'grow_farms') and E.VIP:
            self.grow_model.here = self.cfg.get('grow_farm_here', 1) if self.cfg.get('grow_farms', 1) == 2 else 1
            if self.farm_hist[-1][1] != self.grow_model.here:
                self.farm_hist = (self.farm_hist + [(time.time(), self.grow_model.here)])[-20:]
            log(f'grow: you are at farm {self.grow_model.here}')
        elif B == 'menu_opacity':
            self.menu.setWindowOpacity(C)
        elif B == 'start_with_windows':
            try:
                winapi.set_start_with_windows(C, winapi.launch_command(os.path.join(HERE, 'app.py')))
            except Exception:
                log('startup registry error ' + traceback.format_exc())
        elif B in ('card_scale', 'card_side'):
            self.card_win.hide()
            self.refresh_card_views()
        elif B == 'card_layout':
            self.card_cache.clear()
            self.card_win.hide()
            self.refresh_card_views()
        elif B == 'cards_enabled':
            self.watermark.set_state(C, self.cfg['menu_key'])
            if not C:
                self.card_win.hide()
        if B in ('cards_enabled', 'key_cards', 'cargo_cards'):
            self.menu.sync_switches()
            if self.cfg['cards_enabled'] and not self.cfg.get('cargo_cards', True):
                self.cargo_win.hide()
            if B == 'key_cards' and not C:
                self.card_win.hide()
        self.sync()

    def refresh_card_views(self):
        self.menu.cards.refresh_preview()
        self.menu.browser.refresh_detail()
        self.menu.cargo.refresh_detail()
        if hasattr(self.menu.settings, 'refresh_preview'):
            self.menu.settings.refresh_preview()

    def set_show(self, section, value):
        self.cfg['show'][section] = value
        self.card_cache.clear()
        self.save_soon()
        self.menu.cards.refresh_preview()
        self.menu.browser.refresh_detail()
        self.menu.cargo.refresh_detail()

    def bind_started(self):
        self.binding = True
        self.sync()

    def bind_finished(self):
        self.binding = False
        self.sync()

    def set_bind(self, key, value):
        C = value
        B = key
        D = {C: self.cfg.get(C, '') for C in BINDS if C != B}
        if C and C in D.values():
            self.menu.settings.set_bind_state(self.cfg[B], False)
            self.pop('Key already used', f'[{C}] is bound to something else', 2.5)
        else:
            self.cfg[B] = C
            self.save_soon()
        self.binding = False
        self.hotkeys_active = None
        self.sync()
        QTimer.singleShot(300, self.check_bind_errors)

    def check_bind_errors(self):
        C = self.hotkeys.failed
        for B in BINDS:
            self.menu.settings.set_bind_state(self.cfg.get(B, ''), B in C)
        self.menu.cards.enabled.set_bind(self.cfg['toggle_key'])
        self.menu.cards.key_on.set_bind(self.cfg.get('key_cards_key') or None)
        self.menu.cards.aim_on.set_bind(self.cfg.get('cargo_cards_key') or None)
        self.watermark.set_state(self.cfg['cards_enabled'], self.cfg['menu_key'])

    def menu_moved(self, pos):
        if self.menu.isVisible():
            self.cfg['menu_pos'] = [pos.x(), pos.y()]
            self.save_soon()

    def open_folder(self, path):
        os.makedirs(path, exist_ok=True)
        os.startfile(path)

    def open_grow(self):
        self.open_folder(GROW_OUT)

    def drain_grow(self):
        saved = False
        harvests = []
        seen = []
        while not self.grow.results.empty():
            B, D, C, L = self.grow.results.get()
            if C['kind'] == 'harvest':
                seen.append((B, D))
            elif self.scan and C['kind'] in ('table', 'none'):
                F = (self.scan.feed(B, C['slots']) if C['kind'] == 'table' else self.scan.closed(B))
                if F:
                    self.scan_saved(F)
        if saved:
            self.grow_model.save()
        for J, B, K in harvests:
            self.on_harvest(J, B, K)
        for B, D in sorted(seen):
            self.on_harvest_seen(B, D)

    SCAN_POP = 'Scan plants'

    def scan_start(self, farm, only=None):
        B = only
        if not E.VIP:
            return
        if self.scan is not None:
            return
        self.scan = GrowScan(self.grow_model, farm, only=B)
        self.scan_snap = json.loads(json.dumps(self.grow_model.tables))
        self.grow.scanning = True
        log(f'scan: start, farm {farm}'
            + (f', only table id {B}' if B is not None
               else (f', {self.scan.goal} tables' if self.scan.counted else '')))
        self.scan_prompt()
        self.menu.grow.sync_scan()
        if self.menu.isVisible():
            self.menu.grow.refresh()

    def scan_cancel(self):
        B = self.scan
        self.scan = None
        self.grow.scanning = False
        if B is None:
            return
        if not B.done and B.prev:
            self.grow_model.tables = self.scan_snap
            self.grow_model.save()
        self.scan_drop_pop(B)
        log(f'scan: cancelled, {len(B.done)} tables put back')
        self.menu.grow.sync_scan()
        self.menu.grow.refresh()

    def scan_prompt(self):
        A = self.scan
        if A.only is not None:
            C = 'Close the menu and open this table in game'
        elif A.k == 0:
            C = 'Close the menu, open any grow table: Table 1' + (
                f'  ·  {A.goal} to scan' if A.counted else '')
        elif not A.counted:
            C = f'Open Table {A.k + 1} next  ·  F4 when done'
        else:
            D = A.goal - A.k
            C = f'Open Table {A.k + 1} next  ·  ' + ('last one' if D == 1 else f'{D} to go')
        self.place_pops()
        self.pops.push('scan', self.scan_title(A), C, 900)

    def scan_title(self, s=None):
        if not s:
            s = self.scan
        if s is None:
            return self.SCAN_POP
        if s.only is not None:
            return f'Scan {self.grow_model.label(s.only)}'
        if self.cfg.get('grow_farms', 1) == 2:
            return f'{self.SCAN_POP}  ·  Farm {s.farm}'
        return self.SCAN_POP

    def scan_drop_pop(self, s):
        for B in {self.scan_title(s), f'{self.SCAN_POP}  ·  Farm {s.farm}'}:
            self.pops.drop(B)

    def scan_saved(self, t):
        B = self.scan
        self.grow_model.save()
        C = self.grow_model.left(t)
        D = ('ready now' if C is not None and C <= 0 else
             (f'{fmt_left(C)} left' if C else ''))
        E_ = table_value(t['slots'], self.cfg)
        F = self.grow_model.label(t['id'])
        log(f'scan: table {B.k} = id {t["id"]} {t["layout"]} {money(E_)} {D}'
            + (' (just this one)' if B.only else ''))
        self.place_pops()
        if B.again:
            self.pops.push('info', f'Table {B.k} again',
                           'Same table, updated  ·  open a different one', 5)
            return
        G = f'{F} scanned' if B.only is not None else f'Table {B.k} saved'
        self.pops.push('ready', f'{G}  ·  {money(E_)}', f'{describe(t["slots"])}  ·  {D}', 7)
        if B.full:
            self.scan_finish('table done' if B.only is not None else 'farm done')
        else:
            self.scan_prompt()
            self.menu.grow.sync_scan()
        if self.menu.isVisible():
            self.menu.grow.refresh()

    def scan_tick(self):
        B = time.time()
        C = self.scan.tick(B, self.game_fg)
        if C:
            self.scan_saved(C)
        if self.scan:
            if self.scan.idle(B):
                self.scan_finish('nothing opened for 5 min')

    def scan_finish(self, why='done'):
        B = self.scan
        self.scan = None
        self.grow.scanning = False
        if B is None:
            return
        E_ = B.tick(time.time() + 60)
        if E_:
            self.grow_model.save()
        self.scan_drop_pop(B)
        C = [A for A in self.grow_model.tables if A['id'] in B.done]
        D = sum(table_value(A.get('slots') or [], self.cfg) for A in C)
        log(f'scan: finished ({why}), {len(C)} tables, {money(D)}')
        if C and B.only is not None:
            self.place_pops()
            self.pops.push('scan', 'Scan done',
                           f'{len(C)} table{"s" if len(C) != 1 else ""} saved  ·  {money(D)} per harvest', 6)
        self.menu.grow.sync_scan()
        if self.menu.isVisible():
            self.menu.grow.refresh()

    def on_grow_session(self, n):
        if self.grow_toasts < 3:
            self.grow_toasts += 1
            self.pop('Grow recorder', 'saving screenshots of this table', 2.5)

    def open_logs(self):
        self.open_folder(os.path.join(HERE, 'logs'))

    def open_samples(self):
        self.open_folder(os.path.join(HERE, 'samples'))

    def open_config(self):
        config.save(self.cfg)
        subprocess.Popen(['notepad.exe', config.PATH])

    def open_menu(self):
        if self.scan and self.scan.done:
            self.scan_finish('menu opened')
        B, C = winapi.foreground()
        self.return_hwnd = B if C == self.cfg['game_window_title'] else None
        D = self.card_win.isVisible() or self.cargo_win.isVisible()
        self.card_win.hide()
        self.cargo_win.hide()
        self.tile_hide()
        self.menu.cargo.refresh()
        if self.cfg.get('menu_pos'):
            E_, F = self.cfg['menu_pos']
            G = QGuiApplication.screenAt(QPoint(E_ + 40, F + 20))
            if G is None:
                self.cfg['menu_pos'] = None
        if self.cfg.get('menu_pos'):
            self.menu.move(*self.cfg['menu_pos'])
        else:
            H, I, J, K = self.anchor_rect()
            self.menu.move(int((H + J) / 2 - self.menu.width() / 2),
                           int((I + K) / 2 - self.menu.height() / 2))
        if th.glass() and not self.menu.isVisible():
            if D:
                self.menu_wait = True
                QTimer.singleShot(45, self.open_after_cards)
                return
            self.take_backdrop()
        self.show_menu()

    def open_after_cards(self):
        if getattr(self, 'menu_wait', False):
            self.menu_wait = False
            self.take_backdrop()
            self.show_menu()

    def take_backdrop(self):
        try:
            self.menu.set_backdrop(glass.capture(self.menu.geometry().center()))
        except Exception:
            self.menu.set_backdrop(None)
            log('glass backdrop error ' + traceback.format_exc())

    def refresh_backdrop(self):
        self.menu.setWindowOpacity(0.0)

        def B():
            self.take_backdrop()
            self.menu.setWindowOpacity(self.cfg['menu_opacity'])

        QTimer.singleShot(90, B)

    def guide_tick(self):
        D = 'title'
        B = guide.update(self)
        if not B:
            return
        log(f'guide: done {", ".join(B)}')
        E_, F, C = guide.progress(self.cfg)
        if not self.cfg.get('guide_seen') and not self.cfg.get('guide_strip_hidden'):
            G = guide.BY_ID[B[-1]][D]
            self.pop(f'Set up: {G}  ✓',
                     f'{E_} of {F} done' + (f'  ·  next: {C[D]}' if C else '  ·  all set'), 5)
        if self.menu.isVisible():
            self.menu.guide_changed()

    def show_menu(self):
        self.menu.cards.refresh_preview(reset=True)
        guide.update(self)
        self.menu.home.refresh(bool(self.game_hwnd), self.game_size)
        if not self.cfg.get('guide_seen'):
            self.set('guide_seen', True)
            self.menu.open_guide('welcome')
        self.menu.show()
        self.menu.raise_()
        self.menu.activateWindow()
        winapi.set_foreground(int(self.menu.winId()))
        self.sync()

    def relang(self, code):
        lang.set_lang(code)
        self.rebuild_menu(4)

    def panel_mode(self):
        return self.cfg.get('display', 'overlay') == 'panel'

    def apply_display(self):
        B = self.panel
        self.panel = None
        overlays.PANEL = None
        if self.panel_mode():
            self.panel = LivePanel(self.menu)
            self.panel.carry(B)
            overlays.PANEL = self.panel
            for C in (self.card_win, self.cargo_win, self.tile_win, self.pops, self.watermark):
                C.hide()
            if self.menu.isVisible():
                self.panel.follow()
                self.panel.show()
        if B is not None:
            B.close()
            B.deleteLater()

    def rebuild_menu(self, tab):
        C = self.menu.pos()
        D = self.menu.isVisible()
        B = self.menu
        self.menu = MenuWindow(self)
        self.menu.apply_look()
        self.menu.setWindowOpacity(self.cfg['menu_opacity'])
        self.menu.move(C)
        self.apply_display()
        B.hide()
        B.deleteLater()
        if D:
            self.menu.show_page('settings')
            self.menu.settings.subtabs.set_index(tab)
            self.menu.settings.stack.setCurrentIndex(tab)
            self.menu.show()
            self.menu.raise_()

    def close_menu(self):
        self.menu_wait = False
        self.menu.hide()
        if self.return_hwnd:
            winapi.set_foreground(self.return_hwnd)
        self.return_hwnd = None
        self.sync()

    def toggle_menu(self):
        if self.menu.isVisible():
            self.close_menu()
            return
        self.open_menu()

    def toggle_cards(self):
        B = not self.cfg['cards_enabled']
        self.set('cards_enabled', B)
        if not B:
            self.cargo_win.hide()
        self.pop('Hover cards ' + ('on' if B else 'off'),
                 f'[{self.cfg["toggle_key"]}] to switch', 1.6)

    def toggle_switch(self, key, what):
        B = key
        C = not self.cfg.get(B, True)
        self.set(B, C)
        self.pop(f'{what} {"on" if C else "off"}', f'[{self.cfg.get(B + "_key")}] to switch', 1.6)

    def open_page(self, pid):
        B = pid
        if self.menu.isVisible() and self.menu.stack.currentWidget() is self.menu.pages[B][0]:
            self.close_menu()
            return
        self.menu.show_page(B)
        C = self.menu.pages[B][0]
        if hasattr(C, 'refresh'):
            C.refresh()
        if not self.menu.isVisible():
            self.open_menu()

    def on_hotkey(self, name):
        A = name
        if A == 'menu_key':
            self.toggle_menu()
            return
        if A == 'toggle_key':
            self.toggle_cards()
            return
        if A == 'quit_key':
            self.quit()
            return
        if A == 'key_cards_key':
            self.toggle_switch('key_cards', 'Key cards')
            return
        if A == 'cargo_cards_key':
            self.toggle_switch('cargo_cards', 'Cargo cards')
            return
        if A in ('grow_key', 'bench_key', 'launder_key', 'states_key'):
            self.open_page(A[:-4])

    def quit(self):
        if getattr(self, 'quitting', False):
            return
        self.quitting = True
        log('quit')
        try:
            config.save(self.cfg)
        except OSError as C:
            log(f'quit: settings not saved ({C})')
        B = getattr(self, 'taskbar_tab', None)
        if B is not None:
            B.quitting = True
        self.player.close()
        self.start_player.close()
        self.hotkeys.stop()
        self.tray.hide()
        self.app.quit()
        QTimer.singleShot(2000, lambda: self.app.exit(0))

    def surrender(self):
        if not E.VIP:
            return
        if self.scan is not None:
            self.scan_cancel()
        import surrender
        C = surrender.reset(self)
        log(f'surrender: farms, workbenches and the desk start over (old files in {C})')
        for D in (self.menu.grow, self.menu.bench, self.menu.launder):
            D.refresh()
        self.menu.home.refresh()
        self.pop('Base cleared', 'Farms, workbenches and the desk start over. Your setup stays.', 6)

    def cargo_card(self, k, flat=False):
        B = self.cfg.get('card_layout', 'compact') == 'compact'
        return Card(k, show=self.cfg['show'], compact=B, flat=flat)

    def recent_items(self):
        B = [('key', A, B) for A, B in self.recent]
        B += [('cargo', A, C, B, D) for A, B, C, D in self.cargo_history]
        return sorted(B, key=lambda it: -it[2])[:12]

    def item_card(self, it, flat=False):
        A = it
        if A[0] == 'key':
            return self.hover_card(A[1], flat=flat)
        return self.cargo_card(
            cargo.card_dict(A[1], self.cargo_log, None if A[4] else A[3], cfg=self.cfg),
            flat=flat)

    def on_log_event(self, ev):
        G = 'via'
        B = ev
        if B['kind'] in ('state', 'hands'):
            self.cargo_cancel()
        if B['kind'] != 'target':
            return
        F = cargo.lookup(B['name'], B[G])
        if F is None:
            self.cargo_cancel()
            return
        C, D = F
        self.cargo_log.note_seen(B['name'], C)
        self.cargo_log.save()
        if C is None:
            log(f'cargo: unknown target {B["name"]} via {B[G]}')
            return
        if self.cargo_history and self.cargo_history[0][0] == C:
            self.cargo_history[0] = (C, B['name'], time.time(), D)
        else:
            self.cargo_history.insert(0, (C, B['name'], time.time(), D))
            del self.cargo_history[12:]
        if self.menu.isVisible():
            self.menu.cards.refresh_preview(reset=True)
        try:
            E_ = time.mktime(time.strptime(B['at'][:19], '%Y-%m-%d %H:%M:%S')) + float('0.' + B['at'][20:23])
        except (TypeError, ValueError, IndexError):
            E_ = time.time()
        if (time.time() - E_ > 5 or not self.game_fg or not self.cfg['cards_enabled']
                or not self.cfg.get('cargo_cards', True)):
            return
        if not self.cfg.get('cargo_aim_cards', False):
            return
        if self.cursor_showing():
            return
        if self.cargo_win.shown() and self.cargo_pending is None and self.cargo_shown == C:
            return
        self.cargo_win.hide()
        self.start_watch()
        self.cargo_pending = {
            'cid': C,
            'name': B['name'],
            'sure': D,
            'due': E_ + self.cfg.get('cargo_card_delay', 0.4),
        }
        self.cargo_tick()

    def cargo_cancel(self):
        self.cargo_pending = None
        self.cargo_shown = None
        self.cargo_win.hide()

    def start_watch(self):
        self.cargo_gen += 1
        self.cargo_ref = self.center_patch()
        self.cargo_check_at = time.time() + 0.15
        self.cargo_moved = 0
        self.cargo_diff = None

    def tile_hide(self):
        self.tile_shown = None
        self.tile_win.hide()

    def tile_tick(self):
        M = (self.game_fg and not self.binding and self.cfg['cards_enabled']
             and self.cfg.get('cargo_cards', True) and self.game_hwnd
             and not (self.menu.isVisible() and self.menu.isActiveWindow()))
        I, J, N = winapi.cursor()
        if M and not N:
            self.tile_at = None
            if self.tile_shown:
                self.tile_hide()
            return
        F = gamescreen.picture(self.game_hwnd)
        C = time.time()
        G = self.bench_watch.last if E.VIP else None
        O = bool(G and G[1] == SHELF and C - G[2] < 600)
        B = (self.tiles.tile_at(F, I, J),
             self.tiles.tile_at(F, I, J, cargohover.RACK) if O else None)
        if B == (None, None):
            B = None
        if B != self.tile_at:
            self.tile_at = B
            self.tile_since = C
            if self.tile_shown and self.tile_shown[0] != B:
                self.tile_hide()
        K = self.tile_result
        self.tile_result = None
        if K:
            H, D, P, Q, L = K
            if D and H == self.tile_at:
                if not self.tile_shown or self.tile_shown[1] != D:
                    self.show_tile_card(Q, D, F, L)
                    log(f'cargo tile {D} ({P})' + (' on a rack' if L == SHELF else ''))
                self.tile_shown = (H, D)
            elif H == self.tile_at:
                if self.tile_shown:
                    self.tile_hide()
        if B is None or self.tile_busy or C - self.tile_since < 0.06:
            return
        if self.tile_shown and self.tile_shown[0] == B and C - self.tile_checked < 1.5:
            return
        if not self.tile_shown and C - self.tile_checked < 0.25:
            return
        self.tile_busy = True
        self.tile_checked = C
        threading.Thread(target=self._tile_probe, args=(B, F), daemon=True).start()

    @staticmethod
    def grab_bgr(x, y, w, h):
        return np.frombuffer(winapi.grab_small(x, y, w, h), np.uint8).reshape(h, w, 4)[:, :, :3].copy()

    def _tile_probe(self, key, rect):
        J = rect
        I = key
        try:
            D, E_ = I
            F = gamescreen.k(J)
            B = None
            if D:
                L, M, P, Q = self.tiles.tab_box(J)
                if cargohover.cargo_tab(self.grab_bgr(L, M, P - L, Q - M)):
                    B = (D, TRUNK, self.grab_bgr(*D, D[2]))
            if B is None and E_:
                G = self.tiles.grid(J, cargohover.RACK)[:3]
                H, R, N = G[0]
                S = G[2][0] + G[2][2]
                T = self.grab_bgr(H, R, S - H, N)
                U = [cargohover.tile_kind(T[:, A - H:A - H + N].copy(), F) for A, _, _z in G]
                C = self.grab_bgr(*E_, E_[2])
                if cargohover.rack_rows(U) and cargohover.tile_kind(C, F) == 'full':
                    B = (E_, SHELF, C)
            if B is None:
                self.tile_result = (I, None, 'no cargo screen open', None, None)
                return
            V, W, C = B
            with self.tiles_lock:
                K, O = self.tiles.match(C, F)
                if K and O.startswith('icons'):
                    self.learn_tile(K, C, F)
            self.tile_result = (I, K, O, V, W)
        except Exception:
            log('tile probe error ' + traceback.format_exc())
        finally:
            self.tile_busy = False

    def bench_timer_tick(self):
        B = self.timer_result
        self.timer_result = None
        if B is not None:
            D = len(B[1])
            if D != getattr(self, 'timer_logged', (0, 0))[0] or (D and B[0] - self.timer_logged[1] > 60):
                self.timer_logged = (D, B[0])
                log(f'bench: timers on screen {[benches.fmt_left(A) for A in B[1]]}')
            E_ = [A for A in getattr(self, 'timer_hist', []) if B[0] - A[0] <= 40]
            if B[1]:
                F = set()
                for G, H in E_:
                    if B[0] - G >= 0.9:
                        F.update(benchread.agree(H, B[1], B[0] - G))
                if F:
                    self.bench_screen(sorted(F), B[0])
                E_.append(B)
                self.timer_fast = B[0] + 20
            self.timer_hist = E_
        I = self.menu.isVisible() and self.menu.isActiveWindow()
        if (self.timer_busy or (not self.game_fg and not I) or not self.game_hwnd
                or not self.cfg.get('bench_read_screen', True)):
            return
        if self.grow.role != 'settler' or self.scan is not None or not benchread.available():
            return
        C = time.time()
        if C - self.timer_checked < (1.0 if C < getattr(self, 'timer_fast', 0) else 1.5):
            return
        self.timer_busy = True
        self.timer_checked = C
        threading.Thread(
            target=self._timer_probe,
            args=(gamescreen.picture(self.game_hwnd), C, self.game_fg, self.game_hwnd),
            daemon=True).start()

    def _timer_probe(self, rect, at, front=True, hwnd=None):
        try:
            C, D, E_, F = rect
            if front:
                A = np.ascontiguousarray(self.grab_bgr(C, D, E_ - C, F - D)[:, :, ::-1])
            else:
                G, H, _, J = winapi.client_rect(hwnd)
                L = D - H
                K = C - G
                I = winapi.window_picture(hwnd, E_ - G, F - H)
                if I is None:
                    return
                A = np.frombuffer(I, np.uint8).reshape(F - H, E_ - G, 4)[L:, K:]
                A = np.ascontiguousarray(A[:, :, 2::-1])
            self.timer_result = (at, [t for t, _s in benchread.find_timers(A)])
        except Exception:
            log('bench timer read error ' + traceback.format_exc())
        finally:
            self.timer_busy = False

    def bench_screen(self, lefts, at):
        F, D = self.bench_model.screen_seen(lefts, at, self.cfg)
        if not F and not D:
            return
        for E_, G, A in F:
            H = A.pop('was', None)
            extra = ''
            if H:
                extra = (f'; it takes {round(A["total"] / 60)} min, so it is not {H}: now '
                         + (f'{A["cid"]} (the only cargo that fits)' if A.get('cid') else 'cargo ?'))
            log(f"bench: {self.bench_model.label(E_['id'])} timer set to the game's "
                f"({benches.fmt_left(self.bench_model.left(A))} left)" + extra)
        for E_, G, A in D:
            log(f'bench: a timer on screen with {benches.fmt_left(self.bench_model.left(A))} left '
                f'matches nothing RUNKIT saw: cargo ? on {self.bench_model.label(E_["id"])} (a teammate\'s?)')
        self.bench_model.save()
        if D and self.cfg.get('bench_pop_placed', True):
            E_, G, A = D[0]
            I = f'  ·  and {len(D) - 1} more' if len(D) > 1 else ''
            self.pop(f'Cargo on {self.bench_model.label(E_["id"])}',
                     f'Opens at {clock(A["start"] + A["total"])}  ·  read off the screen{I}', 5)
        if self.menu.isVisible():
            self.menu.bench.refresh()

    def trunk_tick(self):
        B = self.trunk_result
        self.trunk_result = None
        if B is not None:
            E_ = self.trunk_pending
            self.trunk_pending = B
            F = agree(E_[1], B[1]) if E_ and E_[0] == B[0] else None
            if F is not None:
                H, I = B[0]
                D = self.bench_model.ledger.get(H)
                if not D or D['takes'] or D['puts'] or list(F) != D['base']:
                    self.bench_watch.trunk_seen(list(F), H, I)
        if self.trunk_busy or not self.game_fg or not self.game_hwnd or not self.cfg.get('bench_watch', True):
            return
        C = self.bench_watch.last
        G = time.time()
        if not C or C[1] not in (benches.CARS + benches.STORES) or G - C[2] > 300:
            return
        if G - self.trunk_checked < 0.35:
            return
        J = (C[0], SHELF) if C[1] == SHELF else (self.bench_watch.car or ('car', TRUNK))
        self.trunk_busy = True
        self.trunk_checked = G
        threading.Thread(
            target=self._trunk_probe,
            args=(gamescreen.picture(self.game_hwnd), J),
            daemon=True).start()

    def _trunk_probe(self, rect, src):
        G = rect
        try:
            C = src[1] == SHELF
            if not C:
                L, M, Q, R = self.tiles.tab_box(G)
                if not cargohover.cargo_tab(self.grab_bgr(L, M, Q - L, R - M)):
                    self.trunk_pending = None
                    return
            B = self.tiles.grid(G, cargohover.RACK if C else cargohover.TRUNK)
            D, E_ = B[0][0], B[0][1]
            S = B[-1][0] + B[-1][2]
            T = B[-1][1] + B[-1][2]
            U = self.grab_bgr(D, E_, S - D, T - E_)
            H = gamescreen.k(G)
            F = [U[B_ - E_:B_ - E_ + C_, A_ - D:A_ - D + C_].copy() for A_, B_, C_ in B]
            if C:
                I = [cargohover.tile_kind(A_, H) for A_ in F]
                J = cargohover.rack_rows(I)
                if J and None in I[:J * 3]:
                    self.trunk_pending = None
                    return
                F = [A_ for A_, B_ in zip(F[:J * 3], I) if B_ == 'full']
            N = []
            for O in F:
                with self.tiles_lock:
                    K, P = self.tiles.match(O, H)
                    if K and P.startswith('icons'):
                        self.learn_tile(K, O, H)
                if C or P != 'empty':
                    N.append(K)
            self.trunk_result = (src, tuple(N))
        except Exception:
            log('trunk read error ' + traceback.format_exc())
        finally:
            self.trunk_busy = False

    def learn_tile(self, cid, img, s):
        A = cid
        B = os.path.join(HERE, 'cargo_tiles', A + '.png')
        if os.path.exists(B):
            return
        E_ = img[:int(cargohover.ICON_ROWS * s)]
        D = cv2.resize(E_, (cargohover.TILE, cargohover.ICON_ROWS), interpolation=cv2.INTER_AREA)
        os.makedirs(os.path.dirname(B), exist_ok=True)
        cv2.imwrite(B, D)
        self.tiles.learned[A] = D
        self.tiles.s = None
        log(f'cargo tile learned {A}')

    def show_tile_card(self, tile, cid, rect, via=TRUNK):
        B = cid
        if E.VIP:
            self.bench_watch.car_hint(B, via)
        L, C, D, F = rect
        G = self.dpr()
        H = self.cfg['card_scale'] * gamescreen.k((L, C, D, F))
        I = self.cargo_card(cargo.card_dict(B, self.cargo_log, cfg=self.cfg))
        self.tile_win.set_card(I, H / G)
        M = I.w * H
        O = I.h * H
        J, P, N = tile
        K = 8 * gamescreen.k((L, C, D, F))
        Q = J + N + K if J + N + K + M <= D else J - K - M
        R = max(C + 8, min(P, F - O - 8))
        self.tile_win.move_card(Q / G, R / G)
        self.tile_win.present()
        if self.cargo_history and self.cargo_history[0][0] != B:
            self.cargo_history.insert(0, (B, 'rack' if via == SHELF else 'car cargo tab', time.time(), True))
            del self.cargo_history[12:]

    def cargo_tick(self):
        if not self.cargo_pending and not self.cargo_win.shown():
            return
        if self.game_fg and not self.cursor_showing() and self.looked_away():
            self.cargo_cancel()
            return
        B = self.cargo_pending
        if B and time.time() >= B['due']:
            self.cargo_pending = None
            if self.cfg['cards_enabled'] and self.cfg.get('cargo_cards', True):
                self.show_cargo_card(B['cid'], B['name'], B['sure'])
            return

    def show_cargo_card(self, cid, name, sure):
        B = cid
        if self.game_hwnd and self.menu.isVisible() and self.menu.isActiveWindow():
            return
        C, D, E_, F = gamescreen.picture(self.game_hwnd)
        G = self.dpr()
        H = self.cfg['card_scale'] * gamescreen.k((C, D, E_, F))
        I = self.cargo_card(cargo.card_dict(B, self.cargo_log, None if sure else name, cfg=self.cfg))
        self.cargo_win.set_card(I, H / G)
        M = I.w * H
        J = I.h * H
        K = (C + E_) / 2
        N = (D + F) / 2
        L = 0.06 * (E_ - C)
        if self.cfg.get('cargo_card_side', 'left') == 'left':
            O = K - L - M
        else:
            O = K + L
        P = max(D + 8, min(N - J * 0.55, F - J - 8))
        self.cargo_win.move_card(O / G, P / G)
        self.cargo_win.present()
        self.cargo_hide_at = time.time() + self.cfg.get('cargo_card_seconds', 6)
        self.cargo_shown = B
        if self.cargo_ref is None:
            self.start_watch()
        log(f'cargo card {B} ({name})')

    def on_identified(self, kid, score, ms):
        B = kid
        if not self.recent or self.recent[0][0] != B:
            self.recent.insert(0, (B, time.time()))
            del self.recent[12:]
            return
        self.recent[0] = (B, time.time())

    def card_view_scale(self):
        return self.cfg['card_scale'] * self.game_k / self.dpr()

    def hover_card(self, kid, W=None, flat=False):
        C = self.cfg.get('card_layout', 'compact') == 'compact'
        D = (kid, W, flat, C, tuple(sorted(self.cfg['show'].items())))
        B = self.card_cache.get(D)
        if B is None:
            B = self.card_cache[D] = Card(
                self.keys[kid], W=W, show=self.cfg['show'], flat=flat, compact=C)
        return B

    def on_show_card(self, kid, cx, cy, game_rect):
        if self.menu.isVisible() and self.menu.isActiveWindow():
            return
        B, D, C, E_ = game_rect
        F = self.dpr()
        G = self.cfg['card_scale'] * gamescreen.k((B, D, C, E_))
        H = self.hover_card(kid)
        self.card_win.set_card(H, G / F)
        L = H.w * G
        P = H.h * G
        M, Q = self.engine.card_half(kid)
        N = 6 * gamescreen.k((B, D, C, E_))
        J = cx - M - N - L
        I = cx + M + N
        K = self.cfg['card_side']
        if K == 'auto':
            K = 'left' if cx > (B + C) / 2 else 'right'
        if K == 'left':
            O = J if J >= B else I
        else:
            O = I if I + L <= C else J
        R = max(D + 8, min(cy - Q, E_ - P - 8))
        self.card_win.move_card(O / F, R / F)
        self.card_win.present()

    def tick(self):
        try:
            B, D = winapi.foreground()
            self.game_fg = D == self.cfg['game_window_title']
            if self.game_fg:
                self.game_fg_hwnd = B
            if self.game_fg and not self.binding:
                self.engine.step(B)
            else:
                self.engine.handle_results()
                self.engine.idle()
            C = time.monotonic()
            if self.game_fg and C - self.log_polled >= 0.05:
                self.log_polled = C
                self.logw.poll()
            self.cargo_tick()
            self.tile_tick()
            if E.VIP:
                self.trunk_tick()
                self.bench_timer_tick()
        except Exception:
            log('tick error ' + traceback.format_exc())

    def center_patch(self):
        if not self.game_hwnd:
            return
        try:
            E_, C, F, D = gamescreen.picture(self.game_hwnd)
            G = (E_ + F) // 2
            H = (C + D) // 2
            A = max(24, int((D - C) * 0.045))
            I = winapi.grab_small(G - A, H - A, 2 * A, 2 * A)
            J = cv2.cvtColor(np.frombuffer(I, np.uint8).reshape(2 * A, 2 * A, 4), cv2.COLOR_BGRA2GRAY)
            return cv2.resize(J, (16, 16), interpolation=cv2.INTER_AREA).astype(np.float32)
        except Exception:
            return

    def looked_away(self):
        if self.cargo_ref is None:
            return False
        B = self.cargo_diff
        if B is not None and B[0] == self.cargo_gen:
            self.cargo_diff = None
            self.cargo_moved = self.cargo_moved + 1 if B[1] > 18 else 0
            if self.cargo_moved >= 2:
                return True
        C = time.time()
        if not self.cargo_busy and C >= self.cargo_check_at:
            self.cargo_busy = True
            self.cargo_check_at = C + 0.1
            threading.Thread(target=self._cargo_probe, args=(self.cargo_gen, self.cargo_ref), daemon=True).start()
        return False

    def _cargo_probe(self, gen, ref):
        try:
            B = self.center_patch()
            if B is not None:
                self.cargo_diff = (gen, float(np.abs(B - ref).mean()))
        finally:
            self.cargo_busy = False

    @staticmethod
    def cursor_showing():
        return winapi.cursor()[2]

    def sync(self):
        try:
            self.game_hwnd = winapi.find_window(self.cfg['game_window_title'])
            if self.game_hwnd:
                D, B, C, F = gamescreen.picture(self.game_hwnd)
                self.game_size = (C - D, F - B)
                self.game_k = gamescreen.k((D, B, C, F))
            else:
                self.game_size = None
                self.game_k = 1.0
                gamescreen.last.clear()
            self.logw.poll()
            if self.cargo_win.shown() and (time.time() > self.cargo_hide_at or not self.game_fg):
                self.cargo_win.hide()
            if E.VIP:
                self.drain_grow()
                if self.scan:
                    self.scan_tick()
            if self.game_hwnd:
                if E.VIP:
                    self.grow.tick(self.game_hwnd, self.game_fg, gamescreen.picture(self.game_hwnd))
                self.desk_watch.tick(self.game_fg, gamescreen.picture(self.game_hwnd))
                self.states_watch.tick(self.game_fg, gamescreen.picture(self.game_hwnd))
                self.raid_tick()
                if E.VIP:
                    self.afk.tick(self.game_hwnd, self.game_fg)
            H = self.menu.isVisible() and self.menu.stack.currentWidget() is self.menu.states
            self.states_feed.tick(H)
            I = self.menu.isVisible() and self.menu.isActiveWindow()
            G = (self.game_fg or I) and not self.binding
            if G != self.hotkeys_active:
                self.hotkeys.configure({B: self.cfg.get(B, '') for B in BINDS})
                self.hotkeys_active = G
            J = (not self.panel_mode() and self.cfg['watermark'] == 'corner'
                 and (not self.cfg['only_over_game'] or self.wm_game_front(I)))
            if J:
                self.watermark.set_state(self.cfg['cards_enabled'], self.cfg['menu_key'])
                D, B, C, F = self.wm_anchor()
                self.watermark.move(int(C - 16 - self.watermark.width()), int(B + 14))
                self.watermark.present()
            elif self.watermark.isVisible():
                self.watermark.hide()
            self.check_alerts()
            if self.pops.isVisible():
                self.place_pops()
                self.pops.present()
            self.menu.sidebar.set_status(bool(self.game_hwnd), self.game_size)
            if self.menu.isVisible():
                self.menu.home.refresh(bool(self.game_hwnd), self.game_size)
                self.menu.cards.refresh_stats(self.engine.stats, self.game_size)
                if E.VIP:
                    self.menu.grow.refresh()
                    self.menu.bench.refresh()
                self.menu.launder.refresh()
                if E.VIP:
                    self.menu.raid.refresh()
                if H:
                    self.menu.states.refresh()
        except Exception:
            log('sync error ' + traceback.format_exc())


def send_to_running(cmd):
    winapi.user32.AllowSetForegroundWindow(-1)
    A = QLocalSocket()
    A.connectToServer(IPC)
    if not A.waitForConnected(1500):
        return
    A.write(cmd.encode())
    A.flush()
    A.waitForBytesWritten(1000)
    B = bytes(A.readAll()).decode('utf-8', 'ignore') if A.waitForReadyRead(1500) else ''
    A.waitForDisconnected(1000)
    if B.startswith('busy'):
        print(f'RUNKIT is busy, not quitting: {B[5:].strip()}  (add --force to quit anyway)')
        sys.exit(3)


def log_errors():
    import faulthandler
    A = faulthandler
    sys.excepthook = lambda *args: log('error ' + ''.join(traceback.format_exception(*args)))
    try:
        os.makedirs(os.path.join(HERE, 'logs'), exist_ok=True)
        A.enable(open(os.path.join(HERE, 'logs', 'crash.log'), 'a'))
    except Exception:
        return


def main():
    D = '--page'
    C = ('quit' if '--force' in sys.argv else 'quit-safe') if '--quit' in sys.argv else (
        'toggle' if '--toggle' in sys.argv else (
            'page:' + sys.argv[sys.argv.index(D) + 1] if D in sys.argv[:-1] else 'open'))
    log_errors()
    E_ = winapi.single_instance()
    if not E_:
        A = QApplication(sys.argv)
        send_to_running(C)
        return
    if C in ('quit', 'quit-safe'):
        return
    taskbar.set_app_id()
    A = QApplication(sys.argv)
    A.setStyle(QuickTips.style())
    A.setQuitOnLastWindowClosed(False)
    A.setApplicationName('RUNKIT')
    A.setWindowIcon(QIcon(os.path.join(HERE, 'runkit.ico')))
    B = Runkit(A)
    B.taskbar_tab = taskbar.TaskbarTab(B.toggle_menu, B.quit, log=log)
    B.taskbar_tab.start()
    sys.exit(A.exec())


if __name__ == '__main__':
    try:
        main()
    except Exception:
        log('fatal ' + traceback.format_exc())
        raise
