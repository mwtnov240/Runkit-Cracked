import time
import winapi

SCROLL_BOX = (0.03, 0.26, 0.95, 0.84)
REST = 1.0
SETTLE = 0.35
START_NOTCHES = 2
MAX_NOTCHES = 6
UP_NOTCHES = 8
STILL_DONE = 2
MAX_RUN = 150
LOST = 4.0
NOTCH_GAP = 0.03
OURS = 0.25


def in_box(pt, rect, box=SCROLL_BOX):
    A = box
    if not pt or not rect:
        return False
    B, C, F, G = rect
    D = F - B
    E = G - C
    H, I = pt
    return (
        B + A[0] * D <= H <= B + A[2] * D
        and C + A[1] * E <= I <= C + A[3] * E
    )


class ServerScroll:
    def __init__(self, cfg, log=None, pop=None, front=None, cursor=None, wheel=None, idle=None, clock=None, sleep=None, model=None):
        self.cfg = cfg
        self.log = log if log else (lambda m: None)
        self.pop = pop if pop else (lambda *args: None)
        self.front = front if front else (lambda: False)
        self.cursor = cursor if cursor else (lambda: winapi.cursor()[:2])
        self.wheel = wheel if wheel else winapi.mouse_wheel
        self.idle = idle if idle else winapi.idle_seconds
        self.clock = clock if clock else time.time
        self.sleep = sleep if sleep else time.sleep
        self.model = model
        self.run = None
        self.done = set()
        self.settle_until = 0.0
        self.last_send = None
        self.runs = 0
        self.why = None
        self.why_at = 0.0
        self.hinted = False

    def on(self):
        return bool(self.cfg.get('states_autoscroll', False))

    def active(self):
        return self.run is not None

    def closed(self):
        if self.run:
            self.stop('the list closed', quiet=True)
        self.done.clear()
        self.hinted = False
        self.why = None

    def tick(self):
        if self.run and self.clock() - self.run['read_at'] > LOST:
            self.stop('lost the list', quiet=True)

    def on_read(self, res, at, rect):
        J = 'big_told'
        E = rect
        K = (res or {}).get('rows') or []
        C = [row['id'] for row in K]
        D = (res or {}).get('tab')
        if not self.on():
            if self.run:
                self.stop('switched off', quiet=True)
            return
        if self.run is None:
            if C and D and D not in self.done:
                reason = self.blocked(E)
                if reason is None:
                    self.start(D, C, E)
                    return
                self.waiting(reason, E)
            return
        A = self.run
        A['read_at'] = self.clock()
        if D != A['tab']:
            return self.stop('the tab changed', quiet=True)
        if not C:
            return
        F = A['prev']
        A['prev'] = C
        A['seen'].update(C)
        if A['back']:
            A['back'] = False
            return self.step(-A['notches'])
        if A['phase'] == 'up':
            if C[0] == F[0]:
                A['phase'] = 'down'
                self.log(f'scroll: at the top of {D}, going down {A["notches"]} click(s) a step')
                return self.step(-A['notches'])
            return self.step(UP_NOTCHES)
        G = len(set(C) & set(F))
        if set(C) == set(F):
            A['still'] += 1
            if A['still'] >= STILL_DONE:
                return self.finish()
            return self.step(-A['notches'])
        A['still'] = 0
        A['moved'] += 1
        if G == 0 and A['notches'] == 1 and not A.get(J):
            A[J] = True
            self.log('scroll: one wheel click moves more than a screen of rows, some rows will be missed')
        if G == 0 and A['notches'] > 1:
            A['skips'] += 1
            H = A['notches']
            A['notches'] = max(1, H - 1)
            A['back'] = True
            self.log(f'scroll: skipped rows at {H} click(s), going back and using {A["notches"]}')
            return self.step(H)
        if G >= len(C) - 2 and A['notches'] < MAX_NOTCHES:
            A['notches'] += 1
        return self.step(-A['notches'])

    def blocked(self, rect):
        if not self.front():
            return 'ROB RUN is not in front'
        B = tuple(self.cursor())
        if not in_box(B, rect):
            return f'mouse not over the list (at {B[0]},{B[1]})'
        C = self.idle()
        if C < REST:
            return f'mouse or keys used {C:.1f} s ago'
        return None

    def ready(self, rect):
        return self.blocked(rect) is None

    def waiting(self, why, rect):
        E = self.clock()
        B = why.split(' (')[0]
        if B != self.why or E - self.why_at > 10:
            self.why = B
            self.why_at = E
            F = ''
            if rect:
                C, D, I, J = rect
                G = I - C
                H = J - D
                F = (
                    f', list area x {int(C + SCROLL_BOX[0] * G)}-{int(C + SCROLL_BOX[2] * G)}'
                    f' y {int(D + SCROLL_BOX[1] * H)}-{int(D + SCROLL_BOX[3] * H)}'
                )
            self.log(f'scroll: waiting: {why}{F}')
        if B == 'mouse not over the list':
            if not self.hinted:
                self.hinted = True
                self.pop(
                    'Auto-scroll is ready',
                    'Rest your mouse over the server list (the rows) for a second and RUNKIT scrolls it for you',
                    6,
                )
        return None

    def start(self, tab, ids, rect):
        B = self.clock()
        self.runs += 1
        self.run = {
            'tab': tab,
            'phase': 'up',
            'notches': START_NOTCHES,
            'prev': ids,
            'seen': set(ids),
            'still': 0,
            'moved': 0,
            'skips': 0,
            'back': False,
            'start': B,
            'read_at': B,
            'cur': tuple(self.cursor()),
            'rect': rect,
            'named0': self.named(),
            'clicks': 0,
        }
        self.last_send = B
        self.log(f'scroll: start on {tab} (mouse resting over the list)')
        self.pop('Scrolling the server list', 'Move the mouse to stop', 3)
        self.step(UP_NOTCHES)

    def yours(self):
        B = self.run
        if tuple(self.cursor()) != B['cur']:
            return 'you moved the mouse'
        C = self.clock() - self.idle()
        if C > self.last_send + OURS:
            return 'you pressed something'
        return None

    def step(self, notches):
        C = notches
        B = self.run
        if B is None:
            return None
        if self.clock() - B['start'] > MAX_RUN:
            return self.stop('it took too long')
        E = 1 if C > 0 else -1
        for F in range(abs(C)):
            D = self.yours()
            if D:
                return self.stop(D)
            if not self.front():
                return self.stop('ROB RUN left the front')
            if not in_box(self.cursor(), B['rect']):
                return self.stop('the mouse is off the list')
            self.wheel(E)
            self.last_send = self.clock()
            B['clicks'] += 1
            self.sleep(NOTCH_GAP)
        self.settle_until = self.clock() + SETTLE
        return None

    def named(self):
        if self.model is None:
            return 0
        return sum(1 for state in self.model.d['states'].values() if state.get('name'))

    def finish(self):
        A = self.run
        self.done.add(A['tab'])
        E = self.clock() - A['start']
        C = max(0, self.named() - A['named0'])
        if A['moved'] == 0 and len(A['seen']) <= 9:
            self.log(f'scroll: the list never moved on {A["tab"]} ({A["clicks"]} clicks): the wheel isn\'t reaching it, or the list is that short')
            self.pop(
                'Auto-scroll',
                "The list didn't move. If it has more servers, scroll it yourself: RUNKIT reads while you scroll.",
                6,
            )
        else:
            D = next((x for x in ('Fresh Fish', 'Seasoned') if x not in self.done), None)
            self.log(f'scroll: done {A["tab"]} in {E:.0f} s: {len(A["seen"])} servers, {C} new names, {A["clicks"]} clicks, {A["notches"]} per step, {A["skips"]} skip(s)')
            self.pop(
                f'Server list read: {A["tab"]}',
                f'{len(A["seen"])} servers, {C} new name' + ('s' if C != 1 else '') + (f'. Open {D} and RUNKIT scrolls that too' if D else ''),
                6,
            )
        self.run = None

    def stop(self, why, quiet=False):
        C = why
        B = self.run
        if not B:
            return None
        self.run = None
        self.log(f'scroll: stopped on {B["tab"]} ({C}) after {self.clock() - B["start"]:.0f} s, {len(B["seen"])} servers seen')
        if not quiet:
            self.pop('Auto-scroll stopped', C[0].upper() + C[1:], 3)
        if C in ('you moved the mouse', 'you pressed something', 'the mouse is off the list'):
            self.done.add(B['tab'])
        return None
