"""The loader's controller: sign in, ask the server what this person gets, download and check the build, launch.
Network and file work runs on threads; results come back to the GUI thread through Bridge."""

import base64
import json
import os
import shutil
import sys
import threading
import time
from PySide6.QtCore import Qt, QObject, Signal, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QLocalSocket
from . import VERSION, api, device, discord_app, oauth, payload, selfupdate
from .kit import theme as th
from .pubkey import PUBLIC_KEY
from .ui import SignInWindow, MainWindow, BLURPLE, PURPLE, gold

RED_TXT = '#FF8A8D'
STOP_TEXT = {
    'killed': ('RUNKIT was switched off', None),
    'blocked': ('RUNKIT stopped: your access ended', 'Check your account below, then launch again.'),
    'changed': ('Your VIP ended', 'RUNKIT Free is ready below. Renew VIP in the Discord any time.'),
    'offline': ('RUNKIT stopped: no server for 6 hours', 'It needs to check in every few hours. Launch again.'),
}
GATES = {
    'not_member': ('Join the RUNKIT Discord', 'Free only works while you are in it.', th.AMBER, 'join', 'Join server'),
    'rules': ('Accept the rules in the Discord', 'Free starts once you have accepted the server rules.', th.AMBER, 'discord', 'Open Discord'),
    'banned': ('RUNKIT is off for this account', "It can't be used while you are banned from the Discord.", th.RED, None, None),
    'blocked': ('RUNKIT is off for this account', 'Open a ticket in the Discord if this is a mistake.', th.RED, 'discord', 'Open Discord'),
}


class Bridge(QObject):
    done = Signal(object)

    def __init__(self):
        super().__init__()
        self.done.connect(lambda fn: fn())


def fmt_until(ms):
    return time.strftime('%b %d', time.localtime(ms / 1000)).upper() if ms else ''


class Controller(QObject):
    def __init__(self, app, argv):
        super().__init__()
        self.app = app
        self.argv = argv
        self.bridge = Bridge()
        self.hwid = device.hwid()
        self.cfg = {'channel': 'stable', 'autolaunch': False, **device.settings()}
        self.refresh_token = device.load_session()
        self.s = None
        self.m = None
        self.links = {}
        self.dm_name, self.dm_expires = '', 0
        self.result = None
        self.stopped = None
        self.cancel_dl = False
        self.busy = False
        self.code = None
        self.oauth_url = None
        self.completing = False
        self.listener = oauth.Listener(self.finish_browser)
        self.auth = None
        self.state = 'start'
        self.polling = False
        self.autostart = '--autostart' in argv
        self.signin = SignInWindow()
        self.main = MainWindow()
        self.wire()
        self.poll_timer = QTimer(self)
        self.poll_timer.timeout.connect(self.poll)
        self.count_timer = QTimer(self)
        self.count_timer.timeout.connect(self.countdown)
        self.retry_timer = QTimer(self)
        self.retry_timer.setSingleShot(True)
        self.retry_timer.timeout.connect(self.refresh)
        self.spin_timer = QTimer(self)
        self.spin_timer.timeout.connect(self.spin)
        self.app_timer = QTimer(self)
        self.app_timer.timeout.connect(self.app_pump)

    def bg(self, fn, ok, err=None):
        """fn() on a thread; ok(result) or err(exception) back on the GUI thread."""
        def work():
            try:
                r = fn()
                self.bridge.done.emit(lambda: ok(r))
            except Exception as e:
                self.bridge.done.emit(lambda exc=e: (err or self.fail)(exc))
        threading.Thread(target=work, daemon=True).start()

    def wire(self):
        si, mw = self.signin, self.main
        si.discord.connect(lambda: self.start_discord(True))
        si.dm.connect(self.use_dm)
        si.send_dm.connect(self.send_dm)
        si.resend_dm.connect(lambda: self.send_dm(self.dm_name))
        si.use_link.connect(self.use_link)
        si.reopen.connect(self.open_signin_page)
        si.copy_link.connect(self.copy_link)
        si.copy_code.connect(self.copy_code)
        si.open_discord.connect(lambda: self.open_url(self.discord_url()))
        si.open_app.connect(self.open_dms)
        si.use_browser.connect(self.app_to_browser)
        si.cancel_code.connect(self.cancel_code)
        si.closed.connect(self.window_closed)
        mw.closed.connect(self.window_closed)
        mw.launch.strip.action.connect(self.strip_action)
        mw.launch.right.clicked.connect(self.right_tile_clicked)
        mw.account.sign_out.connect(self.sign_out)
        mw.account.redeem.connect(self.redeem)
        mw.account.open_discord.connect(lambda: self.open_url(self.discord_url()))
        mw.settings.changed.connect(self.setting_changed)
        mw.settings.open_folder.connect(lambda: self.open_url(QUrl.fromLocalFile(device.APP).toString(), local=True))
        mw.settings.clear_cache.connect(self.clear_cache)
        mw.channel_picked.connect(self.channel_picked)

    def window_closed(self):
        if self.result is None:
            self.cancel_dl = True

    def show(self, w):
        other = self.main if w is self.signin else self.signin
        if other.isVisible():
            w.move(other.frameGeometry().center() - w.rect().center())
            other.hide()
        elif not w.isVisible():
            scr = QGuiApplication.primaryScreen().availableGeometry()
            w.move(scr.center() - w.rect().center())
        if not w.isVisible():
            w.show()
            w.raise_()
            w.activateWindow()

    def bring_front(self):
        """Someone opened the loader again: show this one instead."""
        w = self.signin if self.signin.isVisible() else self.main if self.main.isVisible() else None
        if w is not None:
            if w.isMinimized():
                w.showNormal()
            w.raise_()
            w.activateWindow()

    def open_url(self, url, local=False):
        """True when Windows opened it (False e.g. when the default browser is set to one that's no longer there)."""
        # NOTE: the bytecode never reads 'local'; callers pass it for the file-URL case.
        return bool(url) and QDesktopServices.openUrl(QUrl(url))

    NO_BROWSER = "Your browser didn't open. Copy the link into your browser, or approve in a Discord DM."

    def open_signin_page(self):
        if not self.open_url(self.oauth_url):
            self.signin.set_error(self.NO_BROWSER)

    def copy_link(self):
        """The Discord sign-in page, for any browser (when Windows can't open the default one)."""
        if self.oauth_url:
            QGuiApplication.clipboard().setText(self.oauth_url)
            self.signin.link_copy_btn.set(text='Copied')
            QTimer.singleShot(1500, lambda: self.signin.mode == 'browser' and self.signin.link_copy_btn.set(text='Copy the link'))

    @staticmethod
    def has_discord_app():
        import winreg
        for root, key in ((winreg.HKEY_CURRENT_USER, 'Software\\Classes\\discord\\shell\\open\\command'),
                          (winreg.HKEY_CLASSES_ROOT, 'discord\\shell\\open\\command')):
            try:
                with winreg.OpenKey(root, key):
                    return True
            except OSError:
                pass
        return False

    def open_dms(self):
        """Discord on your DMs (the sign-in DM from RUNKIT BOT is at the top): the app, or the website without it."""
        self.open_url('discord://-/channels/@me' if self.has_discord_app() else 'https://discord.com/channels/@me')

    def discord_url(self):
        g = self.links.get('guild')
        if g:
            return f'https://discord.com/channels/{g}'
        return self.links.get('invite')

    def save_cfg(self):
        try:
            device.save_settings(self.cfg)
        except OSError:
            pass

    def start(self):
        selfupdate.clean_old()
        if '--stopped' in self.argv:
            try:
                self.stopped = json.load(open(device.STOPPED, encoding='utf-8'))
                os.remove(device.STOPPED)
            except Exception:
                self.stopped = None
            if self.stopped and self.stopped.get('reason') == 'signed_out':
                self.refresh_token = None
                device.forget_session()
        if not self.refresh_token:
            msg = 'You were signed out on this PC (another PC took its place, or staff reset it). Sign in again.' if (self.stopped and self.stopped.get('reason') == 'signed_out') else ''
            self.show_signin(msg)
        else:
            self.show(self.main)
            self.refresh()

    def show_signin(self, error=''):
        self.stop_code()
        self.signin.set_mode('choose')
        self.signin.set_error(error)
        self.signin.set_busy(False)
        self.show(self.signin)
        self.ping()

    def ping(self):
        def done(r):
            out, ms = r
            self.signin.set_status('Connected', f'server online · {ms} ms', th.GREEN)
        self.signin.set_status('Checking the server', '', th.MUTE)
        self.bg(lambda: api.call('/', None, timeout=8), done,
                lambda e: self.signin.set_status("Can't reach the server", self.why(e), th.RED))

    def start_discord(self, browser=True, then='code'):
        """A new sign-in. browser: Sign in with Discord (opens the Discord page; a DM or /link works too while it
waits). Without the server's Discord app set up (no Client Secret), it goes to approving in a Discord DM.
then: the screen for a sign-in without the browser, 'dm' or 'code' (/link CODE)."""
        if self.busy:
            return
        self.busy = True
        self.completing = False
        self.signin.set_busy(True)
        self.signin.set_error('')
        try:
            port = self.listener.start() if browser else None
        except OSError:
            port = None

        def ok(r):
            self.busy = False
            self.signin.set_busy(False)
            self.code = r
            self.links.update({k: r[k] for k in ('guild', 'invite', 'buy') if r.get(k)})
            left = (r['expires'] - time.time() * 1000) / 1000
            self.oauth_url = r.get('oauth') if browser else None
            if browser and r.get('app') and self.start_app(r['app'], left):
                pass
            elif self.oauth_url:
                from urllib.parse import urlsplit, parse_qs
                self.listener.wait_for((parse_qs(urlsplit(self.oauth_url).query).get('state') or [''])[0])
                self.signin.set_mode('browser', r['code'], left)
                self.open_signin_page()
            else:
                self.listener.stop()
                if browser or then == 'dm':
                    self.show_dm()
                else:
                    self.signin.set_mode('code', r['code'], left)
            self.poll_timer.start(2000)
            self.count_timer.start(1000)

        def err(e):
            self.busy = False
            self.listener.stop()
            self.signin.set_busy(False)
            self.signin.set_error(self.say(e))

        self.bg(lambda: api.start_code(port), ok, err)

    def start_app(self, app_id, left):
        """Authorize in the Discord app (Discord's Social SDK), when the Discord app is open. False: use the browser."""
        if not discord_app.available():
            return False
        try:
            self.auth = discord_app.Authorize(app_id)
        except Exception:
            self.auth = None
            return False
        self.app_timer.start(50)
        self.signin.set_mode('app', self.code['code'], left)
        return True

    def stop_app(self):
        self.app_timer.stop()
        if self.auth:
            self.auth.cancel()
            self.auth = None

    def app_pump(self):
        if not self.auth:
            return self.app_timer.stop()
        got = self.auth.pump()
        if got is None:
            return
        self.app_timer.stop()
        self.auth = None
        code = self.code
        if not code:
            return
        if got.get('error'):
            if discord_app.cancelled(got['error']):
                return self.show_signin('Authorize was cancelled in Discord. Click Sign in with Discord to try again.')
            return self.app_to_browser()
        self.completing = True

        def ok(r):
            if r.get('state') in ('off', 'bad', 'discord_error', 'slow_down'):
                self.completing = False
                if self.code is code:
                    self.app_to_browser()
                return
            self.browser_done(code, r)

        def err(e):
            self.completing = False
            if self.code is code:
                self.signin.set_error(self.say(e))

        self.bg(lambda: api.app_sign_in(code['poll'], got, self.hwid), ok, err)

    def app_to_browser(self):
        """Authorize in the browser instead (the same sign-in carries on)."""
        self.stop_app()
        if not self.code:
            return self.start_discord(True)
        if self.oauth_url:
            from urllib.parse import urlsplit, parse_qs
            self.listener.wait_for((parse_qs(urlsplit(self.oauth_url).query).get('state') or [''])[0])
            self.signin.set_mode('browser', self.code['code'],
                                 (self.code['expires'] - time.time() * 1000) / 1000)
            self.open_signin_page()
        else:
            self.show_dm()

    DM_ERR = {
        'bad_name': 'Type your Discord username (Discord > Settings > My Account).',
        'not_found': 'Nobody with that name is in the RUNKIT Discord. Check it (your username, not your display name), or join the Discord first.',
        'many': 'More than one person in the RUNKIT Discord goes by that. Type your username instead (Discord > Settings > My Account).',
        'dms_closed': "Your Discord doesn't allow DMs from server members. Turn on Direct Messages for the RUNKIT server (right-click it > Privacy Settings) and send again, or use a /link code.",
        'dm_off': 'You turned off sign-in DMs in Discord. Use a /link code instead.',
        'slow_down': 'Too many sign-in DMs for now. Wait a few minutes, or use a /link code.',
        'blocked': "This account can't use RUNKIT. If that's wrong, open a ticket in the Discord.",
        'dm_failed': "The DM couldn't be sent right now. Try again in a moment, or use a /link code.",
    }
    DENIED = {
        'wrong': 'The wrong number was tapped, so that sign-in was stopped. Send a new DM to try again.',
        'not_you': 'Not me was tapped in Discord, so nothing happened. Send a new DM if that was a mistake.',
        'off': 'Sign-in DMs were turned off in Discord. Use a /link code instead.',
        'expired': 'That DM ran out. Send a new one.',
    }

    def use_dm(self):
        """Approve in a Discord DM: the same sign-in carries on if one is open."""
        self.stop_app()
        if self.code:
            self.show_dm()
        else:
            self.start_discord(False, then='dm')

    def show_dm(self, error='', *offer):
        if not self.code:
            return
        self.signin.set_mode('dm', self.code['code'],
                             (self.code['expires'] - time.time() * 1000) / 1000)
        if not self.signin.name.text():
            self.signin.name.setText(self.cfg.get('discord_name', ''))
        self.signin.set_error(error)
        self.signin.set_offer(*offer)

    def send_dm(self, name):
        code = self.code
        if not code or self.busy:
            return
        name = (name or '').strip().lstrip('@')
        if len(name) < 2:
            self.signin.set_error(self.DM_ERR['bad_name'])
            return
        self.busy = True
        self.dm_name = name
        self.signin.set_busy(True)
        self.signin.set_error('')

        def ok(r):
            self.busy = False
            self.signin.set_busy(False)
            if self.code is not code:
                return
            st = r.get('state')
            if st == 'sent':
                if self.cfg.get('discord_name') != name:
                    self.cfg['discord_name'] = name
                    device.save_settings(self.cfg)
                self.dm_expires = r['expires']
                self.signin.set_mode('dm_wait', code['code'],
                                     (r['expires'] - time.time() * 1000) / 1000, r['number'])
                self.open_dms()
            elif st == 'wait':
                self.signin.set_error(f"Wait {r.get('seconds', 20)} s, then send it again.")
            elif st == 'expired':
                self.show_signin('The sign-in ran out. Start it again.')
            else:
                offer = ('link',) if st in ('dms_closed', 'dm_off', 'slow_down', 'dm_failed') else ('join',) if st == 'not_found' and self.links.get('invite') else ()
                self.show_dm(self.DM_ERR.get(st, "That didn't work. Try again, or use a /link code."), *offer)

        def err(e):
            self.busy = False
            self.signin.set_busy(False)
            if self.code is code:
                self.signin.set_error(self.say(e))

        self.bg(lambda: api.dm_start(code['poll'], name), ok, err)

    def use_link(self):
        """/link CODE in the Discord instead: the same sign-in carries on if one is open."""
        if self.code:
            self.signin.set_mode('code', self.code['code'],
                                 (self.code['expires'] - time.time() * 1000) / 1000)
        else:
            self.start_discord(False)

    def finish_browser(self, k):
        """The browser came back with the hand-off (on the listener's thread): finish the sign-in, and hand the
answer to the GUI thread. Returns it so the browser tab can say how it went."""
        code = self.code
        if not code:
            return {'state': 'expired'}
        self.completing = True
        try:
            r = api.complete_code(code['poll'], k, self.hwid)
        except Exception as e:
            self.completing = False
            self.bridge.done.emit(lambda exc=e: self.code is code and self.signin.set_error(self.say(exc)))
            raise
        self.bridge.done.emit(lambda: self.browser_done(code, r))
        return r

    def browser_done(self, code, r):
        self.completing = False
        if self.code is not code:
            return
        st = r.get('state')
        if st == 'signed_in':
            self.stop_code()
            self.signed_in(r['refresh'])
        elif st == 'device_limit':
            self.show_signin(self.device_limit_text(r.get('until')))
        elif st == 'expired':
            self.show_signin('That sign-in ran out. Click Sign in with Discord again.')
        else:
            self.signin.set_error("That didn't work. Try again, or use /link in the Discord.")

    def countdown(self):
        if self.code:
            left = (self.code['expires'] - time.time() * 1000) / 1000
            if left <= 0:
                return self.show_signin('The sign-in ran out. Start it again.')
            if self.signin.mode == 'dm_wait':
                left = (self.dm_expires - time.time() * 1000) / 1000
                if left <= 0:
                    return self.show_dm(self.DENIED['expired'])
            self.signin.set_left(left)

    def poll(self):
        if not self.code or getattr(self, 'polling', False):
            return
        self.polling = True
        code = self.code

        def ok(r):
            self.polling = False
            if self.code is not code:
                return
            st = r.get('state')
            if self.completing and st != 'signed_in':
                return
            if st == 'signed_in':
                self.stop_code()
                self.signed_in(r['refresh'])
            elif st == 'expired':
                self.show_signin('The sign-in ran out. Start it again.')
            elif st == 'device_limit':
                self.show_signin(self.device_limit_text(r.get('until')))
            elif st == 'denied':
                if self.signin.mode == 'dm_wait':
                    why = r.get('why')
                    self.show_dm(self.DENIED.get(why, self.DENIED['expired']),
                                 *(('link',) if why == 'off' else ()))
            elif st != 'waiting':
                self.show_signin("That didn't work. Try again.")

        def err(e):
            self.polling = False

        self.bg(lambda: api.poll_code(code['poll'], self.hwid), ok, err)

    def stop_code(self):
        self.stop_app()
        self.poll_timer.stop()
        self.count_timer.stop()
        self.code = None
        self.oauth_url = None
        self.listener.stop()

    def cancel_code(self):
        self.show_signin('')

    def copy_code(self):
        if self.code:
            QGuiApplication.clipboard().setText(f"/link {self.code['code']}")
            self.signin.copy_btn.set(text='Copied')
            QTimer.singleShot(1500, lambda: self.code and self.signin.copy_btn.set(text=f"Copy /link {self.code['code']}"))

    def device_limit_text(self, until):
        when = time.strftime('%b %d', time.localtime(until / 1000)) if until else 'next week'
        return f'Your account is on its PC limit (VIP: 1 PC, Free: 2), and a new PC can take over once a week (next: {when}). Need it sooner? Open a ticket in the Discord.'

    REDEEM_ERR = {
        'bad_code': "That code doesn't exist. Check it and try again.",
        'used': 'That code has already been used.',
        'already_yours': 'You already redeemed that code.',
        'has_lifetime': 'You have lifetime VIP already, so the code was not used. Give it to someone else.',
        'slow_down': 'Too many tries. Wait a few minutes.',
    }

    def redeem(self, code):
        if not self.refresh_token:
            return
        acct = self.main.account
        acct.set_redeem(True, 'Checking the code…')
        tok = self.refresh_token

        def ok(r):
            acct.code.clear()
            plan = 'lifetime' if r.get('plan') == 'lifetime' else f"until {fmt_until(r.get('until')).title()}"
            acct.set_redeem(False, f"You're VIP ({plan}). Getting RUNKIT VIP ready…", th.GREEN)
            self.refresh()

        def err(e):
            text = self.REDEEM_ERR.get(e.code) if isinstance(e, api.ApiError) else None
            if isinstance(e, api.ApiError) and e.code == 'signed_out':
                return self.session_failed(e)
            acct.set_redeem(False, text or self.say(e), RED_TXT)

        self.bg(lambda: api.redeem(tok, self.hwid, code), ok, err)

    def signed_in(self, refresh):
        self.refresh_token = refresh
        try:
            device.save_session(refresh)
        except OSError:
            pass
        self.show(self.main)
        self.main.show_page('ld_launch')
        self.refresh()

    def sign_out(self):
        tok = self.refresh_token
        self.refresh_token = None
        device.forget_session()
        self.s = None
        if tok:
            self.bg(lambda: api.sign_out(tok), lambda r: None, lambda e: None)
        self.show_signin('')

    def refresh(self):
        if not self.refresh_token:
            return self.show_signin('')
        self.retry_timer.stop()
        self.main.side.foot.set('Checking the server', '', th.MUTE)
        self.strip('checking', 'Checking your access', 'asking the RUNKIT server', icon=('shield', th.MUTE))
        tok, ch = self.refresh_token, self.cfg.get('channel', 'stable')
        self.bg(lambda: api.session(tok, self.hwid, ch), self.got_session, self.session_failed)

    def session_failed(self, e):
        if isinstance(e, api.ApiError) and e.code == 'signed_out':
            self.refresh_token = None
            device.forget_session()
            return self.show_signin('You were signed out on this PC (another PC took its place, or staff reset it). Sign in again.')
        self.offline(e)

    def offline(self, e):
        wait = 60 if isinstance(e, api.ApiError) and e.code == 'slow_down' else 20
        self.main.side.foot.set("Can't reach the server", 'retrying', th.RED)
        self.strip('offline',
                   "Can't reach the RUNKIT server" if getattr(e, 'code', '') == 'offline' else self.say(e),
                   f'{self.why(e)[:1].upper()}{self.why(e)[1:]}. Trying again in {wait} s.',
                   tint=th.RED, icon=('info', th.RED),
                   buttons=[('retry', 'Try again', 'dark', None, None, None)])
        self.retry_timer.start(wait * 1000)

    def got_session(self, r):
        """guild"""
        out, ms = r
        self.s = out
        self.links.update({k: out[k] for k in ('guild', 'invite', 'buy') if out.get(k)})
        ent = out['ent']
        self.cfg['channel'] = ent['channel']
        self.main.show_tester(ent['tester'], ent['channel'])
        self.main.side.foot.set('Connected',
                                'beta channel' if ent['channel'] == 'beta' else f'server online · {ms} ms',
                                th.BLUE if ent['channel'] == 'beta' else th.GREEN)
        self.fill_account()
        if out.get('loader') and selfupdate.newer(out['loader']) and selfupdate.frozen():
            return self.update_loader(out['loader'])
        if ent['tier'] == 'none':
            return self.gate(ent.get('reason'))
        if out.get('kill'):
            return self.killed(out['kill'].get('message'))
        if not out.get('build'):
            return self.nobuild()
        b = out['build']
        try:
            m = payload.verify_manifest(base64.b64decode(b['manifest']),
                                        base64.b64decode(b['sig']),
                                        base64.b64decode(PUBLIC_KEY), kind='payload')
            if m['edition'] != ent['tier'] or m['id'] != b['id']:
                raise payload.BuildError('The server sent the wrong build. Try again later.')
            if m.get('py') != payload.PY or selfupdate.cmp_version(m.get('loader_min'), VERSION) > 0:
                raise payload.BuildError('This RUNKIT needs a newer loader. Get it from #download in the Discord.')
        except payload.BuildError as e:
            return self.error(str(e))
        self.m = m
        self.fill_tiles()
        if self.cached():
            self.ready()
            return
        self.download()

    def fill_account(self):
        s = self.s
        ent, user, dev = s['ent'], s['user'], s['devices']
        name = user.get('name') or 'Signed in'
        sub = [('Discord linked', th.GREEN),
               (f"this PC, {dev['used']} of {dev['max']}", th.DIM)]
        if ent['tier'] == 'none':
            sub[1] = ({'not_member': 'not in the RUNKIT server',
                       'rules': 'rules not accepted yet',
                       'banned': 'banned from the Discord',
                       'blocked': 'blocked'}.get(ent.get('reason'), 'no access'), th.AMBER)
        badges = [('Tester', th.BLUE)] if ent['tester'] else []
        badges.append({'vip': ('VIP', gold()), 'free': ('Free', PURPLE)}.get(ent['tier'], ('No access', th.AMBER)))
        note = 'LIFETIME' if ent.get('plan') == 'lifetime' else f'ENDS {fmt_until(ent["until"])}' if ent.get('plan') == 'monthly' and ent.get('until') else ''
        for strip in (self.main.launch.acct, self.main.account.acct):
            strip.set(name, sub, badges, note)
        tier_line = {'vip': ('check', 'VIP · ' + {'lifetime': 'lifetime',
                                                  'monthly': f"monthly, ends {fmt_until(ent.get('until')).title()}",
                                                  'role': 'from your Discord role'}.get(ent.get('plan'), 'active'),
                             gold(), None),
                     'free': ('check', 'Free · you are in the RUNKIT server', PURPLE, None)}.get(
                         ent['tier'], ('cross', 'No access · ' + sub[1][0], th.AMBER, None))
        lines = [('check', 'Signed in with Discord', th.GREEN, None),
                 tier_line,
                 ('dot', 'PCs on your account (a new one can take over weekly)', None, f"{dev['used']}/{dev['max']}")]
        if ent['tester']:
            lines.append(('dot', 'Tester: the Release / Beta switch is in the header', th.BLUE, None))
        self.main.account.show_redeem(ent['tier'] == 'vip' and not (ent.get('plan') in ('lifetime', 'role')))
        t = self.main.account.tile
        t.set_head('ld_account', 'Your access', '')
        t.set_lines(lines)
        t.set_stat('Signed in as', name)
        self.main.settings.auto.setChecked(self.cfg.get('autolaunch', False))
        self.main.settings.about.setText(f"Loader v{VERSION}  ·  Python {payload.PY}  ·  {api.base().split('//')[-1]}")

    def fill_tiles(self, version_note=None):
        ent, m = self.s['ent'], self.m
        left, right = self.main.launch.left, self.main.launch.right
        beta = ent['channel'] == 'beta'
        if ent['tier'] == 'vip':
            left.set_head('ld_beta' if beta else 'ld_runkit',
                          'RUNKIT Beta' if beta else 'RUNKIT VIP',
                          'Early builds to test first. They may break.' if beta else 'Everything unlocked: hover cards, timers and the raid alarm.')
        else:
            left.set_head('ld_free', 'RUNKIT Free', 'Servers, laundering and menu looks.')
        left.set_bars(None)
        if m:
            left.set_stat('Version', f"v{m['version']}  ·  {version_note or 'up to date'}",
                          th.BLUE if beta else th.GREEN if not version_note else gold())
        else:
            left.set_stat('Version', '—', th.MUTE)
        notes = (m or {}).get('notes') or []
        if ent['tier'] == 'free' or ent['tier'] == 'none':
            right.pid, right.title = 'ld_getvip', 'Get VIP'
            right.blurb = 'Hover cards, grow and bench timers, the raid alarm and phone alerts.'
            right.clickable = True
            right.setCursor(Qt.PointingHandCursor)
            right.set_lines([])
            right.set_stat('VIP', 'Monthly or lifetime', gold())
        elif not m:
            right.clickable = False
            right.setCursor(Qt.ArrowCursor)
            right.set_head('ld_checks', 'Status', '')
            right.set_lines([('check', 'Your access is fine', th.GREEN, None),
                             ('cross', 'No RUNKIT build to run right now', th.AMBER, None),
                             ('dot', 'News and fixes show in #status', None, None)])
            right.set_stat('Channel', 'Beta' if beta else 'Release', th.BLUE if beta else th.TEXT)
        else:
            right.clickable = False
            right.setCursor(Qt.ArrowCursor)
            right.set_head('ld_news', 'New in this beta' if beta else "What's new",
                           f"v{m['version']}  ·  {self.ago(m.get('built'))}" if m else '')
            right.set_lines([('dot', n, None, None) for n in notes] or [('dot', 'Fixes and small changes', None, None)])
            right.set_stat('Report bugs' if beta else 'Channel', '#bug-reports' if beta else 'Release',
                           th.BLUE if beta else th.TEXT)
        n = self.main.news.tile
        n.set_head('ld_news', "What's new",
                   f"v{m['version']}  ·  {self.ago(m.get('built'))}" if m else 'Nothing yet')
        n.set_lines([('dot', x, None, None) for x in notes] or [('dot', 'Fixes and small changes', None, None)])
        n.set_stat('Channel', 'Beta' if beta else 'Release', th.BLUE if beta else th.TEXT)

    @staticmethod
    def ago(t):
        if not t:
            return ''
        d = time.time() - t
        if d < 3600:
            if d < 120:
                return 'released just now'
            return f'released {int(d // 60)} min ago'
        if d < 86400:
            return f'released {int(d // 3600)} h ago'
        return 'released ' + time.strftime('%b %d', time.localtime(t))

    def right_tile_clicked(self):
        if self.s and self.s['ent']['tier'] != 'vip':
            self.open_url(self.links.get('buy') or self.discord_url())

    def strip(self, kind, title, sub, tint=None, icon=None, buttons=(), progress=None, mono=True):
        self.state = kind
        self.main.launch.strip.set({
            'title': title,
            'sub': sub,
            'tint': tint,
            'icon': icon,
            'buttons': list(buttons),
            'progress': progress,
            'mono': mono,
        })

    def gate(self, reason):
        self.m = None
        self.fill_tiles()
        title, sub, color, bid, btext = GATES.get(reason, GATES['blocked'])
        buttons = [('retry', 'Check again', 'dark', None, None, None)]
        if bid:
            buttons.append((bid, btext, 'primary', BLURPLE, '#FFFFFF', None))
        self.main.side.foot.set('Connected',
                                {'not_member': 'not in the server', 'rules': 'rules not accepted'}.get(reason, 'no access'),
                                th.AMBER)
        self.strip('gate', title, sub, tint=color, icon=('info', color), buttons=buttons, mono=False)

    def killed(self, message):
        self.m = None
        self.fill_tiles()
        self.strip('killed', 'RUNKIT is switched off for now',
                   message or 'Check #status in the Discord.',
                   tint=th.RED, icon=('info', th.RED),
                   buttons=[('retry', 'Check again', 'dark', None, None, None)], mono=False)

    def nobuild(self):
        self.m = None
        self.fill_tiles()
        self.strip('nobuild', "RUNKIT isn't out yet", 'Watch #announcements in the Discord.',
                   icon=('clock', th.DIM),
                   buttons=[('retry', 'Check again', 'dark', None, None, None)], mono=False)

    def error(self, text):
        self.strip('error', text, 'Nothing was started.',
                   tint=th.RED, icon=('info', th.RED),
                   buttons=[('retry', 'Try again', 'dark', None, None, None)])

    def fail(self, e):
        self.error(self.say(e))

    WHY = {
        'certificate': 'security certificate check failed',
        'timeout': 'the connection timed out',
        'blocked': 'blocked, by a firewall or antivirus?',
        'dns': "couldn't look up the server",
        'network': 'check your internet',
    }

    @classmethod
    def why(cls, e):
        """What went wrong with a connection, short enough for a status line (players screenshot it for support)."""
        return cls.WHY.get(getattr(e, 'data', {}).get('why') if isinstance(e, api.ApiError) else '', 'check your internet')

    @staticmethod
    def say(e):
        if isinstance(e, payload.BuildError):
            return str(e)
        if isinstance(e, api.ApiError):
            return {
                'offline': "Can't reach the RUNKIT server. Check your internet.",
                'slow_down': 'Too many tries. Wait a minute.',
                'download_short': 'The download stopped early. Try again.',
                'download_failed': 'The download failed. Try again.',
                'cancelled': 'Download cancelled.',
            }.get(e.code, f'Server trouble ({e.code}). Try again soon.')
        return f'Something went wrong: {e}'

    def ready(self):
        ent, m = self.s['ent'], self.m
        beta = ent['channel'] == 'beta'
        self.fill_tiles()
        color = th.BLUE if beta else gold()
        if device.runkit_running():
            return self.strip('running', 'RUNKIT is running', 'Press F4 in ROB RUN for its menu.',
                              tint=th.GREEN, icon=('check', th.GREEN),
                              buttons=[('menu', 'Open its menu', 'dark', None, None, None)], mono=False)
        if self.stopped:
            reason, said = self.stopped.get('reason'), self.stopped.get('message')
            title, sub = STOP_TEXT.get(reason, ('RUNKIT stopped', None))
            self.stopped = None
            return self.strip('stopped', title, sub or said or 'Check #status in the Discord.',
                              tint=th.AMBER, icon=('info', th.AMBER),
                              buttons=[('launch', 'Launch again', 'primary', color, '#08131F' if beta else None, 'bolt')],
                              mono=False)
        self.strip('ready',
                   'Beta ready' if beta else 'Ready to launch',
                   f"v{m['version']} · signed{' beta build' if beta else ''} · checked just now",
                   tint=color,
                   icon=('flask', th.BLUE) if beta else ('check', th.GREEN),
                   buttons=[('launch', 'Launch beta' if beta else 'Launch RUNKIT', 'primary', color,
                             '#08131F' if beta else None, 'flask' if beta else 'bolt')])
        if self.autostart or self.cfg.get('autolaunch'):
            self.autostart = False
            QTimer.singleShot(400, self.launch)

    def strip_action(self, bid):
        if bid == 'launch':
            self.launch()
        elif bid == 'retry':
            self.refresh()
        elif bid == 'cancel':
            self.cancel_dl = True
        elif bid == 'join':
            self.open_url(self.links.get('invite') or self.discord_url())
        elif bid == 'discord':
            self.open_url(self.discord_url())
        elif bid == 'menu':
            self.open_runkit()

    def build_path(self):
        return os.path.join(device.BUILDS, self.m['id'] + '.rkb')

    def cached(self):
        p = self.build_path()
        return os.path.exists(p) and os.path.getsize(p) == self.m['size'] and payload.sha256_file(p) == self.m['sha256']

    def download(self):
        os.makedirs(device.BUILDS, exist_ok=True)
        b, m = self.s['build'], self.m
        self.cancel_dl = False
        total = m['size']
        state = {'last': 0.0, 'start': None}
        self.checks(downloading=0.0)
        self.strip('updating', f"Updating to v{m['version']}", 'starting the download',
                   progress=0.0, buttons=[('cancel', 'Cancel', 'dark', None, None, None)])
        self.spin_timer.start(33)

        def progress(done, size):
            now = time.monotonic()
            if state['start'] is None:
                state['start'] = (now, done)
            if now - state['last'] < 0.08 and done < size:
                return
            state['last'] = now
            t, d0 = state['start']
            rate = (done - d0) / max(0.001, now - t)
            left = (size - done) / rate if rate > 0 else 0
            sub = f'{rate / 1048576:.1f} MB/s · about {max(1, round(left))} s left' if done < size else 'checking'
            self.bridge.done.emit(lambda: self.on_progress(done / size, sub, done, size))

        def work():
            api.download(b['url'], b['ticket'], self.build_path(), total, progress, lambda: self.cancel_dl)
            if payload.sha256_file(self.build_path()) != m['sha256']:
                os.remove(self.build_path())
                raise payload.BuildError('The download came down damaged. Try again.')
            self.prune()
            return True

        def ok(_):
            self.spin_timer.stop()
            self.checks(done=True)
            self.ready()

        def err(e):
            self.spin_timer.stop()
            if isinstance(e, api.ApiError) and e.code == 'download_failed' and e.status == 401:
                return self.refresh()
            if isinstance(e, api.ApiError) and e.code == 'cancelled':
                self.fill_tiles()
                return self.strip('cancelled', 'Download cancelled', f"v{m['version']} is ready to download",
                                  buttons=[('retry', 'Download', 'dark', None, None, None)])
            self.checks(failed=True)
            self.fail(e)

        self.bg(work, ok, err)

    def on_progress(self, frac, sub, done, size):
        self.main.launch.strip.set_progress(frac, sub)
        self.checks(downloading=frac, done_mb=done / 1048576, size_mb=size / 1048576)

    def checks(self, downloading=None, done=False, failed=False, done_mb=0.0, size_mb=0.0):
        ent, m = self.s['ent'], self.m
        left, right = self.main.launch.left, self.main.launch.right
        frac = 1.0 if done else downloading or 0.0
        left.set_head(left.pid, left.title, 'Getting the newest build before it starts.')
        left.set_bars([
            ('Download', frac, f'{done_mb:.1f} / {size_mb:.1f} MB' if size_mb else 'starting', gold()),
            ('Check signature', 1.0 if done else 0.0, 'passed' if done else 'next', th.GREEN if done else th.MUTE),
        ])
        left.set_stat('Updating to', f"v{m['version']}", gold())
        plan = {'lifetime': 'VIP lifetime', 'monthly': 'VIP monthly', 'role': 'VIP'}.get(ent.get('plan'), 'Free')
        dl = ('cross', f"Downloading v{m['version']}", th.RED, None) if failed else ('check', f"Downloaded v{m['version']}", th.GREEN, None) if done else ('spin', f"Downloading v{m['version']}", gold(), f'{round(frac * 100)}%')
        right.clickable = False
        right.set_head('ld_checks', 'Checks', '')
        right.set_lines([('check', 'Signed in', th.GREEN, None),
                         ('check', f'Access checked  ·  {plan}', th.GREEN, None),
                         dl,
                         ('check' if done else 'todo', 'Check the signature', th.GREEN if done else None, None),
                         ('todo', 'Launch RUNKIT', None, None)])
        right.set_stat('Server', 'Online', th.GREEN)

    def spin(self):
        t = self.main.launch.right
        t.phase = (t.phase + 0.03) % 1.0
        t.update()

    def prune(self):
        """Keep the build just downloaded and the one before it."""
        try:
            files = sorted((os.path.join(device.BUILDS, f) for f in os.listdir(device.BUILDS) if f.endswith('.rkb')),
                           key=os.path.getmtime, reverse=True)
            for f in files[2:]:
                os.remove(f)
            for f in os.listdir(device.BUILDS):
                if f.endswith('.part') and not f.startswith(self.m['id']):
                    os.remove(os.path.join(device.BUILDS, f))
        except OSError:
            pass

    RUNKIT_IPC = 'RUNKIT_ipc'

    def open_runkit(self):
        """RUNKIT is already running: bring up its menu and close the loader (it stays open if RUNKIT doesn't answer)."""
        sock = QLocalSocket()
        sock.connectToServer(self.RUNKIT_IPC)
        if not sock.waitForConnected(1500):
            return self.ready()
        sock.write(b'open')
        sock.flush()
        sock.waitForBytesWritten(1000)
        sock.disconnectFromServer()
        self.signin.hide()
        self.main.hide()
        self.app.quit()

    def launch(self):
        """ready"""
        if self.state not in ('ready', 'stopped'):
            return
        if device.runkit_running():
            return self.open_runkit()
        b, m, ent = self.s['build'], self.m, self.s['ent']
        self.strip('launching', 'Starting RUNKIT', 'checking the build',
                   tint=gold(), icon=('bolt', gold()))

        def work():
            path = self.build_path()
            if payload.sha256_file(path) != m['sha256']:
                raise payload.BuildError('The downloaded build was changed on disk, so it was not started.')
            build = payload.Build(payload.decrypt(open(path, 'rb').read(), base64.b64decode(b['key']), m['id']))
            if build.meta.get('edition') != m['edition']:
                raise payload.BuildError('That build is not the one the server sent.')
            return build

        def ok(build):
            u = self.s['user']
            self.result = (build, {
                'build': m['id'],
                'version': m['version'],
                'edition': m['edition'],
                'channel': ent['channel'],
                'refresh': self.refresh_token,
                'hwid': self.hwid,
                'check': int(self.s.get('check') or 600),
                'user': u.get('name') or '',
                'tester': ent['tester'],
            })
            self.signin.hide()
            self.main.hide()
            self.app.quit()

        def err(e):
            if isinstance(e, payload.BuildError) and 'changed on disk' in str(e):
                try:
                    os.remove(self.build_path())
                except OSError:
                    pass
            self.fail(e)

        self.bg(work, ok, err)

    def update_loader(self, info):
        self.strip('loader', 'Updating the loader', f'v{VERSION} → v{info["version"]}',
                   progress=0.0, tint=gold(), icon=('bolt', gold()))

        def progress(done, size):
            self.bridge.done.emit(lambda: self.main.launch.strip.set_progress(done / max(1, size)))

        def ok(_):
            self.signin.hide()
            self.main.hide()
            self.app.quit()

        self.bg(lambda: selfupdate.apply(info, progress), ok)

    def setting_changed(self, key, value):
        self.cfg[key] = value
        self.save_cfg()

    def channel_picked(self, ch):
        self.cfg['channel'] = ch
        self.save_cfg()
        self.refresh()

    def clear_cache(self):
        keep = self.build_path() if self.m else None
        try:
            for f in os.listdir(device.BUILDS):
                p = os.path.join(device.BUILDS, f)
                if p != keep or self.state != 'ready':
                    os.remove(p)
        except OSError:
            pass
        if self.s:
            self.refresh()
