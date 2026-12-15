import time
import edition as E

VIDEOS = {}
WELCOME = {
    'id': 'welcome',
    'title': 'Welcome to RUNKIT',
    'page': None,
    'what': "RUNKIT runs next to ROB RUN and reads what is on your screen and in the game's log file. It never changes the game or reads its memory.",
    'steps': [
        'Press {menu} any time for this menu, {cards} to switch hover cards on or off.',
        'Go through the steps here once. Each one ticks itself when RUNKIT sees it done.',
        'Your progress stays on Home until everything is set up.',
    ],
}
STEPS = [
    {
        'id': 'game',
        'title': 'Start ROB RUN',
        'page': 'home',
        'what': "Everything works while ROB RUN is open. Tabbed out is fine; a minimized game can't be read.",
        'steps': ['Start ROB RUN.', 'Join a server and play as normal.'],
        'waiting': "ROB RUN isn't open yet",
    },
    {
        'id': 'cards',
        'title': 'Hover a key or cargo',
        'page': 'cards',
        'what': 'Hover cards show what a key opens and what cargo is worth, right next to it in game.',
        'steps': ['Open an inventory and hover a key.', 'Or aim at cargo in a car or on a rack.'],
        'waiting': 'no key or cargo hovered yet',
    },
    {
        'id': 'grow',
        'title': 'Scan your grow tables',
        'page': 'grow',
        'what': 'Timers for every grow table, and an alert when they are ready (and a few minutes before).',
        'steps': [
            "In Grow Timers, press Scan plants, close the menu, then open each grow table in game, one after another: RUNKIT reads every bush's progress bar and adds the table.",
            'Press {menu} and Done when you have opened them all. Tables only get added while a scan is running.',
            'Second farm? Pick the Farm 2 tab and scan there too. A timer off later? Right-click the table > Scan this table.',
        ],
        'waiting': 'no grow table scanned yet',
    },
    {
        'id': 'bench',
        'title': 'Add your workbenches',
        'page': 'bench',
        'what': 'Opening timers for cargo on your workbenches, and an alert when it is open.',
        'steps': [
            'In Workbenches, add one for each bench at your base and tag its upgrades.',
            'Put cargo on a bench as usual: the game log tells RUNKIT, and the timer starts.',
            'At your base, RUNKIT also reads the time over each bench to keep it exact.',
        ],
        'waiting': 'no workbench added yet',
    },
    {
        'id': 'launder',
        'title': 'Read your laundering desk',
        'page': 'launder',
        'what': 'How long your dirty cash takes, an alert when it is done or running low, and a warning if it is paused.',
        'steps': [
            'Put dirty cash on the desk and open it: RUNKIT reads the amount.',
            'Set your Banknote Counters in Laundering > Upgrades so the speed is right.',
        ],
        'waiting': "the desk hasn't been read yet",
    },
    {
        'id': 'raid',
        'title': 'Set up the raid alarm',
        'page': 'raid',
        'what': 'A loud alarm the moment your base is raided, even while you are tabbed out.',
        'steps': [
            "Put an Alarm System in your base's Security System slot: it shows a red shield by your minimap during a raid.",
            'Stay in a server with ROB RUN open (tabbed out is fine, minimized is not).',
            'Away for long? Anti-AFK keeps you from being kicked after 30 minutes.',
        ],
        'waiting': "RUNKIT hasn't watched your minimap in a server yet",
    },
    {
        'id': 'servers',
        'title': 'Find your server',
        'page': 'states',
        'what': 'Wipe countdowns and federal raid warnings for the server you play on.',
        'steps': ['In Servers, click Find my server.', 'In game, press Esc: RUNKIT reads SERVER: from the menu.'],
        'waiting': "your server isn't known yet",
    },
    {
        'id': 'phone',
        'title': 'Get alerts on your phone',
        'page': 'raid',
        'what': 'Raids and timers as a Discord DM (or the ntfy app) while you are away from the PC.',
        'steps': ['In Raid Alarm > Phone, pick Discord DM and click Get a code.', 'In the RUNKIT Discord, type /link and the code.'],
        'waiting': 'no phone linked yet',
    },
]
DONE_PAGE = {
    'id': 'end',
    'title': "You're set",
    'page': 'home',
    'what': "That's everything. RUNKIT keeps working in the background while ROB RUN is open.",
    'steps': ['Press {menu} for this menu any time.', 'Every page has an (i) next to its name: it says what the page needs and what it reads.'],
}
STEPS = [s for s in STEPS if E.VIP or s['id'] not in E.VIP_GUIDE_STEPS]
BY_ID = {s['id']: s for s in STEPS}
PAGE_HELP = {
    'cards': ('ROB RUN open, and hover cards switched on', 'the key or cargo under your mouse, off the screen', 'a card with what a key opens or what cargo is worth'),
    'browser': (None, None, 'every key in the game: what it opens and where. Hover one in game for its card'),
    'cargo': (None, 'your own openings, from the game log', 'every cargo with its value range and opening time'),
    'grow': ('press Scan plants and open each grow table once', "the bushes' progress bars on the grow table screen", 'timers for every table on two farms, and ready alerts'),
    'bench': ('add your benches and their upgrades', 'the game log (cargo put on a bench) and the times over each bench at your base', 'opening timers and an alert when cargo is open'),
    'launder': ('open the desk in game now and then', 'the cash on the desk and its Start / Stop button', 'time left, speed, and done or running low alerts'),
    'raid': ('an Alarm System in your Security System slot, and ROB RUN open in a server', 'the red shield by your minimap', 'an alarm on screen and on your phone; Anti-AFK if you want it'),
    'states': ('Find my server (press Esc in game) once', 'SERVER: in the Esc menu, and State Selection', 'wipe countdowns and federal raid warnings'),
}


def help_html(pid):
    rows = PAGE_HELP.get(pid)
    if not rows:
        return ''
    parts = [(label, text) for label, text in zip(('Needs', 'Reads', 'Gives'), rows) if text]
    return '<qt>' + '<br>'.join(f'<b>{label}:</b> {text}' for label, text in parts) + '</qt>'


def detect(ctx):
    seen = set()
    if getattr(ctx, 'game_hwnd', None):
        seen.add('game')
    try:
        if ctx.recent_items():
            seen.add('cards')
    except Exception:
        pass
    grow = getattr(ctx, 'grow_model', None)
    try:
        if grow and any(t.get('built') for t in grow.view()):
            seen.add('grow')
    except Exception:
        pass
    bench = getattr(ctx, 'bench_model', None)
    if bench is not None and getattr(bench, 'benches', None):
        seen.add('bench')
    desk = getattr(ctx, 'desk', None)
    d = getattr(desk, 'd', None)
    if isinstance(d, dict) and (d.get('history') or (d.get('amount') or 0) > 0):
        seen.add('launder')
    raids = getattr(ctx, 'raids', None)
    last_read = getattr(raids, 'last_read', None)
    if isinstance(last_read, tuple) and len(last_read) > 1 and last_read[1] is not None:
        seen.add('raid')
    states = getattr(ctx, 'states', None)
    try:
        if states is not None and states.mine():
            seen.add('servers')
    except Exception:
        pass
    if E.VIP:
        import phone
        if phone.linked_any(ctx.cfg):
            seen.add('phone')
    return seen


def done(cfg):
    return set((cfg.get('guide_done') or {}).keys()) & set(BY_ID)


def update(ctx, now=None):
    done_map = dict(ctx.cfg.get('guide_done') or {})
    fresh = [s for s in detect(ctx) if s not in done_map]
    if fresh:
        now = now or time.time()
        for step in fresh:
            done_map[step] = now
        ctx.set('guide_done', done_map)
    return [s['id'] for s in STEPS if s['id'] in fresh]


def progress(cfg):
    done_set = done(cfg)
    nxt = next((s for s in STEPS if s['id'] not in done_set), None)
    return (len(done_set), len(STEPS), nxt)
