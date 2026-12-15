import json
import os
import re
import time
import safejson

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(HERE, 'cargo_log.json')
CW = 'Cargo Workbench'
RANK = {'exotic': 0, 'legendary': 1, 'epic': 2, 'uncommon': 3}
GROUPS = [('All', None), ('Crates', 'crate'), ('Bags', 'bag'), ('Valuables', 'valuable'), ('Base goods', 'base')]
CRATE = [('uncommon', 25000), ('epic', 40000)]


def c(id_, name, grades, station, open_s, carried, group):
    return {
        'id': id_,
        'name': name,
        'grades': grades,
        'station': station,
        'open_s': open_s,
        'carried': carried,
        'group': group,
    }


CARGO = [
    c('alcohol-crate', 'Alcohol Crate', CRATE, CW, 1800, 'arms', 'crate'),
    c('electronics-crate', 'Electronics Crate', CRATE, CW, 1800, 'arms', 'crate'),
    c('equipment-crate', 'Equipment Crate', CRATE, CW, 1800, 'arms', 'crate'),
    c('jewelry-box', 'Jewelry Box', CRATE, CW, 1800, 'arms', 'crate'),
    c('medications-crate', 'Medications Crate', CRATE, CW, 1800, 'arms', 'crate'),
    c('spare-parts-crate', 'Spare Parts Crate', CRATE, CW, 1800, 'arms', 'crate'),
    c('weapon-parts-box', 'Weapon Parts Box', [('uncommon', 25000), ('epic', 40000), ('legendary', 120000)], CW, 1800, 'arms', 'crate'),
    c('collection-crate', 'Collection Crate', [('uncommon', 50000)], CW, 900, 'arms', 'crate'),
    c('rare-collection-crate', 'Rare Collection Crate', [('epic', 150000)], CW, 900, 'arms', 'crate'),
    c('unique-collection-crate', 'Unique Collection Crate', [('legendary', 500000)], CW, 900, 'arms', 'crate'),
    c('valuable-cargo', 'Valuable Cargo', [('legendary', 150000)], CW, 1800, 'arms', 'crate'),
    c('powder-bag', 'Powder Bag', [('uncommon', 25000)], CW, 1800, 'hands', 'bag'),
    c('pure-powder-bag', 'Pure Powder Bag', [('epic', 40000)], CW, 1800, 'hands', 'bag'),
    c('perfect-powder-bag', 'Perfect Powder Bag', [('legendary', 60000)], CW, 1800, 'hands', 'bag'),
    c('closed-money-bag', 'Closed Money Bag', [('uncommon', 25000)], CW, 1800, 'hands', 'bag'),
    c('bank-money-bag', 'Bank Money Bag', [('legendary', 60000)], CW, 1800, 'hands', 'bag'),
    c('white-suitcase', 'White Suitcase', [('uncommon', 25000)], CW, 1800, 'arms', 'bag'),
    c('blue-suitcase', 'Blue Suitcase', [('uncommon', 25000)], CW, 1800, 'arms', 'bag'),
    c('red-suitcase', 'Red Suitcase', [('uncommon', 25000)], CW, 1800, 'arms', 'bag'),
    c('portable-safe', 'Portable Safe', [('legendary', 100000)], CW, 3600, 'arms', 'valuable'),
    c('expensive-safe', 'Expensive Safe', [('exotic', 200000)], CW, 3600, 'arms', 'valuable'),
    c('golden-statue', 'Golden Statue', [('legendary', 250000)], None, None, 'arms', 'valuable'),
    c('contraband-cargo', 'Contraband Cargo', [('uncommon', 10000)], CW, 1800, 'arms', 'base'),
    c('premium-cargo', 'Premium Cargo', [('epic', 35000)], CW, 1800, 'arms', 'base'),
    c('rarity-cargo', 'Rarity Cargo', [('legendary', 40000)], CW, 1800, 'arms', 'base'),
    c('growing-bush', 'Growing Bush', [('uncommon', 20000), ('epic', 30000), ('legendary', 40000)], 'Grow Table', None, 'arms', 'base'),
    c('mature-bush', 'Mature Bush', [('uncommon', 30000), ('epic', 45000), ('legendary', 60000)], 'Grow Table', None, 'arms', 'base'),
    c('reagent-canisters', 'Reagent Canisters', [('uncommon', 20000)], 'Chemical Reactor', None, 'hands', 'base'),
    c('quality-reagents', 'Quality Reagents', [('epic', 30000)], 'Chemical Reactor', None, 'hands', 'base'),
    c('hard-crystals', 'Hard Crystals', [('uncommon', 30000), ('epic', 45000), ('legendary', 75000)], 'Lab Table', 10, 'arms', 'base'),
    c('crystalline-concentrate', 'Crystalline Concentrate', [('uncommon', 10000), ('epic', 15000), ('legendary', 25000)], 'Industrial Freezer', None, 'arms', 'base'),
]
BY_ID = {item['id']: item for item in CARGO}
REPORTS = {
    'bank-money-bag': (100000, 183000, 121000),
    'perfect-powder-bag': (139000, 300000, 190000),
    'portable-safe': (100000, 400000, 270000),
    'expensive-safe': (500000, 800000, 650000),
    'valuable-cargo': (300000, 400000, 310000),
}
CRATES = ('alcohol-crate', 'electronics-crate', 'equipment-crate', 'jewelry-box', 'medications-crate', 'spare-parts-crate')
CASH = ('closed-money-bag', 'bank-money-bag')
OPEN_X = (1.5, 2.0, 3.0)
CASH_X = (1.67, 2.0, 3.0)
SPLIT = {
    'uncommon': (39000, 52000, 45500),
    'epic': (52000, 74000, 63000),
    'legendary': (100000, 120000, 110000),
}
REAGENT = {
    'reagent-canisters': (181000, 244000, 212000),
    'quality-reagents': (212000, 292000, 255000),
}
REACTOR_MORE = {
    'reagent-canisters': 'Reactor II about $358k, Reactor III about $514k (6 and 8 crystals)',
    'quality-reagents': 'Better crystal grades; Reactor II / III make 6 / 8 crystals, up to about $590k',
}
RULES = [
    ('drugbag_?0*3', 'perfect-powder-bag', True),
    ('drugbag_?0*2', 'pure-powder-bag', True),
    ('drugbag', 'powder-bag', True),
    ('bank.*cashbag|cashbag_?0*1', 'bank-money-bag', True),
    ('cashbag|money_?bag', 'closed-money-bag', False),
    ('bush_grow|bush_?0*2', 'growing-bush', True),
    ('bush', 'mature-bush', False),
    ('statue', 'golden-statue', True),
    ('medic', 'medications-crate', True),
    ('jewel', 'jewelry-box', True),
    ('equip|metalbox', 'equipment-crate', True),
    ('carpart|spare', 'spare-parts-crate', True),
    ('electr', 'electronics-crate', True),
    ('alcohol', 'alcohol-crate', True),
    ('minimarket', 'alcohol-crate', False),
    ('suitcase_?0*2|(^|_)blue(_|$)', 'blue-suitcase', True),
    ('suitcase_?0*3|(^|_)red(_|$)', 'red-suitcase', True),
    ('suitcase', 'white-suitcase', False),
    ('safe_legend|expensive', 'expensive-safe', True),
    ('safe', 'portable-safe', False),
    ('collection\\w*?4|unique', 'unique-collection-crate', True),
    ('collection\\w*?3|rare_?coll', 'rare-collection-crate', True),
    ('collection', 'collection-crate', False),
    ('exchange\\w*?3|rarity', 'rarity-cargo', True),
    ('exchange\\w*?2|premium', 'premium-cargo', True),
    ('exchange|contraband', 'contraband-cargo', True),
    ('valuable', 'valuable-cargo', True),
    ('gun_?box', 'valuable-cargo', False),
    ('weapon', 'weapon-parts-box', True),
    ('liquid|concentrate', 'crystalline-concentrate', True),
    ('crystal', 'hard-crystals', True),
    ('reagent\\w*?2|quality', 'quality-reagents', False),
    ('reagent', 'reagent-canisters', False),
]


def is_cargo_target(via):
    if 'Cargo' not in via:
        return False
    return via == 'CargoOpenWorkbenchSlotTargetProvider' or (
        'Workbench' not in via and 'Exchanger' not in via
    )


def lookup(name, via):
    if not is_cargo_target(via):
        return None
    text = re.sub('_name$', '', name.lower())
    for pattern, cid, flag in RULES:
        if re.search(pattern, text):
            return cid, flag
    return None, False


def money(v):
    if v >= 1000000:
        return '$' + format(v / 1000000, '.2f').rstrip('0').rstrip('.') + 'M'
    if v >= 1000:
        return f'${round(v / 1000):,}k'
    return f'${v:,}'


def fmt_time(s):
    if s is None:
        return ''
    if s < 60:
        return f'{s} s'
    if s >= 3600 and s % 3600 == 0:
        return f'{s // 3600} h'
    return f'{s // 60} min'


def sell_range(x):
    prices = [price for grade, price in x['grades']]
    return min(prices), max(prices)


def top_rarity(x):
    return min((grade for grade, _ in x['grades']), key=lambda r: RANK.get(r, 9))


class CargoLog:
    def __init__(self, path=LOG_PATH):
        self.path = path
        self.openings = []
        self.seen = {}
        try:
            data = safejson.read(path)
            self.openings = data.get('openings', [])
            self.seen = data.get('seen', {})
        except Exception:
            pass

    def save(self):
        safejson.write(self.path, {'openings': self.openings, 'seen': self.seen})

    def add(self, cid, value, at=None):
        self.openings.append({
            'id': cid,
            'value': int(value),
            'at': at or time.time(),
        })
        self.save()

    def remove_last(self):
        if self.openings:
            self.openings.pop()
            self.save()

    def note_seen(self, name, cid):
        entry = self.seen.setdefault(name, {'id': cid, 'n': 0})
        entry['id'] = cid
        entry['n'] = entry['n'] + 1
        entry['last'] = time.time()

    def stats(self, cid):
        vals = [o['value'] for o in self.openings if o['id'] == cid]
        if not vals:
            return None
        return len(vals), min(vals), max(vals), sum(vals) / len(vals)


def parse_money(text):
    s = text.strip().lower().replace('$', '').replace(',', '').replace(' ', '')
    m = re.fullmatch(r'(\d+(?:\.\d+)?)([km]?)', s)
    if not m:
        return None
    v = float(m.group(1)) * {'': 1, 'k': 1000, 'm': 1000000}[m.group(2)]
    if v > 0:
        return int(round(v))
    return None


PLANTS = ('growing-bush', 'mature-bush')
SELL_ONLY = {
    'golden-statue': 'No workbench takes it: it is only sold',
    'collection-crate': 'Built at the Collection Table from a full collection',
    'rare-collection-crate': 'Built at the Collection Table from a full collection',
    'unique-collection-crate': 'Built at the Collection Table from a full collection',
    'premium-cargo': 'Repacked cargo: sells for more than the booze inside is worth',
    'rarity-cargo': 'Repacked cargo: sells for more than the booze inside is worth',
}


def estimate(cid, grade=None, all_grades=False):
    source = 'estimate'
    item = BY_ID[cid]
    if cid in SELL_ONLY or cid in PLANTS or cid == 'contraband-cargo':
        return None
    by_grade = dict(item['grades'])
    if grade not in by_grade:
        grade = item['grades'][0][0]
    if cid in REPORTS:
        lo, hi, avg = REPORTS[cid]
        return lo, hi, avg, source, 'From what players got opening one'
    if cid in REAGENT:
        lo, hi, avg = REAGENT[cid]
        return lo, hi, avg, source, 'A basic Reactor makes 4 Hard Crystals; the Lab Table splits them into powder for the Fence'
    if cid in ('hard-crystals', 'crystalline-concentrate'):
        lo, hi, avg = SPLIT[grade]
        if all_grades:
            side = 'the Lab Table splits it into powder for the Fence ($1k / $2k / $4k a piece by grade)'
        else:
            amounts = {'uncommon': '39–52', 'epic': '26–37', 'legendary': '25–30'}[grade]
            prices = {'uncommon': '$1k', 'epic': '$2k', 'legendary': '$4k'}[grade]
            side = f'the Lab Table splits it into {amounts} powder for the Fence at {prices} a piece'
        if cid == 'crystalline-concentrate':
            return lo, hi, avg, source, 'The Freezer makes it a Hard Crystal of the same grade; ' + side
        return lo, hi, avg, source, side[0].upper() + side[1:]
    if item['station'] == CW:
        base = by_grade[grade]
        label = 'rough estimate'
        if cid in CASH:
            x_lo, x_mid, x_hi = CASH_X
            note = 'Rough maths: cash inside, scaled from Bank Money Bags players opened ($100k–183k)'
        elif cid in CRATES:
            x_lo, x_mid, x_hi = OPEN_X
            note = 'Crates players opened gave about 2x their Smuggler price ($30k–120k seen)'
            label = source
        else:
            x_lo, x_mid, x_hi = OPEN_X
            note = 'Rough maths: about 2x its Smuggler price, what opened cargo usually pays players'
        return round(base * x_lo), round(base * x_hi), round(base * x_mid), label, note
    return None


def harvest_value(grade, cfg=None):
    from growprice import bags_per_bush, BAG_PRICE
    d, e, f = bags_per_bush(cfg)
    price = BAG_PRICE[grade[0].upper()]
    return d * price, e * price, f * price


def card_dict(cid, log=None, guessed_from=None, grade=None, cfg=None):
    sell_only_title = 'Sell only'
    clock_icon = 'clock'
    X = guessed_from
    lock_icon = 'lock'
    P = cfg
    B = grade
    A = cid
    item = BY_ID[A]
    grades = item['grades']
    if B not in dict(grades):
        B = grades[0][0] if len(grades) == 1 else None
    if B:
        R = S = dict(grades)[B]
        Y = B
        Z = B.upper()
    else:
        R, S = sell_range(item)
        T = [a for a, b in grades]
        Y = T[0]
        Z = f'{T[0].upper()}–{T[-1].upper()}'
    F = item['station']
    M = item['open_s']
    H = clock_icon if M else lock_icon
    if F == CW:
        N = f'{CW} · ' + fmt_time(M).replace(' ', ' ')
        I = 'If you open it'
        O = 'no reports yet'
    elif F:
        if 'Table' in F:
            k = 'on a'
        elif F[0] in 'AEIOU':
            k = 'in an'
        else:
            k = 'in a'
        N = f'Goes {k} {F}' + (' · ' + fmt_time(M).replace(' ', ' ') if M else '')
        I = 'If you use it at base'
        O = 'no value data yet'
        if 'Grow' in F:
            H = 'leaf'
        elif not M:
            H = 'flask'
    else:
        N = "Can't be opened"
        I = sell_only_title
        O = 'sell it to the Smuggler'
        H = lock_icon
    E, J, Q, C, K = None, '', [], [], None
    U = log.stats(A) if log else None
    a = estimate(A, B, all_grades=(not B) and len(grades) > 1)
    if U:
        V, l, m, n = U
        E = [l, m]
        J = f'your {V} opening' + ('s' if V != 1 else '')
        if V > 1:
            Q.append(f'Your average: {money(n)}')
    elif a:
        b, c, o, J, p = a
        if B or len(grades) == 1 or A in REPORTS or A in REAGENT:
            E = [b, c]
            K = f'Typical {money(o)}' if b != c else None
        else:
            L = [estimate(A, g)[2] for g, _ in grades]
            E = [L[0], L[-1]]
            K = 'Typical by grade: ' + ' / '.join(money(x) for x in L)
        C.append(p)
        if A in REACTOR_MORE:
            C.append(REACTOR_MORE[A])
    if A in SELL_ONLY:
        I, E, J, O = 'Sells to the Smuggler for', [R, S], '', ''
        H, N = lock_icon, sell_only_title
        C.append(SELL_ONLY[A])
    elif A == 'contraband-cargo':
        I, E, J = 'If you repack it', [35000, 40000], ''
        N, H = 'Contraband Workbench · 30 min', clock_icon
        K = 'Premium $35k, Rarity $40k with bonus'
        C.append('Repack it at a Contraband Workbench (30 min)')
        C.append('Makes Premium Cargo; Rarity Cargo with the settlement bonus "More profitable contraband repacking"')
        C.append("Bought at Lenny's Motel for $10k, or at the Hangar for $5k")
    if X:
        C.append(f'Name guessed from the game\'s "{X}"')
    if A in PLANTS:
        d = __import__('growprice')
        e, f, t = d.bags_per_bush(P)
        g = ', with your Reservoir' if (P or {}).get('grow_reservoir') else ''
        I, J, O = 'Per harvest, on average', 'per bush', ''
        if B:
            q, r, h = harvest_value(B, P)
            E = [int(h), int(h)]
            K = f'{money(q)}–{money(r)}: {e}–{f} Harvest Bags at {money(d.BAG_PRICE[B[0].upper()])}{g}'
        else:
            L = [int(harvest_value(g_, P)[2]) for g_, _ in grades]
            E = [L[0], L[-1]]
            K = f'by grade: {e}–{f} Harvest Bags at $4k / $6k / $8k{g}'
        C.append('Grows into a Mature Bush on a Grow Table, then gives a harvest every grow' if A == 'growing-bush' else 'Gives a harvest every grow on a Grow Table')
        C.append('Track your tables in Grow Timers')
    C.append('Carried in both arms' if item['carried'] == 'arms' else 'Carried in your hands')
    if F == CW and A not in SELL_ONLY and A != 'contraband-cargo':
        Q.append('Locksmith Tools and Cargo Saw open it faster (+20% each)')
        if not U:
            Q.append('Contents are rolled by the server. Log your own openings in RUNKIT to sharpen this.')
    s = bool(E) and F == CW and A not in SELL_ONLY and A != 'contraband-cargo'
    return {
        'id': 'cargo:' + A,
        'kind': 'cargo',
        'type': 'Cargo',
        'rarity': Y,
        'rarity_label': Z,
        'place': item['name'],
        'area': N,
        'sub_icon': H,
        'haul': E,
        'haul_conf': J,
        'haul_label': I,
        'haul_none': O,
        'haul_sub': K,
        'inside': C,
        'inside_title': 'Details',
        'bring': [],
        'sometimes': [],
        'also_here': None,
        'notes': Q,
        'sell': [R, S],
        'footer': s,
        'use_word': 'OPEN IT',
        'use_at': 1.5,
    }
