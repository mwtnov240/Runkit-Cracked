import math
import os
import re
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import (QPainter, QPen, QPixmap, QFontMetricsF, QColor,
                           QLinearGradient, QRadialGradient)
import icons
import theme as th
import lang

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = {'video': 'estimate', 'estimate': 'estimate',
        'data': 'fixed loot', 'unverified': 'unverified'}
ACCENT = 'ACCENT'
ACCENT_SOFT = 'ACCENT_SOFT'
MINI_DRILL = 18000
_pix = {}


def key_pixmap(kid):
    if kid not in _pix:
        if kid.startswith('cargo:'):
            _pix[kid] = QPixmap(os.path.join(
                HERE, 'cargo_icons', kid[6:].split('@')[0] + '.png'))
            return _pix[kid]
        _pix[kid] = QPixmap(os.path.join(HERE, 'icons_png', kid + '.png'))
    return _pix[kid]


def ensure_png_icons():
    from PIL import Image
    src_dir = os.path.join(HERE, 'icons')
    dst_dir = os.path.join(HERE, 'icons_png')
    os.makedirs(dst_dir, exist_ok=True)
    for name in os.listdir(src_dir):
        if not name.endswith('.webp'):
            continue
        out = os.path.join(dst_dir, name[:-5] + '.png')
        if (os.path.exists(out)
                and os.path.getmtime(out) >= os.path.getmtime(os.path.join(src_dir, name))):
            continue
        img = Image.open(os.path.join(src_dir, name)).convert('RGBA')
        img.crop(img.getbbox()).save(out)


def money(v):
    if v >= 1000000:
        return '$' + f'{v / 1000000:.2f}'.rstrip('0').rstrip('.') + 'M'
    if v >= 1000:
        return f'${round(v / 1000):,}k'
    return f'${v:,}'


def haul_text(k):
    lo, hi = k['haul']
    if lo == hi:
        return money(lo)
    return f'{money(lo)} \u2013 {money(hi)}'


def verdict(k):
    cmp = k.get('compare', k.get('haul'))
    if not cmp:
        return (None, 0)
    avg = (cmp[0] + cmp[1]) / 2
    cost = k['sell'][1] if k.get('kind') == 'cargo' else k['sell'][0]
    ratio = (avg / cost) if cost else 0
    return (ratio >= k.get('use_at', 3),
            round(ratio, 1) if ratio < 2 else round(ratio))


def sell_text(k):
    lo, hi = k['sell']
    if lo == hi:
        return f'${lo:,}'
    return f'${lo:,}\u2013{hi:,}'


def short_money(v):
    if v >= 1000000:
        return money(v)
    if v >= 1000:
        return '$' + f'{v / 1000:.1f}'.rstrip('0').rstrip('.') + 'k'
    return f'${v:,}'


def sell_short(k):
    lo, hi = k['sell']
    if lo == hi:
        return short_money(lo)
    return f'{short_money(lo)}\u2013{short_money(hi)[1:]}'


def split_place(k):
    sep = ' \u2014 '
    place = re.sub('\\s*[\u2014\u2013\u00b7]\\s*', sep, k['place'])
    head, _, tail = place.partition(sep)
    tail = (tail[:1].upper() + tail[1:] + ', ' if tail else '') + k['area']
    return (head, tail)


def usb_points(k):
    for line in k.get('inside', []):
        m = re.search(r'USB hack PC \(\+(\d)', line)
        if not m:
            continue
        return int(m.group(1))
    return 0


def wrap(text, f, width):
    fm = QFontMetricsF(f)
    words = [w for w in text.split(' ') if w]
    out = []
    cur = ''
    for word in words:
        test = (cur + ' ' + word).strip()
        if fm.horizontalAdvance(test) <= width or not cur:
            cur = test
        else:
            out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out if out else ['']


FULL = {
    'W': 300, 'P': 16, 'L': 18, 'y0': 14, 'tile': 50, 'pix': 40, 'tgap': 12,
    'tag': 10, 'tag_lh': 13, 'title': 18, 'title_lh': 22, 'sub': 12, 'sub_lh': 15,
    'gap_head': 12, 'hl': 11.5, 'hl_lh': 15, 'hl_gap': 16, 'haul': 28,
    'haul_lh': 33, 'net': 12, 'net_lh': 15, 'pad': 12, 'h': 12, 'h_lh': 15,
    'item': 13, 'item_lh': 17, 'bullet': 4, 'indent': 12, 'sec_gap': 10,
    'note': 11.5, 'note_lh': 15, 'foot': 36, 'foot_l': 11.5, 'foot_v': 13,
    'foot_vd': 13, 'foot_m': 11, 'foot_lh': 17, 'icon': 14, 'ficon': 13,
    'chip_pad': 5, 'pill_h': 22, 'pill_pad': 8,
}
COMPACT = {
    'W': 236, 'P': 12, 'L': 14, 'y0': 10, 'tile': 36, 'pix': 29, 'tgap': 10,
    'tag': 9, 'tag_lh': 11, 'title': 15, 'title_lh': 18, 'sub': 11, 'sub_lh': 13,
    'gap_head': 8, 'hl': 10.5, 'hl_lh': 13, 'hl_gap': 13, 'haul': 21,
    'haul_lh': 25, 'net': 10.5, 'net_lh': 13, 'pad': 8, 'h': 10.5, 'h_lh': 13,
    'item': 11.5, 'item_lh': 14.5, 'bullet': 3, 'indent': 10, 'sec_gap': 6,
    'note': 10.5, 'note_lh': 13, 'foot': 26, 'foot_l': 10.5, 'foot_v': 11.5,
    'foot_vd': 11.5, 'foot_m': 10, 'foot_lh': 15, 'icon': 12, 'ficon': 11,
    'chip_pad': 4, 'pill_h': 18, 'pill_pad': 6,
}
SECTION_ICONS = {
    'Inside': 'box',
    'Details': 'info',
    'Bring': 'bag',
    'Sometimes also': 'plus',
    'Also in this building': 'building',
}


def _alpha(c, a):
    q = QColor(c)
    q.setAlphaF(a)
    return q


class Card:
    def __init__(self, k, W=None, show=None, flat=False, compact=False):
        m = COMPACT if compact else FULL
        hud = dict(th.HUD)
        style = th.hud_layout()
        self.style = style
        show_icons = hud['icons']
        not_clean = style != 'clean'
        W = W or m['W']
        self.k = k
        self.w = W
        self.flat = flat
        show = show or {}

        def show_flag(key):
            return show.get(key, True)

        ops = []
        pad = m['P']
        left = m['L'] if style == 'clean' else pad + 1
        self.rarity, rarity_label = th.RARITY.get(
            k['rarity'], ('#AAAAAA', k['rarity'].upper()))
        rarity_label = k.get('rarity_label', rarity_label)
        self.edge = self.rarity if hud['colors'] == 'rarity' else ACCENT
        tile_font = th.font(m['tag'], mono=True)
        tag_font = th.font(m['tag'], 'semibold', mono=True)
        if style == 'tactical':
            title_font = th.font(m['title'] * 1.08, 'bold', cond='full',
                                 caps=True, ls=2)
        else:
            title_font = th.font(m['title'], 'semibold')
        sub_font = th.font(m['sub'])
        head, tail = split_place(k)
        tag_h = m['sub_lh'] * 0.82
        sub_x = left + m['tile'] + m['tgap'] + (tag_h + 4 if show_icons else 0)
        title_lines = wrap(head, title_font, W - (left + m['tile'] + m['tgap']) - pad)
        sub_lines = wrap(tail, sub_font, W - sub_x - pad)
        chip_h = m['tag_lh'] + (3 if not_clean else 0)
        title_block = (chip_h + 3 + m['title_lh'] * len(title_lines) + 2
                       + m['sub_lh'] * len(sub_lines))
        head_h = max(m['tile'], title_block)
        y0 = m['y0'] + (3 if style == 'tactical' else 0)
        text_y = y0 + (head_h - title_block) / 2
        tile_y = y0 + (head_h - m['tile']) / 2
        self.tile = QRectF(left, tile_y, m['tile'], m['tile'])
        pix_pad = (m['tile'] - m['pix']) / 2
        ops.append(('tile', self.tile))
        ops.append(('pix', QRectF(left + pix_pad, tile_y + pix_pad,
                                 m['pix'], m['pix']), k['id']))
        kind_text = k['type'].upper()
        ops.append(('text', left + m['tile'] + m['tgap'], text_y, kind_text,
                    tile_font, th.DIM, chip_h))
        x = (left + m['tile'] + m['tgap']
             + QFontMetricsF(tile_font).horizontalAdvance(kind_text) + 6)

        def chip(pos_x, text, color):
            width = QFontMetricsF(tag_font).horizontalAdvance(text) + m['chip_pad'] * 2
            ops.append(('chip', QRectF(pos_x, text_y + 0.5, width, chip_h - 1),
                        text, tag_font, color))
            return pos_x + width + 4

        if not_clean:
            x = chip(x, rarity_label, self.rarity)
        else:
            ops.append(('text', x, text_y, rarity_label, tag_font, self.rarity, chip_h))
            x += QFontMetricsF(tag_font).horizontalAdvance(rarity_label) + 8
        usb = usb_points(k)
        if usb:
            if not_clean:
                chip(x, f'USB+{usb}', th.BLUE)
            else:
                ops.append(('text', x, text_y, f'USB+{usb}', tag_font, th.BLUE, chip_h))
        y = text_y + chip_h + 3
        for line in title_lines:
            ops.append(('text', left + m['tile'] + m['tgap'], y, line,
                        title_font, th.TEXT, m['title_lh']))
            y += m['title_lh']
        y += 2
        if show_icons:
            ops.append(('icon', k.get('sub_icon', 'pin'), QRectF(
                left + m['tile'] + m['tgap'],
                y + (m['sub_lh'] - tag_h) / 2, tag_h, tag_h), th.DIM))
        for line in sub_lines:
            ops.append(('text', sub_x, y, line, sub_font, th.DIM, m['sub_lh']))
            y += m['sub_lh']
        band_bottom = y0 + head_h
        self.band = None
        if style == 'tactical':
            self.band = band_bottom + m['gap_head'] * 0.8
            y = self.band + m['gap_head'] * 0.9
        else:
            y = band_bottom + m['gap_head']
        hl_h = m['hl_lh'] * 0.88
        hx = left
        if show_icons:
            ops.append(('icon', 'trend', QRectF(
                left, y + (m['hl_lh'] - hl_h) / 2, hl_h, hl_h), th.DIM))
            hx = left + hl_h + 5
        ops.append(('text', hx, y, k.get('haul_label', 'Typical haul'),
                    th.font(m['hl']), th.DIM, m['hl_lh']))
        conf = CONF.get(k['haul_conf'], k['haul_conf'])
        if conf:
            conf_font = th.font(m['tag'], mono=True)
            if not_clean:
                cw = (QFontMetricsF(conf_font).horizontalAdvance(conf)
                      + m['chip_pad'] * 2)
                ops.append(('ochip', QRectF(W - pad - cw, y + 0.5, cw,
                                            m['hl_lh'] - 1), conf, conf_font, th.MUTE))
            else:
                ops.append(('rtext', W - pad, y, conf, conf_font, th.MUTE, m['hl_lh']))
        y += m['hl_gap'] + (2 if not_clean else 0)
        if k.get('haul'):
            ops.append(('text', left, y, haul_text(k),
                        th.font(m['haul'], 'bold'), ACCENT, m['haul_lh']))
        else:
            ops.append(('text', left, y, k.get('haul_none', 'unknown'),
                        th.font(m['haul'] * 0.62, 'semibold'), th.MUTE, m['haul_lh']))
        y += m['haul_lh']
        if k.get('haul_sub'):
            ops.append(('text', left, y, k['haul_sub'],
                        th.font(m['net'], 'semibold'), th.TEXT, m['net_lh']))
            y += m['net_lh']
        drills = k.get('drills', 0)
        if drills and show_flag('net'):
            drill_cost = drills * MINI_DRILL
            text = (f'{money(k["haul"][0] - drill_cost)} \u2013 '
                    f'{money(k["haul"][1] - drill_cost)} after {drills} Mini Drill'
                    f'{"s" if drills > 1 else ""}')
            ops.append(('text', left, y, text, th.font(m['net']), th.DIM, m['net_lh']))
            y += m['net_lh']
        y += m['pad']
        sections = [(k.get('inside_title', 'Inside'), k['inside'], 'normal')]
        if show_flag('bring'):
            sections.append(('Bring', k['bring'], 'accent'))
        if show_flag('sometimes'):
            sections.append(('Sometimes also', k['sometimes'], 'muted'))
        if show_flag('also_here') and k.get('also_here'):
            sections.append(('Also in this building', [k['also_here']], 'muted'))
        sections = [s for s in sections if s[1]]
        notes = k['notes'] if show_flag('notes') else []
        if sections or notes:
            ops.append(('hline', y))
            y += 1 + m['pad']
            sec_font = th.font(
                m['h'] * (0.9 if not_clean else 1), 'semibold',
                caps=not_clean, ls=(8 if not_clean else None))
            item_font = th.font(m['item'])
            head_lh = m['h_lh'] * 0.9
            indent = head_lh + 5 if show_icons else m['indent']
            first = True
            for title, items, tone in sections:
                if not first:
                    y += m['sec_gap']
                first = False
                tone_color = ACCENT if tone == 'accent' else th.DIM
                tx = left
                if show_icons:
                    ops.append(('icon', SECTION_ICONS.get(title, 'info'), QRectF(
                        left, y + (m['h_lh'] - head_lh) / 2, head_lh, head_lh),
                        tone_color))
                    tx = left + indent
                ops.append(('text', tx, y, title, sec_font, tone_color, m['h_lh']))
                y += m['h_lh'] + 2
                if items is k['inside']:
                    for star in k.get('star', []):
                        star_color = th.RARITY.get(star.get('rarity'), (ACCENT,))[0]
                        star_font = th.font(m['item'], 'bold')
                        star_line_font = th.font(m['net'], 'semibold')
                        wrap_w = W - left - indent - pad - 4
                        name_lines = wrap(star['name'], star_font, wrap_w)
                        line_lines = (wrap(star['line'], star_line_font, wrap_w)
                                      if star.get('line') else [])
                        sh = (len(name_lines) * m['item_lh']
                              + len(line_lines) * m['net_lh'] + 6)
                        ops.append(('band', QRectF(left - 5, y - 1,
                                                   W - pad - left + 10, sh),
                                    star_color))
                        bullet = m['bullet'] + 1
                        bx = (left + (head_lh - bullet) / 2 if show_icons else left)
                        ops.append(('sq', QRectF(
                            bx, y + 2 + m['item_lh'] / 2 - bullet / 2,
                            bullet, bullet), star_color))
                        wy = y + 2
                        for line in name_lines:
                            ops.append(('text', left + indent, wy, line,
                                        star_font, star_color, m['item_lh']))
                            wy += m['item_lh']
                        for line in line_lines:
                            ops.append(('text', left + indent, wy, line,
                                        star_line_font, th.TEXT, m['net_lh']))
                            wy += m['net_lh']
                        y += sh + 3
                for item in items:
                    if tone == 'accent':
                        sq_color = ACCENT
                    elif tone == 'muted':
                        sq_color = '#4E525A'
                    else:
                        sq_color = '#9DA1A9'
                    if tone == 'accent':
                        text_color = 'ACCENT_SOFT'
                    elif tone == 'muted':
                        text_color = th.DIM
                    else:
                        text_color = th.TEXT
                    item_lines = wrap(item, item_font, W - left - indent - pad)
                    bullet = m['bullet']
                    bx = (left + (head_lh - bullet) / 2 if show_icons else left)
                    ops.append(('sq', QRectF(
                        bx, y + m['item_lh'] / 2 - bullet / 2,
                        bullet, bullet), sq_color))
                    for line in item_lines:
                        ops.append(('text', left + indent, y, line, item_font,
                                    text_color, m['item_lh']))
                        y += m['item_lh']
            if notes:
                y += m['sec_gap'] if sections else 0
                note_font = th.font(m['note'])
                nx = left + indent if show_icons else left
                if show_icons:
                    nw = m['note_lh'] * 0.85
                    ops.append(('icon', 'info', QRectF(
                        left + (head_lh - nw) / 2,
                        y + (m['note_lh'] - nw) / 2, nw, nw), th.MUTE))
                for note in notes:
                    for line in wrap(note, note_font, W - nx - pad):
                        ops.append(('text', nx, y, line, note_font, th.MUTE,
                                    m['note_lh']))
                        y += m['note_lh']
                    y += 2
                y -= 2
            y += m['pad'] + 2
        self.footer = None
        if show_flag('sell') and k.get('footer', True):
            foot_h = m['foot'] + (4 if not_clean else 0)
            fy = y + (foot_h - m['foot_lh']) / 2
            self.footer = (y, foot_h)
            use_it, mult = verdict(k)
            foot_font = th.font(m['foot_l'])
            foot_val_font = th.font(m['foot_v'], 'semibold')
            verdict_font = th.font(m['foot_vd'], 'bold', ls=4)
            foot_mono_font = th.font(m['foot_m'], mono=True)
            if use_it:
                word = k.get('use_word', 'USE IT')
            elif use_it is not None:
                word = 'SELL IT'
            else:
                word = k.get('no_verdict_word')
            verdict_color = th.GREEN if use_it else ACCENT
            ficon = m['ficon']
            right = W - pad
            pill = None
            if word:
                if not_clean:
                    pill_w = (m['pill_pad'] * 2
                              + QFontMetricsF(verdict_font).horizontalAdvance(word)
                              + (ficon + 4 if show_icons else 0))
                    pill_h = m['pill_h']
                    pill = QRectF(right - pill_w, y + (foot_h - pill_h) / 2,
                                  pill_w, pill_h)
                    right -= pill_w + 7
                else:
                    right -= QFontMetricsF(verdict_font).horizontalAdvance(word) + 7
            sell_x = left + (ficon + 5 if show_icons else 0)
            sell_gap = QFontMetricsF(foot_font).horizontalAdvance('Sell') + 6

            def sell_text_x(t):
                return sell_x + sell_gap + QFontMetricsF(foot_val_font).horizontalAdvance(t)

            sell_lbl = sell_text(k)
            mult_text = f'~{mult}\u00d7 sell' if use_it else None
            candidates = ([f'~{mult}\u00d7 sell', f'{mult}\u00d7']
                          if use_it and not k.get('no_mult') else [None])
            for mult_text in candidates:
                mw = (QFontMetricsF(foot_mono_font).horizontalAdvance(mult_text) + 8
                      if mult_text else 0)
                if sell_text_x(sell_lbl) + 8 <= right - mw:
                    break
                if sell_text_x(sell_short(k)) + 8 <= right - mw:
                    sell_lbl = sell_short(k)
                    break
            else:
                mult_text = None
                if sell_text_x(sell_lbl) + 8 > right:
                    sell_lbl = sell_short(k)
            if show_icons:
                ops.append(('icon', 'tag', QRectF(
                    left, y + (foot_h - ficon) / 2, ficon, ficon), th.DIM))
            ops.append(('text', sell_x, fy, 'Sell', foot_font, th.DIM, m['foot_lh']))
            ops.append(('text', sell_x + sell_gap, fy, sell_lbl, foot_val_font,
                        th.TEXT, m['foot_lh']))
            if mult_text:
                ops.append(('rtext', right, fy, mult_text, foot_mono_font,
                            th.MUTE, m['foot_lh']))
            if pill is not None:
                icon = ('check' if use_it else 'tag') if show_icons else None
                ops.append(('pill', pill, word, verdict_font, verdict_color,
                            icon, ficon))
            elif word:
                ops.append(('rtext', W - pad, fy, word, verdict_font,
                            verdict_color, m['foot_lh']))
            y += foot_h
        self.h = math.ceil(y)
        self.ops = ops

    def paint_shadow(self, p):
        th.shadow(p, QRectF(0, 0, self.w, self.h), th.hud_radius(self.h))

    def paint(self, p, accent=None):
        base = accent
        accent_color = base if base else th.accent()
        soft = QColor(accent_color).lighter(135)
        soft.setAlphaF(0.95)
        width = self.w
        height = self.h
        style = self.style
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        rect = QRectF(0.5, 0.5, width - 1, height - 1)
        if self.edge == ACCENT:
            edge = QColor(accent_color)
        else:
            edge = QColor(self.edge)

        def color(c):
            if c == ACCENT:
                return accent_color
            if c == 'ACCENT_SOFT':
                return soft
            return QColor(c)

        path = th.panel_bg(p, rect, self.flat)
        p.save()
        p.setClipPath(path)
        if style == 'tactical' and self.band:
            band_rect = QRectF(0, 0, width, self.band)
            grad = QLinearGradient(0, 0, 0, self.band)
            grad.setColorAt(0, _alpha(edge, 0.22))
            grad.setColorAt(1, _alpha(edge, 0.03))
            p.fillRect(band_rect, grad)
            p.save()
            p.setClipRect(band_rect)
            p.setPen(QPen(_alpha(edge, 0.07), 2))
            band_h = int(self.band)
            for x in range(-band_h, int(width) + band_h, 9):
                p.drawLine(QPointF(x, band_h), QPointF(x + band_h, 0))
            p.restore()
            p.fillRect(QRectF(0, self.band, width, 1), _alpha(edge, 0.35))
        elif style == 'glass':
            th.glow(p, self.tile.center(), self.tile.width() * 1.9, edge, 0.3)
        if self.footer:
            fy, fh = self.footer
            p.fillRect(QRectF(0, fy, width, fh + 2),
                       QColor(255, 255, 255, 9 if style != 'glass' else 6))
            if style == 'glass':
                p.fillRect(QRectF(0, fy, width, 1), QColor(255, 255, 255, 22))
            else:
                p.fillRect(QRectF(0, fy, width, 1), QColor(th.LINE))
        th.panel_edge(
            p, rect, edge, 'top' if style == 'tactical' else 'left',
            grad=(self.edge == ACCENT and base is None))
        for op in self.ops:
            kind = op[0]
            if kind == 'tile':
                tr = op[1].adjusted(0.5, 0.5, -0.5, -0.5)
                rad = min(th.hud_radius(), 5.0)
                if style == 'tactical':
                    grad = QRadialGradient(tr.center(), tr.width() * 0.75)
                    grad.setColorAt(0, _alpha(edge, 0.3))
                    grad.setColorAt(1, _alpha(edge, 0.06))
                    p.setBrush(grad)
                    p.setPen(QPen(_alpha(edge, 0.55), 1))
                elif style == 'glass':
                    p.setBrush(QColor(255, 255, 255, 14))
                    p.setPen(QPen(QColor(255, 255, 255, 34), 1))
                else:
                    p.setBrush(QColor('#16171B'))
                    p.setPen(QPen(QColor(th.LINE), 1))
                    rad = 2
                p.drawRoundedRect(tr, rad, rad)
            elif kind == 'pix':
                pm = key_pixmap(op[2])
                if pm.isNull():
                    continue
                pr = op[1]
                scale = min(pr.width() / pm.width(), pr.height() / pm.height())
                dw = pm.width() * scale
                dh = pm.height() * scale
                p.drawPixmap(
                    QRectF(pr.center().x() - dw / 2, pr.center().y() - dh / 2,
                           dw, dh),
                    pm, QRectF(pm.rect()))
            elif kind == 'hline':
                if style == 'glass':
                    p.fillRect(QRectF(0, op[1], width, 1), QColor(255, 255, 255, 20))
                else:
                    p.fillRect(QRectF(0, op[1], width, 1), QColor(th.LINE))
            elif kind == 'sq':
                p.fillRect(op[1], color(op[2]))
            elif kind == 'band':
                band_color = color(op[2])
                p.setPen(Qt.NoPen)
                p.setBrush(_alpha(band_color, 0.15))
                p.drawRoundedRect(op[1], 3, 3)
                br = op[1]
                p.fillRect(QRectF(br.x(), br.y() + 2, 2, br.height() - 4),
                           _alpha(band_color, 0.9))
            elif kind == 'icon':
                icons.draw(p, op[1], op[2], color(op[3]))
            elif kind in ('chip', 'ochip'):
                _, cr, text, font, c = op
                c = color(c)
                if kind == 'chip':
                    p.setPen(Qt.NoPen)
                    p.setBrush(_alpha(c, 0.17))
                else:
                    p.setPen(QPen(_alpha(c, 0.55), 1))
                    p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(cr.adjusted(0.5, 0.5, -0.5, -0.5), 2.5, 2.5)
                _text(p, cr.x() + (cr.width()
                                   - QFontMetricsF(font).horizontalAdvance(text)) / 2,
                      cr.y(), text, font, c, cr.height())
            elif kind == 'pill':
                _, pr, text, font, c, icon, isize = op
                c = color(c)
                rad = min(pr.height() / 2, max(3.0, th.hud_radius()))
                p.setPen(QPen(_alpha(c, 0.6), 1))
                p.setBrush(_alpha(c, 0.16))
                p.drawRoundedRect(pr.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
                tx = pr.x() + (pr.width()
                               - QFontMetricsF(font).horizontalAdvance(text)
                               - (isize + 4 if icon else 0)) / 2
                if icon:
                    icons.draw(p, icon, QRectF(
                        tx, pr.center().y() - isize / 2, isize, isize), c, 2.6)
                    tx += isize + 4
                _text(p, tx, pr.y(), text, font, c, pr.height())
            elif kind in ('text', 'rtext'):
                _, tx, ty, text, font, c, lh = op
                adv = QFontMetricsF(font).horizontalAdvance(text)
                if kind == 'rtext':
                    tx -= adv
                if c == ACCENT and base is None and th.is_gradient():
                    _text(p, tx, ty, text, font,
                          th.accent_pen(QRectF(tx, ty, adv, lh)), lh)
                else:
                    _text(p, tx, ty, text, font, color(c), lh)
        p.restore()
        th.panel_border(p, path, self.flat)


def _text(p, x, y, text, f, color, lh):
    fm = QFontMetricsF(f)
    baseline = (y + (lh - (fm.ascent() + fm.descent())) / 2
                + fm.ascent())
    p.setFont(f)
    p.setPen(color)
    p.drawText(QPointF(x, baseline), lang.T(text))
