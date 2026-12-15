import json
import math
import os
import queue
import threading
import time
import safejson
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'launder_state.json')
SNAPS = os.path.join(HERE, 'samples', 'desk')
PERIOD = 30.0
BASE = 450.0
PILE = [(50000000, 2.0), (25000000, 1.5), (10000000, 1.0), (5000000, 0.7), (2500000, 0.5), (1000000, 0.35), (500000, 0.25), (250000, 0.15)]
HOMES = {'trailer': ('Trailer', 1, 5000000), 'small': ('Small House', 3, 50000000)}
HOME_ORDER = ['trailer', 'small']
COUNTERS = {
    'uncommon': ('Banknote Counter', 0.15),
    'epic': ('Banknote Counter', 0.2),
    'legendary': ('Banknote Counter', 0.3),
}
COUNTER_ORDER = [None, 'uncommon', 'epic', 'legendary']
VIP = 0.5
CABLE = 0.5
TAX = 0.05
DESK_TARGET = 'money_workbench_name'
SOON = 1800


def pile_bonus(amount):
    for threshold, bonus in PILE:
        if amount >= threshold:
            return bonus, threshold
    return 0.0, 0


def next_pile(amount):
    up = [(threshold, bonus) for threshold, bonus in PILE if threshold > amount]
    return min(up) if up else None


def pay(bonus, cable=False):
    return float(math.floor(BASE * max(0.0, 1 + bonus) * (1 - CABLE if cable else 1) + 1e-06))


def per_period(amount, extra, cable=False):
    return pay(extra + pile_bonus(amount)[0], cable)


def drain(amount, extra, cable=False, limit=None):
    a = amount
    l = limit
    n = 0
    a = float(a)
    while a > 0.5 and (l is None or n < l):
        bonus, threshold = pile_bonus(a)
        tick = pay(extra + bonus, cable)
        if tick <= 0:
            return math.inf, a
        k = math.ceil(a / tick) if threshold == 0 else math.floor((a - threshold) / tick) + 1
        if l is not None:
            k = min(k, l - n)
        a, n = max(0.0, a - k * tick), n + k
    if a <= 0.5:
        return n, 0.0
    return n, a


def parse_money(text):
    s = str(text).strip().lower().replace('$', '').replace(',', '').replace(' ', '')
    mult = 1
    if s.endswith('m'):
        s, mult = s[:-1], 1000000
    elif s.endswith('k'):
        s, mult = s[:-1], 1000
    try:
        v = float(s) * mult
        if v >= 0:
            return int(round(v))
        return None
    except ValueError:
        return None


def short_money(v):
    v = int(round(v))
    if v >= 1000000:
        return '$' + f'{v / 1000000:.2f}'.rstrip('0').rstrip('.') + 'M'
    if v >= 10000:
        return f'${v / 1000:.0f}k'
    if v >= 1000:
        return '$' + f'{v / 1000:.1f}'.rstrip('0').rstrip('.') + 'k'
    return f'${v:,}'


def when(at, now=None):
    now = now or time.time()
    clock = time.strftime('%I:%M %p', time.localtime(at)).lstrip('0')
    if time.localtime(at)[:3] == time.localtime(now)[:3]:
        return clock
    return time.strftime('%a ', time.localtime(at)) + clock


def fmt_span(s):
    s = max(0, int(s))
    if s >= 86400:
        return f'{s // 86400}d {(s % 86400) // 3600}h'
    if s >= 3600:
        return f'{s // 3600}h {(s % 3600) // 60:02d}m'
    if s >= 60:
        return f'{s // 60}m'
    return '<1m'


def fmt_clock(s):
    s = max(0, int(math.ceil(s)))
    days, s = divmod(s, 86400)
    hours, s = divmod(s, 3600)
    minutes, s = divmod(s, 60)
    if days:
        return f'{days}d {hours}:{minutes:02d}:{s:02d}'
    if hours:
        return f'{hours}:{minutes:02d}:{s:02d}'
    return f'{minutes}:{s:02d}'


def money(v):
    return f'${int(round(v)):,}'


class Desk:
    def __init__(self, path=STATE):
        self.path = path
        self.d = {}
        self.load()

    def load(self):
        self.d = safejson.read(self.path)
        if not isinstance(self.d, dict):
            self.d = {}
        d = self.d
        if d.get('home') not in HOMES:
            d['home'] = 'small'
        d.setdefault('counters', [])
        d.setdefault('vip', False)
        d.setdefault('vip_until', None)
        d.setdefault('cable', False)
        d.setdefault('extra', 0)
        d.setdefault('tax', False)
        d.setdefault('amount', 0.0)
        d.setdefault('at', time.time())
        d.setdefault('loaded', 0.0)
        d.setdefault('done_at', None)
        d.setdefault('done_told', True)
        d.setdefault('touched', False)
        d.setdefault('history', [])
        d.setdefault('paused', None)
        self.fit()

    def save(self):
        safejson.write(self.path, self.d)

    @property
    def slots(self):
        return HOMES[self.d['home']][1]

    @property
    def cap(self):
        return HOMES[self.d['home']][2]

    def fit(self):
        counters = self.d['counters']
        while len(counters) < self.slots:
            counters.append(None)

    def counters_bonus(self):
        return sum(COUNTERS[c][1] for c in self.d['counters'][:self.slots] if c in COUNTERS)

    def extra(self, vip=None):
        if vip is None:
            vip = self.d['vip']
        return self.counters_bonus() + (VIP if vip else 0) + self.d['extra'] / 100.0

    def vip_on(self, at):
        until = self.d.get('vip_until')
        return bool(self.d['vip'] and (until is None or at < until))

    def change(self, fn, now=None):
        now = now or time.time()
        self.rebase(now)
        fn()
        self.fit()
        self.check_done(now)

    def set_home(self, key, now=None):
        self.change(lambda: self.d.update(home=key), now)

    def cycle_counter(self, i, now=None):
        self.d['touched'] = True

        def fn():
            counters = self.d['counters']
            counters[i] = COUNTER_ORDER[(COUNTER_ORDER.index(counters[i]) + 1) % len(COUNTER_ORDER)]

        self.change(fn, now)

    def set_counter(self, i, tier, now=None):
        self.d['touched'] = True
        self.change(lambda: self.d['counters'].__setitem__(i, tier), now)

    def set_flag(self, key, value, now=None):
        if key == 'vip':
            self.d['touched'] = True

        def fn():
            self.d[key] = value
            if key == 'vip' and not value:
                self.d['vip_until'] = None

        self.change(fn, now)

    def set_vip_until(self, until, now=None):
        self.d['touched'] = True

        def fn():
            self.d['vip'] = True
            self.d['vip_until'] = until

        self.change(fn, now)

    def set_extra(self, pct, now=None):
        self.d['touched'] = True
        self.change(lambda: self.d.update(extra=int(pct)), now)

    def ticks_between(self, t0, t1):
        return max(0, int((t1 - t0) // PERIOD))

    def amount_at(self, now=None):
        now = now or time.time()
        amount, anchor = self.d['amount'], self.d['at']
        if amount <= 0 or now <= anchor or self.d.get('paused'):
            return max(0.0, amount)
        ticks = self.ticks_between(anchor, now)
        until = self.d.get('vip_until')
        cable = self.d['cable']
        if self.d['vip'] and until is not None and anchor < until < now:
            vip_ticks = self.ticks_between(anchor, until)
            _, amount = drain(amount, self.extra(True), cable, vip_ticks)
            _, amount = drain(amount, self.extra(False), cable, ticks - vip_ticks)
            return amount
        _, amount = drain(amount, self.extra(self.vip_on(anchor)), cable, ticks)
        return amount

    def rebase(self, now=None):
        now = now or time.time()
        self.check_done(now)
        amount = self.amount_at(now)
        ticks = self.ticks_between(self.d['at'], now)
        self.d['amount'] = amount
        self.d['at'] = self.d['at'] + ticks * PERIOD if amount > 0 else now
        return amount

    def left_s(self, now=None):
        now = now or time.time()
        amount = self.amount_at(now)
        if amount <= 0:
            return 0.0
        if self.d.get('paused'):
            return math.inf
        anchor = self.d['at'] + self.ticks_between(self.d['at'], now) * PERIOD
        until = self.d.get('vip_until')
        if self.d['vip'] and until is not None and until > anchor:
            vip_ticks = self.ticks_between(anchor, until)
            spent, rest = drain(amount, self.extra(True), self.d['cable'], vip_ticks)
            if rest <= 0:
                return anchor + spent * PERIOD - now
            spent2, _ = drain(rest, self.extra(False), self.d['cable'])
            return anchor + spent * PERIOD + spent2 * PERIOD - now
        spent, _ = drain(amount, self.extra(self.vip_on(now)), self.d['cable'])
        return anchor + spent * PERIOD - now

    def rate_h(self, now=None):
        now = now or time.time()
        amount = self.amount_at(now)
        if amount <= 0 or self.d.get('paused'):
            return 0.0
        return per_period(amount, self.extra(self.vip_on(now)), self.d['cable']) * 3600 / PERIOD

    def bonus_now(self, now=None):
        now = now or time.time()
        amount = self.amount_at(now)
        return self.extra(self.vip_on(now)) + pile_bonus(amount)[0]

    def set_amount(self, amount, now=None, kind='set'):
        now = now or time.time()
        old = self.amount_at(now)
        value = max(0.0, float(amount))
        loaded = value if old <= 0 else self.d['loaded'] + max(0.0, value - old)
        self.d['loaded'] = max(loaded, value)
        beat = self.d.get('beat')
        self.d['amount'] = value
        self.d['at'] = beat + math.floor((now - beat) / PERIOD) * PERIOD if beat is not None and value > 0 else now
        self.d['done_at'] = None
        self.d['done_told'] = value <= 0
        if value <= 0:
            self.d['paused'] = None
        self.d['history'] = (self.d['history'] + [{'at': now, 'kind': kind, 'amount': round(value)}])[-60:]

    def sync(self, value, at, recent=False, tick_at=None):
        before = self.amount_at(at)
        tick = per_period(max(before, value, 1.0), self.extra(self.vip_on(at)), self.d['cable'])
        delta = value - before
        d = self.d
        if d.get('paused'):
            return self.sync_paused(value, at, recent, tick_at, before, tick)
        hold_at = self.stalled(value, at, tick)
        if hold_at is not None:
            self.hold(value, at, hold_at)
            d['read_at'] = at
            d['read_value'] = value
            return 'paused', delta
        if before <= 0.5:
            first = d.get('read_at') is None and not d['history']
            kind = 'first' if first else ('put' if value > 0 else 'same')
            d['loaded'] = float(value)
        elif delta > 1.5 * tick:
            kind = 'put'
            d['loaded'] += delta
        elif delta < -2.5 * tick:
            kind = 'took' if recent else 'fix'
            if recent:
                d['loaded'] = max(float(value), d['loaded'] + delta)
        else:
            kind = 'same'
        d['loaded'] = max(d['loaded'], float(value))
        beat = d.get('beat')
        if tick_at is not None and value > 0:
            beat = tick_at
            d['beat'] = tick_at
            anchor = tick_at
        elif beat is not None and value > 0 and (kind != 'same' or abs(delta) < 0.5 * tick):
            anchor = beat + math.floor((at - beat) / PERIOD) * PERIOD
        else:
            d['beat'] = None
            anchor = at - PERIOD / 2 if value > 0 else at
        d['amount'] = float(value)
        d['at'] = anchor
        d['done_at'] = None
        d['done_told'] = value <= 0
        d['read_at'] = at
        d['read_value'] = value
        if kind != 'same':
            d['history'] = (d['history'] + [{'at': at, 'kind': kind, 'amount': round(value)}])[-60:]
        return kind, delta

    def stalled(self, value, at, tick):
        d = self.d
        read_at = d.get('read_at')
        read_value = d.get('read_value')
        if not value or not read_at or read_value is None or value > read_value:
            return None
        if at - read_at < PERIOD + 3:
            return None
        if tick <= 0:
            return None
        if any(item['at'] > read_at + 0.5 and item['kind'] in ('set', 'add') for item in d['history']):
            return None
        ticks = self.ticks_between(read_at, at)
        drop_ticks = round((read_value - value) / tick)
        if drop_ticks == 0 or (drop_ticks <= 2 and ticks >= 6):
            return read_at + drop_ticks * PERIOD
        return None

    def hold(self, value, at, since=None):
        d = self.d
        d['amount'] = float(value)
        d['at'] = at
        d['paused'] = since or at
        d['beat'] = None
        d['done_at'] = None
        d['done_told'] = value <= 0
        d['history'] = (d['history'] + [{'at': at, 'kind': 'paused', 'amount': round(value)}])[-60:]

    def pause(self, now=None, since=None):
        now = now or time.time()
        if self.d.get('paused'):
            return False
        amount = self.rebase(now)
        if amount <= 0:
            return False
        self.hold(amount, now, since)
        return True

    def resume(self, now=None, tick_at=None):
        now = now or time.time()
        d = self.d
        if not d.get('paused'):
            return False
        d['paused'] = None
        d['at'] = tick_at if tick_at is not None else now
        d['beat'] = tick_at
        d['history'] = (d['history'] + [{'at': now, 'kind': 'resumed', 'amount': round(d['amount'])}])[-60:]
        return True

    def sync_paused(self, value, at, recent, tick_at, before, tick):
        d = self.d
        delta = value - before
        last_read = d.get('read_at')
        if abs(delta) < 0.5:
            kind = 'same'
        elif delta > 0:
            kind = 'put'
            d['loaded'] += delta
        elif value > 0 and recent and last_read and -delta > 2.5 * tick * (self.ticks_between(last_read, at) + 1):
            kind = 'took'
            d['loaded'] = max(float(value), d['loaded'] + delta)
        elif value <= 0:
            kind = 'took' if recent else 'fix'
        else:
            kind = 'resumed'
        d['loaded'] = max(d['loaded'], float(value))
        if kind == 'resumed' or value <= 0:
            d['paused'] = None
            d['beat'] = tick_at if value > 0 else None
            if tick_at is not None:
                anchor = tick_at
            else:
                anchor = at - PERIOD / 2 if value > 0 else at
        else:
            anchor = at
        d['amount'] = float(value)
        d['at'] = anchor
        d['done_at'] = None
        d['done_told'] = value <= 0
        d['read_at'] = at
        d['read_value'] = value
        if kind != 'same':
            d['history'] = (d['history'] + [{'at': at, 'kind': kind, 'amount': round(value)}])[-60:]
        return kind, delta

    def measure(self, before, after, at):
        drop = before - after
        if not (BASE * 0.4 < drop < BASE * 6):
            return None
        rate = drop / BASE * (2 if self.d['cable'] else 1) - 1
        upgrades = round(rate - pile_bonus(before)[0], 2)
        self.d['measured'] = {'at': at, 'drop': drop, 'upgrades': upgrades}
        return upgrades

    def match(self, ups, now=None):
        from itertools import combinations_with_replacement
        target = round(ups - self.d['extra'] / 100.0, 2)
        best = None
        for vip in (self.d['vip'], not self.d['vip']):
            for count in range(self.slots + 1):
                for combo in combinations_with_replacement(['uncommon', 'epic', 'legendary'], count):
                    value = round(sum(COUNTERS[c][1] for c in combo) + (VIP if vip else 0), 2)
                    if abs(value - target) < 0.011:
                        score = (vip != self.d['vip'], count)
                        if best is not None and not (score < best[0]):
                            continue
                        best = (score, vip, list(combo))
        if best is None:
            return False
        _, vip, combo = best

        def fn():
            self.d['counters'] = combo + [None] * (self.slots - len(combo))
            if vip != self.d['vip']:
                self.d['vip'] = vip
                self.d['vip_until'] = None
            return None

        self.change(fn, now)
        return True

    def add(self, cash, now=None):
        now = now or time.time()
        current = self.amount_at(now)
        self.set_amount(min(self.cap, current + max(0.0, float(cash))), now, 'add')
        return current + cash > self.cap

    def clear(self, now=None):
        self.set_amount(0, now, 'set')

    def laundered(self, now=None):
        current = self.amount_at(now)
        done = max(0.0, self.d['loaded'] - current)
        return done, (done * (1 - TAX) if self.d['tax'] else done)

    def check_done(self, now=None):
        now = now or time.time()
        if self.d['amount'] > 0 and self.d.get('done_at') is None and self.amount_at(now) <= 0:
            self.d['done_at'] = self.d['at'] + self.left_from_anchor()
            self.d['done_told'] = False
            return True
        return False

    def left_from_anchor(self):
        amount = self.d['amount']
        anchor = self.d['at']
        until = self.d.get('vip_until')
        if self.d['vip'] and until is not None and until > anchor:
            vip_ticks = self.ticks_between(anchor, until)
            spent, rest = drain(amount, self.extra(True), self.d['cable'], vip_ticks)
            extra = drain(rest, self.extra(False), self.d['cable'])[0] if rest > 0 else 0
            return (spent + extra) * PERIOD
        return drain(amount, self.extra(self.vip_on(anchor)), self.d['cable'])[0] * PERIOD

    def curve(self, now=None, points=48):
        now = now or time.time()
        amount = self.amount_at(now)
        left = self.left_s(now)
        if amount <= 0 or not math.isfinite(left):
            return [(0.0, amount)], []
        curve_points = []
        steps = []
        a, elapsed = amount, 0.0
        until = self.d.get('vip_until')
        cable = self.d['cable']
        while a > 0.5:
            vip = self.vip_on(now + elapsed)
            bonus, threshold = pile_bonus(a)
            tick = per_period(a, self.extra(vip), cable)
            if tick <= 0:
                break
            count = math.ceil(a / tick) if threshold == 0 else math.floor((a - threshold) / tick) + 1
            if vip and until is not None and until > now + elapsed:
                count = min(count, max(1, math.ceil((until - now - elapsed) / PERIOD)))
            curve_points.append((elapsed, a))
            a, elapsed = max(0.0, a - count * tick), elapsed + count * PERIOD
            if a > 0.5:
                steps.append((elapsed, a, self.extra(self.vip_on(now + elapsed)) + pile_bonus(a)[0]))
        curve_points.append((elapsed, 0.0))
        return curve_points, steps

    def view(self, now=None):
        now = now or time.time()
        amount = self.amount_at(now)
        left = self.left_s(now)
        done, bank = self.laundered(now)
        next_threshold = next_pile(amount) if amount > 0 else None
        points, steps = self.curve(now)
        ticks = self.ticks_between(self.d['at'], now)
        paused = self.d.get('paused') if amount > 0 else None
        next_tick = self.d['at'] + (ticks + 1) * PERIOD - now if amount > 0 and not paused else None
        tick = min(amount, per_period(amount, self.extra(self.vip_on(now)), self.d['cable'])) if amount > 0 else 0.0
        extra = self.extra(self.vip_on(now))
        result = {
            'amount': amount,
            'left': left,
            'empty_at': now + left if math.isfinite(left) else None,
            'loaded': self.d['loaded'],
            'tick': tick,
            'next_tick': next_tick,
            'rate_h': self.rate_h(now),
            'bonus': self.bonus_now(now),
            'pile': pile_bonus(amount)[0],
            'extra': extra,
            'laundered': done,
            'bank': bank,
            'cap': self.cap,
            'home': self.d['home'],
            'slots': self.slots,
            'counters': self.d['counters'][:self.slots],
            'vip': self.d['vip'],
            'vip_until': self.d.get('vip_until'),
            'cable': self.d['cable'],
            'tax': self.d['tax'],
            'extra_pct': self.d['extra'],
            'next_pile': next_threshold,
            'steps': steps,
            'done_at': self.d.get('done_at'),
            'set_at': self.d['at'] if self.d['history'] else None,
            'read_at': self.d.get('read_at'),
            'measured': self.d.get('measured'),
            'paused': paused,
        }
        result.update({
            'run_h': per_period(amount, extra, self.d['cable']) * 3600 / PERIOD if amount > 0 else 0.0,
        })
        return result


class DeskAlerts:
    def __init__(self):
        self.fired = set()

    def check(self, desk, cfg, now=None):
        now = now or time.time()
        out = []
        d = desk.d
        if desk.check_done(now):
            desk.save()
        if d.get('done_at') and not d.get('done_told'):
            d['done_told'] = True
            desk.save()
            if cfg.get('launder_alert_done', True) and now - d['done_at'] < 43200:
                _, bank = desk.laundered(now)
                suffix = '' if now - d['done_at'] < 120 else f'  ·  at {when(d["done_at"], now)}'
                out.append(('ready', 'Laundering done', f'{short_money(bank)} reached your bank{suffix}'))
            return out
        if cfg.get('launder_alert_soon', False) and d['amount'] > 0:
            left = desk.left_s(now)
            key = ('soon', round(d['at']))
            if not (0 < left <= SOON):
                return out
            if key not in self.fired:
                self.fired.add(key)
                out.append(('soon', 'Laundering desk', f'Empty in {fmt_span(left)}  ·  top it up to keep it running'))
        return out


class DeskWatch:
    def __init__(self, desk, cfg, pop=None, log=None, on_change=None):
        self.desk = desk
        self.cfg = cfg
        self.pop = pop or (lambda: None)
        self.log = log or (lambda m: None)
        self.on_change = on_change or (lambda: None)
        self.last_target = None
        self.last_aim = 0.0
        self.last_pop = 0.0
        self.last_frame = 0.0
        self.last_view = 0.0
        self.last_snap = 0.0
        self.busy = False
        self.results = queue.Queue()
        self.pending = None
        self.shown = None
        self.session_pop = False
        self.reads = 0
        self.saved = self.count()
        self._reader = None
        self.last_open = 0.0
        self.closed_since = 0.0
        self.closed_snaps = 0
        self.want_frame = False
        self.ltab = None
        self.ltab_snaps = 0

    @staticmethod
    def count():
        try:
            return len([f for f in os.listdir(SNAPS) if f.endswith('.jpg')])
        except OSError:
            return 0

    def reader(self):
        if self._reader is None:
            try:
                import deskread
                self._reader = deskread if deskread.available() else False
            except Exception as exc:
                self.log(f'launder: desk reader off ({exc})')
                self._reader = False
        return self._reader

    def reading(self):
        return bool(self.cfg.get('launder_read', True) and self.reader())

    def on_event(self, ev):
        if ev['kind'] != 'target':
            return None
        self.last_target = ev['name']
        if ev['name'] != DESK_TARGET:
            return None
        now = time.time()
        self.last_aim = now
        if now - self.last_view > 60:
            self.session_pop = False
        if self.reading() or not self.cfg.get('launder_pop_aim', True):
            return None
        if now - self.last_pop < 300:
            return None
        self.last_pop = now
        v = self.desk.view(now)
        if v['amount'] > 0:
            if v['empty_at']:
                msg = f"{short_money(v['amount'])} left  ·  empty at {when(v['empty_at'], now)}"
            else:
                msg = f"{short_money(v['amount'])} left"
            self.pop('Laundering desk', msg, 5)
            return None
        self.pop('Laundering desk', 'Put cash on? Tell RUNKIT in F4 > Laundering', 5)
        return None

    def tick(self, game_fg, game_rect):
        frame = game_rect
        self.drain()
        if not (self.reading() and not self.busy and game_fg and frame):
            return None
        now = time.time()
        if self.last_target != DESK_TARGET:
            return None
        if now - self.last_aim > 180 and now - self.last_view > 180:
            return None
        gap = 0.5 if (now - self.last_open < 3 or now - self.last_aim < 3) else 1.0
        if now - self.last_frame < gap:
            return None
        self.last_frame = now
        self.busy = True
        want = (self.cfg.get('launder_snaps', True) and self.closed_snaps < 6 and self.closed_since
                and now - self.closed_since > 2.5 and now - self.last_open < 120 and not self.want_frame)
        if want:
            self.want_frame = True
        threading.Thread(target=self._read, args=(frame, want), daemon=True).start()
        return None

    def _read(self, rect, frame=False):
        try:
            at = time.time()
            kind, value, img = self.reader().read(rect)
            if frame and kind == 'closed':
                from PIL import ImageGrab
                shot = ImageGrab.grab(bbox=tuple(int(v) for v in rect), all_screens=True).convert('RGB')
                shot.thumbnail((1280, 720))
                img = shot
                kind = 'closed_frame'
            self.results.put((at, kind, value, img))
            self.busy = False
        except Exception as exc:
            self.log(f'launder: desk read error {exc}')
            self.busy = False

    def drain(self):
        while not self.results.empty():
            try:
                at, kind, value, img = self.results.get()
                if kind == 'closed_frame':
                    self.save_closed(img, at)
                    kind = 'closed'
                if kind == 'closed':
                    if self.last_open and not self.closed_since:
                        self.closed_since = at
                    continue
                self.last_view = at
                self.last_open = at
                self.closed_since = 0.0
                self.want_frame = False
                if kind == 'ltab':
                    self.got_tab(value, at, img)
                    continue
                if kind == 'value':
                    self.got(value, at)
                    continue
                if not self.cfg.get('launder_snaps', True):
                    continue
                if self.saved >= 40:
                    continue
                if at - self.last_snap <= 10:
                    continue
                if img is None:
                    continue
                self.last_snap = at
                os.makedirs(SNAPS, exist_ok=True)
                img.save(os.path.join(SNAPS, datetime.now().strftime('%m%d_%H%M%S') + '_unread.jpg'), quality=92)
                self.saved += 1
                self.log(f'launder: could not read the desk ({value}); picture saved')
            except Exception:
                pass

    def save_closed(self, img, at):
        self.want_frame = False
        if img is None:
            return None
        try:
            os.makedirs(SNAPS, exist_ok=True)
            img.save(os.path.join(SNAPS, datetime.now().strftime('%m%d_%H%M%S') + '_away.jpg'), quality=88)
            self.closed_snaps += 1
            self.closed_since = at + 6
            self.log('launder: desk screen away while still at the desk; picture saved')
        except Exception:
            return None

    def got_tab(self, said, at, img=None):
        running = 'running'
        stopped = 'stopped'
        if img is not None and self.ltab_snaps < 3 and self.cfg.get('launder_snaps', True) and (said is None or not self.ltab_snaps):
            try:
                os.makedirs(SNAPS, exist_ok=True)
                img.save(os.path.join(SNAPS, datetime.now().strftime('%m%d_%H%M%S') + f'_tab_{said}.jpg'), quality=90)
            except Exception:
                pass
            self.ltab_snaps += 1
        if said not in (stopped, running):
            self.ltab = None
            return None
        if not self.ltab or self.ltab[0] != said:
            self.ltab = (said, at)
            return None
        self.ltab = None
        if said == stopped:
            if self.desk.pause(at):
                self.log('launder: the desk says laundering is stopped')
                self.on_change()
                self.pop('Laundering paused', 'The desk is stopped: RUNKIT holds the timer until it runs again', 5)
                return None
        elif said == running:
            if self.desk.resume(at):
                self.log('launder: the desk says laundering runs again')
                self.on_change()
                v = self.desk.view(at)
                suffix = f"  ·  empty at {when(v['empty_at'], at)}" if v['empty_at'] else ''
                self.pop('Laundering again', f"{short_money(v['amount'])} on the desk{suffix}", 5)
                return None
        return None

    def got(self, v, at):
        e = at
        prev = self.shown
        if prev and prev[0] == v:
            self.shown = (v, prev[1], e)
            if v > 0 and e - prev[1] >= PERIOD + 3 and not self.desk.d.get('paused'):
                kind, delta = self.desk.sync(v, e, recent=True)
                if kind == 'paused':
                    self.stopped(v, e)
            return None
        if self.pending and self.pending[0] == v and e - self.pending[1] > 5:
            self.pending = (v, e)
            return None
        if not self.pending or self.pending[0] != v:
            self.pending = (v, e)
            return None
        b = self.pending[1]
        self.pending = None
        self.reads += 1
        old = self.shown
        self.shown = (v, b, e)
        if old and 0 < v < old[0] and b - old[2] < 2.5:
            ups = self.desk.measure(old[0], v, b)
            if ups is not None:
                self.log(f'launder: desk laundered {short_money(old[0] - v)} in one tick = upgrades +{round(ups * 100)}%')
                if not self.desk.d.get('touched'):
                    if abs(ups - self.desk.extra(self.desk.vip_on(b))) > 0.011:
                        if self.desk.match(ups, b):
                            self.log(f"launder: counters set from the desk: {self.desk.d['counters']}, VIP {self.desk.d['vip']}")
        recent = bool(self.desk.d.get('read_at')) and (b - self.desk.d['read_at'] < 300)
        if old and 0 < v < old[0] and b - old[2] < 2.5:
            tick_at = (old[2] + b) / 2
        else:
            tick_at = None
        kind, delta = self.desk.sync(v, b, recent=recent, tick_at=tick_at)
        self.on_change()
        if kind == 'paused':
            self.stopped(v, b)
            return None
        if kind != 'same':
            self.log(f'launder: desk shows {v:,} ({kind} {delta:+,.0f})')
        if kind == 'resumed':
            view = self.desk.view(b)
            suffix = f"  ·  empty at {when(view['empty_at'], b)}" if view['empty_at'] else ''
            self.pop('Laundering again', f'{short_money(v)} on the desk{suffix}', 5)
            self.session_pop = True
            return None
        if not self.cfg.get('launder_pop_aim', True):
            return None
        view = self.desk.view(b)
        if view['empty_at'] and v > 0:
            suffix = f"  ·  empty at {when(view['empty_at'], b)}"
        else:
            suffix = ''
        if kind == 'put':
            self.pop('Laundering desk', f'+{short_money(delta)} put on  ·  {short_money(v)}{suffix}', 5)
            self.session_pop = True
            return None
        if kind == 'took':
            self.pop('Laundering desk', f'{short_money(-delta)} taken out  ·  {short_money(v)}{suffix}', 5)
            self.session_pop = True
            return None
        if not self.session_pop:
            self.session_pop = True
            if self.desk.d.get('paused') and v > 0:
                self.pop('Laundering paused', f'{short_money(v)} on it, not laundering  ·  press Start Laundering', 5)
                return None
            self.pop('Laundering desk', f'{short_money(v)} on it{suffix}' if v > 0 else 'Empty', 4)
            return None
        return None

    def stopped(self, v, at):
        since = self.desk.d.get('paused') or at
        self.log(f'launder: desk stuck at {v:,} since {datetime.fromtimestamp(since).strftime("%H:%M:%S")}: laundering is stopped, timer held')
        self.on_change()
        self.session_pop = True
        self.pop('Laundering paused', f"{short_money(v)} on the desk and it isn't going down  ·  press Start Laundering", 6)
        return None
