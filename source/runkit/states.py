import json
import os
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import safejson

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, 'states_state.json')
SNAPS = os.path.join(HERE, 'samples', 'states')
RAID = 604800
SLACK = 3.0
EXACT = 90
RESET = 7200
RESET_MAX_AGE = 86400
RESET_CONFIRM = 2.0
RESET_TRUST = 1800
SLOTS = {'EU': (17, 0), 'US': (1, 0)}
REGION_NAMES = {'EU': 'Europe', 'US': 'US East'}
FEED_URL = 'https://runkit-bot-production.up.railway.app/v1/servers'
FEED_SITE = 'https://metaforge.app/rob-run/servers'
FEED_NAME = 'metaforge.app'
FEED_REGIONS = {'eu': 'EU-0', 'na': 'US-0'}
FEED_STALE = 2400
TRACKER_URL = 'https://robruntracker.com/serveurs.json'
TRACKER_SITE = 'https://robruntracker.com'
TYPE_NAMES = {'first-timers': 'Fresh Fish', 'veterans': 'Seasoned'}
POP_ORDER = {'Low': 1, 'Medium': 2, 'Large': 3, 'High': 3, 'Full': 4}
NEW_AGE = 14400


def region_of(sid):
    return sid.split('-')[0] if sid else ''


def fmt_age(s):
    s = max(0, int(s))
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m = s // 60
    if d:
        return f'{d}d {h}h' if h else f'{d}d'
    if h:
        return f'{h}h {m}m' if m else f'{h}h'
    return f'{m}m'


def fmt_left(s):
    s = max(0, int(s))
    if s >= 86400:
        d, r = divmod(s, 86400)
        return f'{d}d {r // 3600}h'
    h, r = divmod(s, 3600)
    return f'{h}:{r // 60:02d}:{r % 60:02d}'


def fmt_clock_long(s):
    s = max(0, int(s))
    d, r = divmod(s, 86400)
    h, r = divmod(r, 3600)
    return (f'{d}d ' if d else '') + f'{h}:{r // 60:02d}:{r % 60:02d}'


def fmt_err(err):
    if err is None:
        return '?'
    if err <= EXACT / 2:
        return 'exact'
    m = err / 60
    if m < 90:
        return f'±{round(m)} min'
    return f'±{m / 60:.1f} h'


def when(t, now=None):
    if not now:
        now = time.time()
    a = time.localtime(t)
    b = time.localtime(now)
    c = time.strftime('%I:%M %p', a).lstrip('0')
    if a.tm_yday == b.tm_yday and a.tm_year == b.tm_year:
        return c
    if 0 < t - now < 518400:
        return time.strftime('%a ', a) + c
    return time.strftime('%b %d ', a).replace(' 0', ' ') + c


def ago(t, now=None):
    now = now or time.time()
    d = now - t
    if d < 90:
        return 'now'
    if d < 3600:
        return f'{int(d // 60)} min ago'
    if d < 86400:
        return f'{int(d // 3600)} h ago'
    return f'{int(d // 86400)} d ago'


class States:
    def __init__(self, path=FILE):
        self.path = path
        self.d = safejson.read(path)
        if not isinstance(self.d, dict):
            self.d = {}
        d = self.d
        d.setdefault('states', {})
        d.setdefault('mine', None)
        d.setdefault('mine_how', None)
        d.setdefault('tabs', [])
        d.setdefault('slots', {k: list(v) for k, v in SLOTS.items()})
        d.setdefault('last_read', None)
        d.setdefault('fired', [])
        d.pop('type_names', None)
        d.setdefault('tracker', {})

    def save(self):
        try:
            safejson.write(self.path, self.d)
        except OSError:
            pass

    def seen(self, row, tab, now):
        open_key = 'open'
        prec_key = 'prec'
        cand_key = 'reset_cand'
        c = now
        b = row
        sid = b['id']
        a = self.d['states'].get(sid)
        if a is None:
            a = {
                'pops': [],
                'conflicts': 0,
                'hi': None,
                'lo': None,
                'aged': 0,
                'reads': 0,
                'first': c,
                'region': region_of(sid),
                'id': sid,
            }
            self.d['states'][sid] = a
        if b.get('name'):
            d = a.setdefault('names', {})
            d[b['name']] = d.get(b['name'], 0) + 1
            if len(d) > 6:
                for p in sorted(d, key=d.get)[:len(d) - 6]:
                    d.pop(p)
            a['name'] = a.get('fname') or max(d, key=lambda k: (d[k], k == b['name']))
        if b.get('pop'):
            if not a['pops'] or a['pops'][-1][1] != b['pop']:
                a['pops'] = (a['pops'] + [[round(c), b['pop']]])[-40:]
            a['pop'] = b['pop']
            a['pop_at'] = c
        a['rec'] = bool(b.get('rec'))
        if tab:
            a['tab'] = tab
        a['seen'] = c
        a['reads'] = a['reads'] + 1
        if b.get('life') is not None and a.get('src') == 'tracker' and a.get('lo') is not None:
            h = c - b['life']
            if h - b[prec_key] - SLACK > a['lo'] + RESET and b['life'] < RESET_MAX_AGE:
                e = a.get(cand_key)
                if e and c - e['at'] >= RESET_CONFIRM and abs(e['lo'] - h) <= b[prec_key] + 2 * SLACK:
                    a.pop(cand_key, None)
                    a['reset'] = {'was': a['lo'], 'at': c}
                    a['src'] = 'screen'
                    a['lo'] = None
                    a['hi'] = None
                    a['aged'] = 0
                elif not e or c - e['at'] > 600 or abs(e['lo'] - h) > b[prec_key] + 2 * SLACK:
                    a[cand_key] = {'lo': h, 'at': c}
            else:
                if a.get(cand_key):
                    a.pop(cand_key, None)
        if b.get('life') is not None and a.get('src') != 'tracker':
            a['aged'] += 1
            j = c - b['life'] - b[prec_key] - SLACK
            k = c - b['life'] + SLACK
            if a['lo'] is None:
                a['lo'], a['hi'] = j, k
                return a
            o = min(k, a['hi'])
            n = max(j, a['lo'])
            if n <= o:
                a['lo'], a['hi'] = n, o
                return a
            a['conflicts'] += 1
            a['lo'], a['hi'] = j, k
            return a
        return a

    def read(self, res, now):
        d = self.d['tabs']
        for tab in res.get('tabs') or []:
            if not tab:
                continue
            if tab not in d:
                d.append(tab)
        out = [self.seen(row, res.get('tab'), now) for row in res.get('rows') or []]
        self.d['last_read'] = max(now, self.d.get('last_read') or 0)
        return out

    def ingest_feed(self, data, now):
        maintenance_key = 'maintenance'
        fetched = data
        ts = now
        states = []
        regions = set()
        updated = {}
        for key, region_data in (fetched.get('regions') or {}).items():
            region = FEED_REGIONS.get(key)
            if not region or not isinstance(region_data, dict):
                continue
            regions.add(region_of(region))
            try:
                when_ts = float(region_data.get('fetched') or fetched.get('at') or ts)
            except (TypeError, ValueError):
                when_ts = ts
            updated[region_of(region)] = when_ts
            try:
                for srv in region_data.get('servers') or []:
                    try:
                        sid = f'{region} {int(srv["id"])}'
                        opened = float(srv['start'])
                        if srv.get('type') not in TYPE_NAMES:
                            continue
                        states.append({
                            'sid': sid,
                            'type': srv['type'],
                            'opened': opened,
                            'at': when_ts,
                            'name': srv.get('name') if isinstance(srv.get('name'), str) else '',
                            'level': srv.get('level') if srv.get('level') in POP_ORDER else None,
                        })
                    except (KeyError, TypeError, ValueError):
                        continue
                nxt = datetime.fromtimestamp(float(region_data['next']), timezone.utc)
                self.d['slots'][region_of(region)] = [nxt.hour, nxt.minute]
            except (KeyError, TypeError, ValueError, OverflowError, OSError):
                continue
        if not regions:
            return 0
        count = self._ingest_list(states, regions, ts)
        maint = fetched.get(maintenance_key) or {}
        self.d['tracker'] = {
            'at': ts,
            'updated': updated,
            'capacity': 15000,
            'ok': True,
            'count': count,
            'source': FEED_NAME,
            'maintenance': bool(maint.get('active')),
        }
        return count

    def ingest_tracker(self, data, now):
        source = data
        items = []
        regions = set()
        for key, region_data in (source.get('regions') or {}).items():
            try:
                region = key.upper()
                regions.add(region_of(region))
                vets = region_data.get('veterans') or {}
                for kind, rows in (
                    ('first-timers', region_data.get('servers') or []),
                    ('veterans', vets.get('servers') or []),
                ):
                    for row in rows:
                        try:
                            items.append({
                                'sid': f'{region} {int(row["id"])}',
                                'type': kind,
                                'opened': float(row['opened']),
                            })
                        except (KeyError, TypeError, ValueError):
                            continue
            except (TypeError, ValueError):
                continue
        count = self._ingest_list(items, regions, now)
        updated = {}
        for key, region_data in (source.get('regions') or {}).items():
            try:
                updated[region_of(key.upper())] = float(region_data.get('updated'))
            except (TypeError, ValueError):
                continue
        self.d['tracker'] = {
            'at': now,
            'updated': updated,
            'capacity': source.get('capacity') or 15000,
            'ok': bool((source.get('collector') or {}).get('ok', True)),
            'count': count,
        }
        return count

    def _ingest_list(self, items, regions, now):
        f = now
        states = self.d['states']
        seen = set()
        for item in items:
            sid = item['sid']
            opened = item['opened']
            kind = item['type']
            a = states.get(sid)
            reset = (a or {}).get('reset')
            if reset and a.get('lo') is not None:
                if opened < a['lo'] - RESET and f - reset['at'] < RESET_TRUST:
                    seen.add(sid)
                    continue
                a.pop('reset', None)
                if opened < a['lo'] - RESET:
                    a['src'] = 'tracker'
                    a['lo'] = opened
                    a['hi'] = opened
            if a is not None:
                if (
                    (a.get('closed') or a.get('src') == 'tracker')
                    and a.get('lo') is not None
                    and abs(a['lo'] - opened) > 7200
                ):
                    states.pop(sid)
                    a = None
            if a is None:
                a = {
                    'id': sid,
                    'region': region_of(sid),
                    'first': f,
                    'reads': 0,
                    'aged': 0,
                    'lo': None,
                    'hi': None,
                    'conflicts': 0,
                    'pops': [],
                }
                states[sid] = a
            a.update(src='tracker', type=kind, lo=opened, hi=opened, tracked=f)
            a.pop('pop_n', None)
            a.pop('n', None)
            if item.get('name'):
                a['name'] = item['name']
                a['fname'] = item['name']
            level = item.get('level')
            at = item.get('at') or f
            if level:
                if at >= (a.get('pop_at') or 0):
                    if not a['pops'] or a['pops'][-1][1] != level:
                        a['pops'] = (a['pops'] + [[round(at), level]])[-40:]
                    a['pop'] = level
                    a['pop_at'] = at
            seen.add(sid)
        stale = [
            sid for sid, st in states.items()
            if st.get('src') == 'tracker'
            and sid not in seen
            and st['region'] in regions
            and sid != self.d['mine']
        ]
        for sid in stale:
            if states[sid].get('reads'):
                states[sid]['src'] = 'screen'
                states[sid]['closed'] = f
            else:
                states.pop(sid)
        return len(seen)

    def names_known(self, region=None):
        rows = [
            s for s in self.d['states'].values()
            if region is None or s['region'] == region
        ]
        return sum(1 for s in rows if s.get('name')), len(rows)

    def pops_known(self, region=None, now=None, fresh=None):
        now = now or time.time()
        region_ = region
        fresh_ = fresh
        return sum(
            1 for s in self.d['states'].values()
            if (region_ is None or s['region'] == region_)
            and s.get('pop')
            and (
                fresh_ is None
                or now - (s.get('pop_at') or s.get('seen') or 0) <= fresh_
            )
        )

    def tab_of(self, s):
        kind = s.get('type')
        if kind:
            return TYPE_NAMES.get(kind, kind)
        return s.get('tab')

    def tab_names(self, region=None):
        out = []
        region_ = region
        kinds = {
            s.get('type') for s in self.d['states'].values()
            if region_ is None or s['region'] == region_
        }
        for kind in ('first-timers', 'veterans'):
            if kind in kinds:
                out.append(TYPE_NAMES[kind])
        for tab in self.d['tabs']:
            if tab in out:
                continue
            if any(
                s.get('tab') == tab
                and not s.get('type')
                and (region_ is None or s['region'] == region_)
                for s in self.d['states'].values()
            ):
                out.append(tab)
        return out

    def regions(self):
        return sorted(
            {s['region'] for s in self.d['states'].values()},
            key=lambda r: (r != 'US', r),
        )

    @staticmethod
    def window(s):
        if s.get('lo') is None:
            return None
        return s['lo'], s['hi']

    def opened(self, s):
        w = self.window(s)
        if not w:
            return None, None
        return (w[0] + w[1]) / 2, (w[1] - w[0]) / 2

    def raid_at(self, s):
        mid, err = self.opened(s)
        if mid is not None:
            return mid + RAID, err
        return None, None

    def slot_hint(self, s):
        w = self.window(s)
        if not w or w[1] - w[0] <= EXACT:
            return None
        slot = self.d['slots'].get(s.get('region'))
        if not slot:
            return None
        base = datetime.fromtimestamp(w[0], timezone.utc).replace(
            hour=slot[0], minute=slot[1], second=0, microsecond=0
        )
        for day in (-1, 0, 1):
            ts = (base + timedelta(days=day)).timestamp()
            if w[0] - 60 <= ts <= w[1] + 60:
                return ts
        return None

    def next_slot(self, region, now=None):
        now = now or time.time()
        slot = self.d['slots'].get(region)
        if not slot:
            return None
        ts = datetime.fromtimestamp(now, timezone.utc).replace(
            hour=slot[0], minute=slot[1], second=0, microsecond=0
        ).timestamp()
        while ts <= now:
            ts += 86400
        return ts

    def region(self):
        s = self.d['states'].get(self.d['mine'] or '')
        if s:
            return s['region']
        counts = {}
        for s in self.d['states'].values():
            counts[s['region']] = counts.get(s['region'], 0) + 1
        if counts:
            return max(counts, key=counts.get)
        return 'US'

    def mine(self):
        return self.d['states'].get(self.d['mine'] or '')

    def set_mine(self, sid, how='hand'):
        self.d['mine'] = sid
        self.d['mine_how'] = how
        self.save()

    def forget(self, sid):
        self.d['states'].pop(sid, None)
        if self.d['mine'] == sid:
            self.d['mine'] = None
        self.save()

    def prune(self, now=None):
        now = now or time.time()
        dead = []
        for sid, st in self.d['states'].items():
            w = self.window(st)
            if w and w[1] + RAID < now - 43200:
                dead.append(sid)
                continue
            if w:
                continue
            if now - st.get('seen', now) > 691200:
                dead.append(sid)
        for sid in dead:
            self.d['states'].pop(sid)
            if self.d['mine'] == sid:
                self.d['mine'] = None
        return dead

    def rows(self, tab=None, now=None, region=None, query=''):
        region_ = region
        raid_key = 'raid'
        now = now or time.time()
        q = (query or '').strip().lower()
        out = []
        for a in self.d['states'].values():
            if region_ and a['region'] != region_:
                continue
            kind = self.tab_of(a)
            if tab and kind != tab:
                continue
            if q and q not in a['id'].lower() and q not in (a.get('name') or '').lower():
                continue
            opened, err = self.opened(a)
            pop_at = a.get('pop_at') or a.get('seen')
            row = {
                'id': a['id'],
                'name': a.get('name') or '',
                'pop': a.get('pop'),
                'pops': a.get('pops') or [],
                'pop_at': pop_at if a.get('pop') else None,
                'tab': kind,
                'rec': a.get('rec'),
                'seen': a.get('seen'),
                'opened': opened,
                'err': err,
                'age': (now - opened) if opened is not None else None,
                raid_key: (opened + RAID) if opened is not None else None,
                'left': (opened + RAID - now) if opened is not None else None,
                'hint': self.slot_hint(a),
                'mine': a['id'] == self.d['mine'],
                'region': a['region'],
                'src': a.get('src') or 'screen',
                'new': opened is not None and now - opened < NEW_AGE,
                'full': a.get('pop') == 'Full' and now - (pop_at or 0) < 3600,
            }
            out.append(row)
        out.sort(key=lambda r: (r[raid_key] is None, r[raid_key] or 0, r['id']))
        return out


class StatesAlerts:
    def check(self, model, cfg, now=None):
        soon_key = 'soon'
        cfg_ = cfg
        now = now or time.time()
        model_ = model
        fired = []
        log = model_.d['fired']
        mine = model_.mine()
        if mine and model_.window(mine):
            raid = mine['lo'] + RAID
            _, err = model_.opened(mine)
            left = raid - now
            name = f'{mine["id"]}' + (f' ({mine["name"]})' if mine.get('name') else '')
            for key, window, enabled, label in (
                ('hour', 3600, cfg_.get('states_alert_hour', True), 'about 1 hour'),
                ('ten', 600, cfg_.get('states_alert_ten', True), '10 minutes'),
            ):
                eid = f'{key}:{mine["id"]}:{round(mine["lo"] / 600)}'
                if not enabled:
                    continue
                if 0 < left <= window:
                    if eid not in log:
                        log.append(eid)
                        extra = '' if err <= EXACT / 2 else f'  ·  {fmt_err(err)}'
                        fired.append((
                            soon_key,
                            'Federal Raid soon',
                            f'{name} gets raided in {label}{extra}',
                        ))
        if cfg_.get('states_alert_new', False):
            region = model_.region()
            nxt = model_.next_slot(region, now)
            eid = f'new:{region}:{round(nxt or 0)}'
            if nxt and 0 < nxt - now <= 600:
                if eid not in log:
                    log.append(eid)
                    fired.append((
                        soon_key,
                        'New servers opening',
                        f'A Fresh Fish and a Seasoned {REGION_NAMES.get(region, region)} server open at {when(nxt, now)}',
                    ))
        if fired:
            model_.d['fired'] = log[-50:]
            model_.save()
        return fired


class StatesWatch:
    FULL_EVERY = 5.0
    CAM_EVERY = 3.0
    CAM_MAX = 150
    CAM_RAID = 1800
    USUAL_NET = {
        'InBattle',
        'InRealmNotInBattle',
        'JoinSettlement',
        'ConnectToRegion',
        'SendingConnectRegionMessage',
        'WaitRegionUserData',
        'WaitStartMainMenuInput',
        'WaitUserData',
    }

    def __init__(self, model, cfg, log=None, on_change=None):
        self.model = model
        self.cfg = cfg
        self.log = log or (lambda m: None)
        self.on_change = on_change or (lambda: None)
        self.results = queue.Queue()
        self.busy = False
        self.role = None
        self.net = None
        self.up = False
        self.up_seen = 0.0
        self.last_try = 0.0
        self.picked = None
        self.selected = None
        self.menu_at = 0.0
        self.armed_until = 0.0
        self.menu_cand = None
        self.on_mine = lambda sid, how, armed: None
        self.reads = 0
        self.full_at = 0.0
        self.saved = self.count()
        self._ok = None
        self.cam_until = 0.0
        self.cam_why = ''
        self.cam_last = 0.0
        self.cam_raid = None
        self.cam_start = None
        self.scroll = None
        self.rect = None

    @staticmethod
    def cam_dir():
        return os.path.join(SNAPS, 'cam')

    def cam_count(self):
        try:
            return len([
                s for s in os.listdir(self.cam_dir())
                if s.endswith('.jpg')
            ])
        except OSError:
            return 0

    def mine_raid(self):
        key = 'mine_raid'
        mine = self.model.mine()
        raid = self.model.raid_at(mine)[0] if mine else None
        if raid and self.model.d.get(key) != raid:
            self.model.d[key] = raid
            self.model.save()
        return raid or self.model.d.get(key)

    def camera(self, secs, why):
        if not self.cfg.get('states_snaps', True):
            return None
        if self.cam_count() >= self.CAM_MAX:
            return None
        until = time.time() + secs
        if until > self.cam_until:
            self.cam_until = until
            self.cam_why = why
            self.log(
                f'states: wipe camera on for {secs // 60} min ({why}): '
                f'a picture of the game every {self.CAM_EVERY:.0f} s, '
                f'for fitting the State Selection reader'
            )
            return None
        return None

    def picture(self, rect, at):
        import statesread
        from PIL import Image

        if self.cam_count() >= self.CAM_MAX:
            self.cam_until = 0.0
            return None
        img = statesread.grab(rect, (0.0, 0.0, 1.0, 1.0))
        img = img.resize(
            (max(1, img.width // 2), max(1, img.height // 2)),
            Image.LANCZOS,
        )
        os.makedirs(self.cam_dir(), exist_ok=True)
        why = re.sub('[^a-z0-9]+', '-', self.cam_why.lower()).strip('-')[:30]
        img.save(
            os.path.join(
                self.cam_dir(),
                datetime.fromtimestamp(at).strftime('%m%d_%H%M%S')
                + f'_{int(at * 1000) % 1000:03d}_{why}.jpg',
            ),
            quality=85,
        )
        return None

    @staticmethod
    def count():
        try:
            return len([s for s in os.listdir(SNAPS) if s.endswith('.jpg')])
        except OSError:
            return 0

    def reading(self):
        if not self.cfg.get('states_read', True):
            return False
        if self._ok is None:
            try:
                import statesread
                self._ok = statesread.available()
            except Exception as c:
                self.log(f'states: reader off ({c})')
                self._ok = False
        return self._ok

    def on_event(self, ev):
        role_key = 'role'
        step_key = 'step'
        b = ev
        kind = b['kind']
        if kind == role_key:
            self.role = b[role_key]
            return None
        if kind == 'net':
            self.net = b[step_key]
            if self.fresh(b):
                if b[step_key] not in self.USUAL_NET:
                    self.camera(240, f'new game step {b[step_key]}')
                elif b[step_key] == 'WaitStartMainMenuInput':
                    c = self.mine_raid()
                    if c and c < time.time() < c + 864000 and self.cam_start != c:
                        self.cam_start = c
                        self.camera(300, 'first start after your state was raided')
            picked = self.picked
            if picked and time.time() - picked[1] < 120:
                if b[step_key] in ('InRealmNotInBattle', 'JoinSettlement', 'InBattle'):
                    self.picked = None
                    if self.model.d['mine'] != picked[0]:
                        self.model.set_mine(picked[0], 'auto')
                        self.log(f'states: you joined {picked[0]} (picked in State Selection)')
                        self.on_change()
                        return None
                    return None
                return None
            return None
        return None

    @staticmethod
    def fresh(ev, secs=60):
        try:
            ts = datetime.strptime(ev['step'][:19], '%Y-%m-%d %H:%M:%S').timestamp()
            return time.time() - ts < secs
        except (KeyError, TypeError, ValueError):
            return True

    def arm(self, secs=60):
        if secs:
            self.armed_until = time.time() + secs
            return None
        self.armed_until = 0.0
        return None

    def armed(self):
        return time.time() < self.armed_until

    def tick(self, game_fg, rect):
        h = game_fg
        f = rect
        self.drain()
        c = self.scroll
        if c:
            c.tick()
        e = self.armed()
        if self.busy or not f or not (h or e) or not self.reading():
            return None
        b = time.time()
        if c and b < c.settle_until:
            return None
        self.rect = f
        if c and c.active():
            interval = 0.2
        elif e:
            interval = 0.7
        elif self.up:
            interval = 1.0
        else:
            interval = 2.0
        if b - self.last_try < interval:
            return None
        self.last_try = b
        self.busy = True
        known = frozenset(
            sid for sid, st in self.model.d['states'].items()
            if st.get('src') == 'tracker'
        )
        if b - self.full_at >= self.FULL_EVERY:
            self.full_at = b
            known = frozenset()
        menu = bool(
            self.cfg.get('states_menu', True)
            and (e or b - self.menu_at > 20)
        )
        raid = self.mine_raid()
        if raid and raid <= b < raid + self.CAM_RAID:
            if self.cam_raid != raid:
                self.cam_raid = raid
                self.camera(int(raid + self.CAM_RAID - b), 'your state is being raided')
        cam = bool(
            h
            and b < self.cam_until
            and b - self.cam_last >= self.CAM_EVERY
        )
        if cam:
            self.cam_last = b
        if menu:
            mine = self.model.mine()
            menu = (
                frozenset(self.model.d['states']),
                mine['region'] if mine else self.model.region(),
                e,
            )
        threading.Thread(
            target=self._work,
            args=(f, known, menu, cam),
            daemon=True,
        ).start()
        return None

    def _work(self, rect, known=frozenset(), menu=False, cam=False):
        f = menu
        c = rect
        try:
            try:
                import statesread
                at = time.time()
                if cam:
                    self.picture(c, at)
            except Exception as h:
                self.log(f'states: wipe camera error {h}')
            try:
                if f:
                    if isinstance(f, tuple):
                        ids, prefer, force = f
                    else:
                        ids, prefer, force = frozenset(), None, False
                    sid, err = statesread.menu_read(c, ids, prefer, force)
                    if sid:
                        self.results.put((at, 'menu', (sid, err), None))
                        return None
                    title = statesread.title_on(c)
                    if not title:
                        self.results.put((at, 'closed', None, None))
                        return None
                    res, img = statesread.read(c, known)
                    if res and title.get('tab'):
                        res['tab'] = title['tab']
                        res['tabs'] = [title['tab']]
                    self.results.put((
                        at,
                        'list' if res else 'unread',
                        res,
                        img,
                    ))
            except Exception as h:
                self.log(f'states: read error {h}')
            return None
        finally:
            self.busy = False

    def drain(self):
        while not self.results.empty():
            b, c, d, e = self.results.get()
            if c == 'menu':
                self.got_menu(d, b)
            elif c == 'closed':
                if self.up and b - self.up_seen > 3:
                    self.up = False
                    if self.scroll:
                        self.scroll.closed()
                    if self.selected:
                        self.picked = (self.selected, b)
            else:
                self.up = True
                self.up_seen = b
                if c == 'list':
                    self.got(d, b, e)
                else:
                    self.snap(e, b, 'noheader')
        return None

    def got_menu(self, res, at):
        d = res if isinstance(res, tuple) else (res, 'full')
        sid, kind = d
        if kind == 'number':
            e = self.menu_cand
            if not (e and e[0] == sid and at - e[1] <= 60):
                self.menu_cand = (sid, at)
                self.menu_at = at - 18
                return None
        self.menu_cand = None
        self.menu_at = at
        armed = self.armed()
        self.armed_until = 0.0
        model = self.model
        changed = model.d['mine'] != sid or model.d.get('mine_how') != 'menu'
        if changed:
            model.set_mine(sid, 'menu')
            known = sid in model.d['states']
            self.log(
                f'states: your state is {sid} (read from the game menu)'
                + ('' if known else ', not in the list yet')
            )
            self.on_change()
        if changed or armed:
            self.on_mine(sid, 'menu', armed)
            return None
        return None

    def got(self, res, at, img):
        rows = res.get('rows') or []
        self.selected = res.get('selected') or self.selected
        self.model.read(res, at)
        for row in rows:
            st = self.model.d['states'].get(row['id']) or {}
            reset = st.get('reset')
            if not reset:
                continue
            if reset['at'] == at:
                self.log(
                    f'states: {row["id"]} was reset: the game shows it '
                    f'{fmt_age(row["life"])} old, the list said it opened '
                    f'{when(reset["was"], at)}'
                )
        self.model.prune(at)
        self.model.save()
        self.reads += 1
        with_age = sum(1 for row in rows if row.get('life') is not None)
        if self.reads <= 3 or self.reads % 20 == 0:
            self.log(
                f'states: read {len(rows)} states ({with_age} with an age) '
                f'on tab {res.get("tab") or "?"}'
                + (f', picked {res["selected"]}' if res.get('selected') else '')
            )
        if not rows or with_age < len(rows) or self.reads <= 2:
            self.snap(img, at, 'list' if rows else 'norows')
        if self.scroll:
            try:
                self.scroll.on_read(res, at, self.rect)
            except Exception as j:
                self.log(f'scroll: error {j}')
                self.scroll.run = None
        self.on_change()
        return None

    def snap(self, img, at, why):
        if img is None or self.saved >= 40 or not self.cfg.get('states_snaps', True):
            return None
        if at - getattr(self, 'last_snap', 0) < 20:
            return None
        self.last_snap = at
        try:
            os.makedirs(SNAPS, exist_ok=True)
            img.save(
                os.path.join(
                    SNAPS,
                    datetime.now().strftime('%m%d_%H%M%S') + f'_{why}.jpg',
                ),
                quality=92,
            )
            self.saved += 1
        except Exception:
            pass
        return None


class TrackerFeed:
    EVERY = 120
    RETRY = 300
    SAME = 'same'

    def __init__(self, model, cfg, log=None, on_change=None, url=FEED_URL):
        self.model = model
        self.cfg = cfg
        self.log = log or (lambda m: None)
        self.on_change = on_change or (lambda: None)
        self.url = url
        self.results = queue.Queue()
        self.busy = False
        self.last_try = 0.0
        self.last_ok = 0.0
        self.fails = 0
        self.started = False
        self.etag = None

    def on(self):
        return self.cfg.get('states_online', True)

    def tick(self, page_open):
        self.drain()
        if not self.on() or self.busy:
            return None
        now = time.time()
        if self.started:
            if page_open and now - self.last_ok < self.EVERY:
                return None
            if now - self.last_try < (self.RETRY if self.fails else self.EVERY):
                return None
        self.started = True
        self.last_try = now
        self.busy = True
        threading.Thread(target=self._fetch, daemon=True).start()
        return None

    def _fetch(self):
        try:
            headers = {
                'User-Agent': 'RUNKIT (+https://runkit.cc)',
                'Accept': 'application/json',
            }
            if self.etag:
                headers['If-None-Match'] = self.etag
            req = urllib.request.Request(self.url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    data = json.loads(resp.read().decode('utf-8'))
                    etag = resp.headers.get('ETag')
            except urllib.error.HTTPError as err:
                if err.code != 304:
                    raise
                data, etag = self.SAME, self.etag
            self.results.put((time.time(), data, None, etag))
        except Exception as err:
            self.results.put((time.time(), None, str(err), None))
        finally:
            self.busy = False
        return None

    def drain(self):
        while not self.results.empty():
            c, b, e, f = self.results.get()
            if b == self.SAME:
                self.fails = 0
                self.last_ok = c
                continue
            if not e and isinstance(b, dict) and isinstance(b.get('regions'), dict):
                if b.get('source') == FEED_NAME:
                    count = self.model.ingest_feed(b, c)
                else:
                    count = self.model.ingest_tracker(b, c)
                if not count:
                    self.fails += 1
                    self.log('states: the server list came back empty')
                    continue
                self.etag = f
                self.model.prune(c)
                self.model.save()
                if not self.last_ok or self.fails:
                    self.log(
                        f'states: full server list from '
                        f'{b.get("source") or "robruntracker.com"}, '
                        f'{count} states'
                    )
                self.fails = 0
                self.last_ok = c
                self.on_change()
            else:
                self.fails += 1
                if self.fails in (1, 5) or self.fails % 30 == 0:
                    self.log(
                        f'states: could not get the server list '
                        f'({e if e else "bad data"})'
                    )
        return None
