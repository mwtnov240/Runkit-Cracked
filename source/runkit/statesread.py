import asyncio
import difflib
import re

import numpy as np
from PIL import Image, ImageGrab, ImageOps

import deskread
import gamescreen

TITLE_BOX = (0.0, 0.0, 0.42, 0.13)
LIST_BOX = (0.0, 0.08, 1.0, 0.92)
SCALE_TO = 1800
POPS = {'low': 'Low', 'med': 'Medium', 'lar': 'Large', 'hig': 'High', 'ful': 'Full'}
DIGIT = str.maketrans({
    'O': '0', 'o': '0', 'D': '0', 'Q': '0',
    'I': '1', 'l': '1', 'i': '1', '|': '1', '!': '1',
    'S': '5', 's': '5', 'B': '8', 'Z': '2', 'z': '2', 'g': '9',
})
ID_RE = re.compile(r'\b([A-Z]{2,3})\s*[-.·_]\s*([0-9OoIlD])\s*([0-9OoIlSBDZ]{3,7})\b')
LIFE_RE = re.compile(r'(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?')
NOT_TABS = {
    'id', 'europe', 'ms', 'us', 'east', 'eu', 'search', 'state', 'selection',
    'name', 'size', 'population', 'lifetime', 'esc', 'back', 'confirm', 'early',
    'access', 'show', 'servers', 'with', 'friends', 'only', 'choose', 'who', 'to',
    'escape', 'online', 'north', 'america', 'south', 'asia', 'recommended',
}
TITLE_TABS = ['Fresh Fish', 'Seasoned']


async def _words(im):
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.storage.streams import DataWriter

    arr = np.asarray(im.convert('RGBA'))[(..., 2, 1, 0, 3)].copy()
    writer = DataWriter()
    writer.write_bytes(arr.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(),
        BitmapPixelFormat.BGRA8,
        im.width,
        im.height,
        BitmapAlphaMode.PREMULTIPLIED,
    )
    result = await deskread.engine().recognize_async(bitmap)
    out = []
    for line_no, line in enumerate(result.lines):
        for word in line.words:
            rect = word.bounding_rect
            out.append({
                't': word.text,
                'x': float(rect.x),
                'y': float(rect.y),
                'w': float(rect.width),
                'h': float(rect.height),
                'line': line_no,
            })
    return out


def prep(im):
    import cv2
    m = np.asarray(im.convert('RGB')).astype(np.int16)
    mx = m.max(axis=2)
    lime = deskread.lime(m)
    a = np.clip((mx - 105) / 85.0, 0, 1)
    a[lime] = 0
    k = max(9, int(im.height / 90) | 1)
    bright = cv2.blur(lime.astype(np.float32), (k, k)) > 0.35
    dark = bright & (mx < 110)
    a[dark] = 1
    return Image.fromarray((255 - a * 255).astype(np.uint8)).convert('RGB')


def words(im, raw=False):
    if not raw:
        im = prep(im)
    with deskread.OCR_LOCK:
        return asyncio.run(_words(im))


def available():
    return deskread.available()


def box_of(rect, frac):
    x0, y0, x1, y1 = rect
    w = x1 - x0
    h = y1 - y0
    return (
        int(x0 + frac[0] * w),
        int(y0 + frac[1] * h),
        int(x0 + frac[2] * w),
        int(y0 + frac[3] * h),
    )


def _letters(text):
    return re.sub('[^A-Z]', '', (text or '').upper().replace('0', 'O').replace('1', 'I')).replace('F', 'E')


def _find(t, word, cut):
    pos = t.find(word)
    if pos >= 0:
        return pos + len(word)
    n = len(word)
    best = -1
    best_cut = cut
    for pos in range(max(1, len(t) - n + 1)):
        score = difflib.SequenceMatcher(None, t[pos:pos + n], word).ratio()
        if score >= best_cut:
            best = min(len(t), pos + n)
            best_cut = score
    return best


def _title_text(ws):
    return _letters(' '.join(w['t'] for w in sorted(ws, key=lambda w: (w.get('line', 0), w['x']))))


def is_title(ws):
    t = _title_text(ws)
    return _find(t, 'SERVERS', 0.8) >= 0 or _find(t, 'STATESELECTION', 0.7) >= 0


def title_tab(ws):
    t = _title_text(ws)
    end = _find(t, 'SERVERS', 0.8)
    if end < 0:
        return None
    tail = t[end:]
    best_cut = 0.75
    best = None
    for tab in TITLE_TABS:
        letters = _letters(tab)
        score = difflib.SequenceMatcher(None, tail[:len(letters) + 1], letters).ratio()
        if score >= best_cut:
            best_cut = score
            best = tab
    return best


def parse_life(text):
    s = (text or '').lower().replace(' ', '').replace('rn', 'm').replace('o', '0').replace('l', '1').replace('i', '1')
    s = s.replace('1n', 'm') if s.endswith('1n') else s
    m = LIFE_RE.fullmatch(s)
    if not m or not any(m.groups()):
        return None
    d, h, mi, se = (int(x) if x else 0 for x in m.groups())
    if h > 23 or mi > 59 or se > 59 or d > 40:
        return None
    secs = d * 86400 + h * 3600 + mi * 60 + se
    if m.group(4):
        return secs, 1
    if m.group(3):
        return secs, 60
    if m.group(1):
        return secs, 3600
    return secs, 60


def parse_id(text):
    m = ID_RE.search((text or '').upper().replace('—', '-').replace('–', '-'))
    if not m:
        return None
    region = m.group(1)
    digit = m.group(2).translate(DIGIT)
    number = m.group(3).translate(DIGIT)
    if not (digit.isdigit() and number.isdigit()):
        return None
    return f'{region}-{digit} {number}'


def find_header(ws):
    heads = {}
    for w in ws:
        t = w['t'].upper()
        if t.startswith('LIFET') or t == 'LIFETIME':
            heads['life'] = w
            continue
        if t.startswith('POPUL'):
            heads['pop'] = w
            continue
        if t == 'SIZE':
            heads['size'] = w
            continue
        if t == 'NAME':
            heads['name'] = w
            continue
        if t.startswith('FRIEND'):
            heads['friends'] = w
    if 'life' not in heads or 'pop' not in heads:
        return None
    y0 = heads['life']['y']
    row = {
        k: v for k, v in heads.items()
        if abs(v['y'] - y0) < max(8, heads['life']['h'] * 1.2)
    }
    if 'pop' not in row:
        return None
    ids = [
        w for w in ws
        if w['t'].upper() == 'ID'
        and abs(w['y'] - y0) < heads['life']['h'] * 1.2
        and w['x'] < row.get('name', row['pop'])['x']
    ]
    pos = {k: v['x'] for k, v in row.items()}
    pos['id'] = ids[0]['x'] if ids else 0.0
    if 'name' not in pos:
        pos['name'] = pos['id'] + (min(x for k, x in pos.items() if k != 'id') - pos['id']) * 0.2
    return pos, y0 + heads['life']['h']


def col_end(hx, key, width=1000000000.0):
    vals = [x for k, x in hx.items() if k != 'id' and x > hx[key] + 1]
    return min(vals) if vals else width


def rows_of(ws, top):
    words_ = sorted((w for w in ws if w['y'] > top + 2), key=lambda w: w['y'] + w['h'] / 2)
    if not words_:
        return []
    heights = sorted(w['h'] for w in words_)
    gap = max(4.0, heights[len(heights) // 2] * 0.7)
    rows = []
    cur = []
    center = None
    for w in words_:
        cy = w['y'] + w['h'] / 2
        if cur and abs(cy - center) > gap:
            rows.append(cur)
            cur = []
        cur.append(w)
        center = sum(x['y'] + x['h'] / 2 for x in cur) / len(cur)
    if cur:
        rows.append(cur)
    return rows


def norm_life(text):
    s = (text or '').lower().replace(' ', '').replace('rn', 'm').replace('n', 'h')
    s = s.translate(str.maketrans({
        'l': '1', 'i': '1', '|': '1', '!': '1', 'o': '0', 'q': '0',
        's': '5', 'g': '9', 'b': '6', 'z': '2', 'a': 'd',
    }))
    s = re.sub('[^0-9dhm]', '', s)
    s = re.sub(r'(\d)11(?=\d|$)', r'\1h', s)
    return s


def life_of(text):
    val = parse_life(norm_life(text))
    if val and val[0] <= 691200:
        return val
    return None


def parse_rows(ws, hx, top, img=None):
    out = []
    arr = np.asarray(img) if img is not None else None
    name_end = col_end(hx, 'name')
    pop_end = col_end(hx, 'pop')
    gap = (min(name_end, hx['pop']) - hx['name']) * 0.08
    for row in rows_of(ws, top):
        row = sorted(row, key=lambda w: w['x'])
        height = max(w['h'] for w in row)
        id_text = ' '.join(w['t'] for w in row if w['x'] < hx['name'] - gap)
        sid = parse_id(id_text) or parse_id(' '.join(w['t'] for w in row[:3]))
        if not sid:
            continue
        life_text = ''.join(w['t'] for w in row if w['x'] >= hx['life'] - height)
        life = life_of(life_text)
        rec = False
        name_words = []
        for w in row:
            if hx['name'] - gap <= w['x'] < name_end - height:
                if parse_id(w['t']):
                    continue
                up = w['t'].upper()
                if arr is not None:
                    lf = lime_frac(arr[
                        int(w['y']):int(w['y'] + w['h']),
                        int(w['x']):int(w['x'] + w['w']),
                    ]) > 0.2
                else:
                    lf = False
                if lf or up.startswith('RECOM') or (up.startswith('REC') and len(up) >= 8):
                    rec = True
                    continue
                name_words.append(w['t'])
        if arr is not None and not rec:
            cy = sum(w['y'] + w['h'] / 2 for w in row) / len(row)
            y0 = int(max(0, cy - height * 0.8))
            y1 = int(cy + height * 0.8)
            x0 = int(hx['name'])
            x1 = int(min(name_end, arr.shape[1]))
            if x1 > x0:
                rec = lime_frac(arr[y0:y1, x0:x1]) > 0.08
        pop = None
        for w in row:
            if hx['pop'] - height <= w['x'] < pop_end - height:
                key = w['t'].lower().strip('.:·•')[:3]
                if key in POPS:
                    pop = POPS[key]
        out.append({
            'id': sid,
            'name': snap_name(' '.join(name_words)),
            'pop': pop,
            'life': life[0] if life else None,
            'prec': life[1] if life else None,
            'rec': rec,
            'cy': sum(w['y'] + w['h'] / 2 for w in row) / len(row),
            'h': height,
        })
    return out


NAME_FIRST = [
    'Alta', 'Broken', 'Burning', 'Coastal', 'Crimson', 'Desert', 'Dusty', 'Frosty',
    'Golden', 'Grand', 'Hidden', 'Iron', 'Lone', 'Los', 'Nuevo', 'Pine', 'Rocky',
    'San', 'Santa', 'Shadow', 'Shady', 'Silver', 'Stormy', 'Sunny', 'Wild',
]
NAME_SECOND = [
    'Bahia', 'Campos', 'Canyon', 'Cerro', 'Costa', 'Creek', 'Desierto', 'Falls',
    'Heights', 'Laguna', 'Loma', 'Mesa', 'Mirador', 'Monte', 'Peak', 'Plains',
    'Pueblo', 'Ridge', 'Rio', 'Rios', 'Rocas', 'Sol', 'Springs', 'Tierra', 'Valley',
]


def snap_word(w, vocab):
    w = re.sub('[^A-Za-z]', '', w)
    if not w:
        return ''
    cand = w[0].upper() + w[1:].lower()
    close = difflib.get_close_matches(cand, vocab, n=1, cutoff=0.7)
    return close[0] if close else cand


def snap_name(text):
    parts = [w for w in re.split(r'\s+', (text or '').strip()) if re.sub('[^A-Za-z]', '', w)]
    if not parts:
        return ''
    if len(parts) == 1:
        return snap_word(parts[0], NAME_FIRST + NAME_SECOND)
    out = [snap_word(parts[0], NAME_FIRST)]
    out += [snap_word(w, NAME_FIRST + NAME_SECOND) for w in parts[1:-1]]
    return ' '.join(out + [snap_word(parts[-1], NAME_SECOND)])


def cell_strip(img, rows, x0, x1, scales, raw=False):
    rows = rows or []
    if not rows:
        return []
    if len(rows) > 1:
        step = float(np.median(np.diff([r['cy'] for r in rows])))
    else:
        step = rows[0]['h'] * 4
    strips = []
    spans = []
    for row in rows:
        half = min(step * 0.42, row['h'] * 1.3)
        piece = img.crop((
            int(x0),
            int(row['cy'] - half),
            int(x1),
            int(row['cy'] + half),
        ))
        prepped = prep(piece)
        ink = np.flatnonzero((np.asarray(prepped)[..., 0] < 128).any(axis=0))
        strips.append(piece if raw else prepped)
        spans.append((ink[0], ink[-1] + 1) if len(ink) else None)
    pad = int(rows[0]['h'] * 2)
    total_w = sum(s.width for s in strips) + pad * (len(strips) + 1)
    total_h = max(s.height for s in strips) + pad
    if raw:
        fill = tuple(np.median(np.asarray(strips[0]).reshape(-1, 3), axis=0))
    else:
        fill = (255, 255, 255)
    sheet = Image.new('RGB', (total_w, total_h), fill)
    starts = []
    x = pad
    for s in strips:
        sheet.paste(s, (x, pad // 2))
        starts.append(x)
        x += s.width + pad
    result = [[] for _ in rows]
    for scale in scales:
        resized = sheet.resize(
            (int(sheet.width * scale), int(sheet.height * scale)),
            Image.LANCZOS,
        )
        found = sorted(words(resized, raw=True), key=lambda w: w['x'])
        for idx, start in enumerate(starts):
            if spans[idx] is None:
                continue
            left = start + spans[idx][0] * scale
            right = start + spans[idx][1] * scale
            tol = rows[idx]['h'] * 0.7 * scale
            cell = [
                w for w in found
                if left - tol <= w['x'] + w['w'] / 2 <= right + tol
            ]
            if not cell:
                result[idx].append(('', False))
            else:
                x_min = min(w['x'] for w in cell)
                x_max = max(w['x'] + w['w'] for w in cell)
                result[idx].append((
                    ''.join(w['t'] for w in cell),
                    x_min <= left + tol and x_max >= right - tol,
                ))
    return result


def life_cells(img, rows, hx):
    x0 = max(0, hx['life'] - rows[0]['h']) if rows else 0
    return cell_strip(img, rows, x0, x0 + (img.width - x0) * 0.6, (0.8, 1.0, 1.25))


def pop_cells(img, rows, hx):
    if not rows:
        return []
    h = rows[0]['h']
    x0 = max(0, hx['pop'] - h)
    x1 = min(col_end(hx, 'pop', img.width), img.width - h)
    a = cell_strip(img, rows, x0, x1, (1.0,))
    b = cell_strip(img, rows, x0, x1, (1.0,), raw=True)
    return [x + y for x, y in zip(a, b)]


def pop_of(text):
    s = re.sub('[^a-z]', '', (text or '').lower().replace('0', 'o').replace('1', 'l'))
    for key, pop in (
        ('med', 'Medium'), ('lar', 'Large'), ('rge', 'Large'), ('ful', 'Full'),
        ('low', 'Low'), ('lov', 'Low'), ('iow', 'Low'), ('fu', 'Full'),
        ('me', 'Medium'), ('la', 'Large'), ('ge', 'Large'), ('lo', 'Low'),
    ):
        if key in s:
            return pop
    return None


def vote_life(reads):
    votes = {}
    for text, ok in reads:
        life = life_of(text) if ok else None
        if not life:
            continue
        votes[life] = votes.get(life, 0) + 1
    if not votes:
        return None
    top = max(votes.values())
    best = [k for k, v in votes.items() if v == top]
    return best[0] if len(best) == 1 else None


def check_order(rows):
    prev = None
    for row in rows:
        if not row['rec'] and row['life'] is not None:
            if prev is not None and row['life'] + row['prec'] < prev:
                row['life'] = None
                row['prec'] = None
                row['order_bad'] = True
                continue
            prev = row['life']


def lime_frac(a):
    return deskread.lime(a).mean() if a.size else 0.0


def tabs_of(ws, img, top, title_bottom):
    arr = np.asarray(img)
    words_ = [
        w for w in ws
        if title_bottom - 2 < w['y'] < top - 4
        and w['t'].isalpha()
        and len(w['t']) > 1
        and w['t'].lower() not in NOT_TABS
    ]
    words_.sort(key=lambda w: (w['line'], w['x']))
    merged = []
    for w in words_:
        last = merged[-1] if merged else None
        if last and last['line'] == w['line'] and w['x'] - (last['x'] + last['w']) < w['h'] * 1.6:
            last['t'] += ' ' + w['t']
            last['w'] = w['x'] + w['w'] - last['x']
            last['h'] = max(last['h'], w['h'])
            continue
        merged.append(dict(w))
    names = []
    best = None
    best_frac = 0.12
    for w in merged:
        name = ' '.join(tok.capitalize() for tok in w['t'].split())
        names.append(name)
        pad = w['h'] * 0.6
        y0 = int(max(0, w['y'] - pad))
        y1 = int(w['y'] + w['h'] + pad)
        x0 = int(max(0, w['x'] - pad))
        x1 = int(w['x'] + w['w'] + pad)
        frac = lime_frac(arr[y0:y1, x0:x1])
        if frac > best_frac:
            best_frac = frac
            best = name
    return names, best


def selected_row(rows, img, hx):
    rows = rows or []
    if len(rows) < 2:
        return None
    arr = np.asarray(img)
    step = float(np.median(np.diff([r['cy'] for r in rows])))
    width = arr.shape[1]
    profile = deskread.lime(arr[:, int(width * 0.25):int(width * 0.95)]).mean(axis=1)
    best_frac = 0.5
    best = None
    for row in rows:
        top = int(max(0, row['cy'] - step * 0.62))
        bot = int(max(0, row['cy'] - step * 0.3))
        if bot > top:
            frac = float(profile[top:bot].max())
        else:
            frac = 0.0
        if frac > best_frac:
            best_frac = frac
            best = row['id']
    return best


def read_image(img, title_ws, known=frozenset()):
    scale = SCALE_TO / img.height
    img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    ws = words(img)
    header = find_header(ws)
    if not header:
        return None
    hx, top = header
    rows = parse_rows(ws, hx, top, img)
    if not (rows and all(r['id'] in known for r in rows)):
        for row, reads in zip(rows, life_cells(img, rows, hx)):
            val = vote_life(reads)
            row['life'], row['prec'] = val if val else (None, None)
            row['life_reads'] = reads
        check_order(rows)
    missing = [r for r in rows if r['pop'] is None]
    for row, cells in zip(missing, pop_cells(img, missing, hx)):
        row['pop'] = next((pop_of(text) for text, ok in cells if pop_of(text)), None)
    title_words = [
        w for w in ws
        if w['y'] < top and w['t'].upper().startswith(('STATE', 'SELEC'))
    ]
    tabs, tab = tabs_of(
        ws, img, top,
        max((w['y'] + w['h'] for w in title_words), default=0.0),
    )
    return {
        'rows': rows,
        'tabs': tabs,
        'tab': tab,
        'selected': selected_row(rows, img, hx),
    }


MENU_STRIP = (0.105, 0.03, 0.012, 0.3)
MENU_SERVER = (0.47, 0.09, 0.12, 0.14)


def right_box(rect, f):
    x0, y0, x1, y1 = gamescreen.frame(rect, 'topright')
    h = y1 - y0
    return (
        int(max(x0, x1 - f[0] * h)),
        int(y0 + f[1] * h),
        int(x1 - f[2] * h),
        int(y0 + f[3] * h),
    )


def lime_strip(img):
    a = np.asarray(img).astype(np.int16)
    r = a[..., 0]
    g = a[..., 1]
    b = a[..., 2]
    return float(((g > 200) & (r > 140) & (r < 225) & (b < 120) & ((g - b) > 120)).mean())


def strip_like(img):
    if lime_strip(img) >= 0.6:
        return True
    a = np.asarray(img).astype(np.int16)
    if a.size == 0:
        return False
    med = np.median(a.reshape(-1, 3), axis=0)
    flat = float((np.abs(a - med).sum(axis=2) < 60).mean())
    luma = 0.2126 * med[0] + 0.7152 * med[1] + 0.0722 * med[2]
    return flat >= 0.55 and luma >= 70


def _menu_variants(img):
    a = img
    yield a
    gray = ImageOps.autocontrast(a.convert('L'), cutoff=1)
    inv = ImageOps.invert(gray)
    yield inv.convert('RGB')
    b = np.asarray(gray)
    yield Image.fromarray(
        np.where(b > (int(b.min()) + int(b.max())) // 2, 0, 255).astype(np.uint8)
    ).convert('RGB')
    w = a.width
    yield ImageOps.invert(
        ImageOps.autocontrast(a.crop((w * 45 // 100, 0, w, a.height)).convert('L'), cutoff=1)
    ).convert('RGB')
    yield ImageOps.expand(inv, max(1, a.height // 2), border=255, fill=255).convert('RGB')


def _line(img):
    return ' '.join(w['t'] for w in sorted(words(img), key=lambda w: (w['line'], w['x'])))


def server_read(img, ids=frozenset(), prefer=None):
    prefer_region = prefer
    img = img
    counts = {}
    first = True
    for height in (120, 90, 160, 200):
        scale = height / max(1, img.height)
        small = img.resize((max(1, int(img.width * scale)), height), Image.LANCZOS)
        for variant in _menu_variants(small):
            line = _line(variant)
            upper = line.upper()
            serv = upper.find('SERV')
            if first:
                first = False
                if serv < 0 and 'UID' not in upper and not any(ch.isdigit() for ch in upper):
                    return None, None
            sid = parse_id(line[serv:] if serv >= 0 else line)
            if sid:
                return sid, 'full'
            if serv < 0:
                continue
            for raw_num in re.findall('[0-9OoIlDSBZ]{3,6}', upper[serv + 4:]):
                num = raw_num.translate(DIGIT)
                if not num.isdigit():
                    continue
                if not (3 <= len(num) <= 6):
                    continue
                if num.startswith('0'):
                    continue
                counts[num] = counts.get(num, 0) + 1
    if not counts:
        return None, None
    best = max(counts, key=counts.get)
    matches = [r for r in ('US', 'EU') if f'{r}-0 {best}' in ids]
    if len(matches) == 2 and prefer_region in matches:
        matches = [prefer_region]
    if len(matches) == 1:
        return f'{matches[0]}-0 {best}', 'number'
    return None, None


def server_of(img, ids=frozenset(), prefer=None):
    return server_read(img, ids, prefer)[0]


def menu_read(rect, ids=frozenset(), prefer=None, force=False):
    if not force:
        strip = ImageGrab.grab(right_box(rect, MENU_STRIP), all_screens=True).convert('RGB')
        if not strip_like(strip):
            return None, None
    server = ImageGrab.grab(right_box(rect, MENU_SERVER), all_screens=True).convert('RGB')
    return server_read(server, ids, prefer)


def menu_server(rect, ids=frozenset(), prefer=None, force=False):
    return menu_read(rect, ids, prefer, force)[0]


def menu_image(img, ids=frozenset(), prefer=None):
    full = (0, 0, img.width, img.height)
    strip = img.crop(right_box(full, MENU_STRIP))
    frac = lime_strip(strip)
    if strip_like(strip):
        return server_of(img.crop(right_box(full, MENU_SERVER)), ids, prefer), frac
    return None, frac


def grab(rect, frac):
    return ImageGrab.grab(box_of(rect, frac), all_screens=True).convert('RGB')


def looks_like_title(img):
    b = np.asarray(img).astype(np.int16)
    mx = b.max(axis=2)
    chroma = mx - b.min(axis=2)
    bright = ((mx > 215) & (chroma < 40)).mean()
    dark = mx[mx <= 215]
    return (
        0.01 < bright < 0.3
        and dark.size > 0
        and dark.mean() < 80
        and (chroma < 40).mean() > 0.9
    )


def title_of(img):
    a = img
    if not looks_like_title(a):
        return None
    if a.height < 160:
        a = a.resize((a.width * 2, a.height * 2), Image.LANCZOS)
    ws = words(a)
    if is_title(ws):
        return {'tab': title_tab(ws)}
    return None


def title_on(rect):
    return title_of(grab(rect, TITLE_BOX))


def read(rect, known=frozenset()):
    img = grab(rect, LIST_BOX)
    return read_image(img, known=known), img
