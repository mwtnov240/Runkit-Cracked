import math
import time
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QColor, QFont, QPainterPath, QPen, QBrush, QLinearGradient, QRadialGradient, QGradient

WIN = '#0E0F12'
SIDE = '#0A0B0D'
FIELD = '#17181C'
HOVER = '#1E1F24'
LINE = '#24262C'
LINE2 = '#30323A'
TILE = '#111216'
TILE_HI = '#131418'
SEL = '#17181D'
TEXT = '#E4E5E8'
DIM = '#8B8F98'
MUTE = '#575B64'
GREEN = '#5BD68A'
RED = '#EF5350'
AMBER = '#FFB340'
BLUE = '#5AA9FF'
BRAND_RED = '#FF1F4B'
BRAND_VIOLET = '#8A2FD6'
BRAND_BLUE = '#1A63FF'
ACCENTS = [BRAND_RED, BRAND_BLUE, '#FFC83D', '#FF8A1F', '#5BD68A', '#A47BFF']
PRESETS = ['#FFC83D', '#FF8A1F', '#F0545F', '#FF5FA2', '#A47BFF', '#7C6CFF', '#5AA9FF', '#36C6F4', '#5BD6C8', '#5BD68A', '#C6F432', '#E4E5E8']
GRADIENTS = [('Siren', BRAND_RED, BRAND_BLUE), ('Sunset', '#FFB340', '#F0545F'), ('Ocean', '#36C6F4', '#7C6CFF'), ('Candy', '#FF5FA2', '#A47BFF'), ('Toxic', '#C6F432', '#2FD36B'), ('Ice', '#E4F4FF', '#5AA9FF')]
RARITY = {'uncommon': ('#6CCB5F', 'UNCOMMON'), 'epic': ('#A47BFF', 'EPIC'), 'legendary': ('#F2A93B', 'LEGENDARY'), 'exotic': ('#F0545F', 'EXOTIC')}
_accent = QColor(BRAND_RED)
_accent2 = QColor(BRAND_BLUE)
_anim = False
_rainbow = False
RAINBOW_S = 0.64
RAINBOW_V = 1.0
ANIM_SPEEDS = {'slow': 12.0, 'normal': 7.0, 'fast': 4.0}
_period = ANIM_SPEEDS['normal']
_t0 = time.monotonic()

def animated():
    return _anim

def phase():
    """0..1, once round every animation period (seconds)."""
    return (time.monotonic() - _t0) / _period % 1.0

def _mix(a, b, f):
    return QColor.fromRgbF(a.redF() + (b.redF() - a.redF()) * f, a.greenF() + (b.greenF() - a.greenF()) * f, a.blueF() + (b.blueF() - a.blueF()) * f, 1.0)

def _hue(off=0.0, at=None):
    """A rainbow colour: the wheel turns once a period; off shifts round it (0..1)."""
    return QColor.fromHsvF(((phase() if at is None else at) + off) % 1.0, RAINBOW_S, RAINBOW_V)

def rainbow():
    return _rainbow

def _drift():
    """0..1..0 smoothly over one period: how far the accent has drifted from its start colour to its end."""
    return 0.5 - 0.5 * math.cos(2 * math.pi * phase())

def accent():
    """The accent as one colour (a gradient's start): text, outlines and tints use this. Animated, it drifts
slowly between the gradient's two colours."""
    if _rainbow:
        return _hue()
    if _anim and _accent2 is not None:
        return _mix(_accent, _accent2, _drift())
    return QColor(_accent)

def accent_end():
    if _rainbow:
        return _hue(1 / 3)
    if _anim and _accent2 is not None:
        return _mix(_accent2, _accent, _drift())
    return QColor(_accent2) if _accent2 is not None else QColor(_accent)

def is_gradient():
    return _accent2 is not None

def set_accent(h, end=None, anim=False, rainbow=False):
    global _accent, _rainbow, _accent2, _anim
    _accent = QColor(h)
    _rainbow = bool(rainbow)
    if _rainbow:
        end = end or QColor.fromHsvF(1 / 3, RAINBOW_S, RAINBOW_V).name()
        anim = True
    _accent2 = QColor(end) if end else None
    _anim = bool(anim and end)

def apply_accent(cfg):
    global _period
    mode = cfg.get('accent_mode')
    _period = ANIM_SPEEDS.get(cfg.get('accent_speed'), ANIM_SPEEDS['normal'])
    set_accent(
        cfg.get('accent', '#FFC83D'),
        cfg.get('accent2') if mode in ('gradient', 'animated') else None,
        mode == 'animated',
        mode == 'rainbow',
    )

def accent_brush(rect, along=None):
    """What accent fills paint with: the solid colour, or the gradient running along the shape's long side
(a tall bar fades top to bottom, a wide one left to right). along='h' or 'v' forces a direction."""
    if _accent2 is None:
        return QBrush(QColor(_accent))
    r = QRectF(rect)
    vertical = r.height() > r.width() if along is None else along == 'v'
    if _rainbow:
        n = max(r.height() if vertical else r.width(), 360.0)
        off = phase() * n
        if vertical:
            a, b = QPointF(r.x(), r.y() - off), QPointF(r.x(), r.y() - off + n)
        else:
            a, b = QPointF(r.x() - off, r.y()), QPointF(r.x() - off + n, r.y())
        g = QLinearGradient(a, b)
        g.setSpread(QGradient.RepeatSpread)
        for k in range(7):
            g.setColorAt(k / 6, QColor.fromHsvF(k / 6 % 1.0, RAINBOW_S, RAINBOW_V))
        return QBrush(g)
    if _anim:
        n = max(r.height() if vertical else r.width(), 240.0)
        off = phase() * n
        if vertical:
            a, b = QPointF(r.x(), r.y() - off), QPointF(r.x(), r.y() - off + n)
        else:
            a, b = QPointF(r.x() - off, r.y()), QPointF(r.x() - off + n, r.y())
        g = QLinearGradient(a, b)
        g.setSpread(QGradient.RepeatSpread)
        g.setColorAt(0, _accent)
        g.setColorAt(0.5, _accent2)
        g.setColorAt(1, _accent)
        return QBrush(g)
    g = QLinearGradient(r.topLeft(), r.bottomLeft() if vertical else r.topRight())
    g.setColorAt(0, _accent)
    g.setColorAt(1, _accent2)
    return QBrush(g)

def anim_glow(p, path, rect, alpha=0.14, colors=None):
    """Animated mode: two soft glows of the accent colours drifting slowly inside a shape (the menu window, a
HUD panel). Nothing when the accent isn't animated."""
    if not _anim:
        return
    r = QRectF(rect)
    t = 2 * math.pi * phase()
    c1, c2 = colors or ((_hue(), _hue(0.5)) if _rainbow else (QColor(_accent), QColor(_accent2 or _accent)))
    rad = max(r.width(), r.height()) * 0.75
    spots = (
        (0.22 + 0.22 * math.sin(t), 0.25 + 0.18 * math.cos(t), c1),
        (0.78 - 0.22 * math.sin(t + 1.3), 0.78 - 0.18 * math.cos(t + 1.3), c2),
    )
    p.save()
    p.setClipPath(path)
    for fx, fy, c in spots:
        g = QRadialGradient(QPointF(r.x() + fx * r.width(), r.y() + fy * r.height()), rad)
        a, z = QColor(c), QColor(c)
        a.setAlphaF(alpha)
        z.setAlphaF(0.0)
        g.setColorAt(0, a)
        g.setColorAt(1, z)
        p.fillRect(r, g)
    p.restore()

def accent_pen(rect, width=1.0):
    return QPen(accent_brush(rect, 'h'), width)

def derive_theme(h):
    """A full dark menu palette from one picked colour: its hue and (capped) saturation, at the same
light steps as Charcoal. The window stays dark enough for the text, however bright the pick."""
    c = QColor(h)
    hue = max(0.0, c.hslHueF())
    sat = min(c.hslSaturationF(), 0.55) if c.hslHueF() >= 0 else 0.0
    base = min(max(c.lightnessF(), 0.035), 0.16)
    steps = dict(WIN=0, SIDE=-0.018, FIELD=0.037, HOVER=0.066, LINE=0.094, LINE2=0.145, TILE=0.013, TILE_HI=0.021, SEL=0.039)
    return {k: QColor.fromHslF(hue, sat, max(0.0, min(1.0, base + o))).name() for k, o in steps.items()}

def col(h, a=None):
    q = QColor(h)
    if a is not None:
        q.setAlphaF(a)
    return q

_fonts = {}
WEIGHTS = {'light': QFont.Light, 'regular': QFont.Normal, 'semibold': QFont.DemiBold, 'bold': QFont.Bold}

def font(px, weight='regular', mono=False, cond=False, ls=None, caps=False):
    key = (px, weight, mono, cond, ls, caps)
    f = _fonts.get(key)
    if f is None:
        f = QFont('Cascadia Mono' if mono else 'Bahnschrift')
        f.setPointSizeF(px * 0.75)
        f.setWeight(WEIGHTS[weight])
        if cond:
            f.setStretch(QFont.Condensed if cond == 'full' else QFont.SemiCondensed)
        if ls:
            f.setLetterSpacing(QFont.PercentageSpacing, 100 + ls)
        if caps:
            f.setCapitalization(QFont.AllUppercase)
        f.setHintingPreference(QFont.PreferVerticalHinting)
        _fonts[key] = f
    return QFont(f)

HUD = {'style': 'runkit', 'colors': 'rarity', 'corners': 'soft', 'opacity': 0.94, 'icons': True, 'shadow': True}
STYLES = ['runkit', 'tactical', 'clean', 'glass']
RADII = {'sharp': 1.5, 'soft': 6.0, 'round': 12.0}
SHADOW = 14

def set_hud(cfg):
    for k in HUD:
        v = cfg.get('hud_' + k)
        if v is not None:
            HUD[k] = v

def hud_layout():
    """The card layout the HUD style uses: RUNKIT lays cards out like Tactical."""
    return 'tactical' if HUD['style'] == 'runkit' else HUD['style']

def hud_radius(h=None):
    r = RADII.get(HUD['corners'], 6.0)
    return min(r, h / 2) if h else r

def shadow(p, r, rad):
    """Soft drop shadow under a panel; needs SHADOW px of room around it."""
    p.save()
    p.setPen(Qt.NoPen)
    for i in range(9, 0, -1):
        p.setBrush(QColor(0, 0, 0, 11))
        p.drawRoundedRect(r.adjusted(-i, -i + 4, i, i + 4), rad + i, rad + i)
    p.restore()

def panel_bg(p, r, flat=False, radius=None):
    """Fill a HUD panel's background for the current style; returns its outline path (for clipping)."""
    rad = hud_radius(r.height()) if radius is None else radius
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    a = 1.0 if flat else HUD['opacity']
    if HUD['style'] == 'glass':
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, col('#171920', a * 0.92))
        g.setColorAt(1, col('#0A0B0E', a * 0.92))
        p.fillPath(path, g)
        sheen = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + min(90.0, r.height())))
        sheen.setColorAt(0, QColor(255, 255, 255, 16))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, sheen)
    elif HUD['style'] == 'runkit':
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, col('#0E1224', a))
        g.setColorAt(1, col('#080A15', a))
        p.fillPath(path, g)
        p.save()
        p.setClipPath(path)
        siren_glow(p, r, 0.13 * a)
        p.restore()
    else:
        p.fillPath(path, col(WIN, a))
    anim_glow(p, path, r, 0.17 * a)
    return path

def panel_edge(p, r, color, side='left', grad=False):
    """The colored edge: a bar on the left or top, or a soft top glow line for glass. Call while clipped.
grad: the edge is the accent, so it follows a gradient accent."""
    c = QColor(color)
    grad = grad and _accent2 is not None
    if HUD['style'] == 'glass':
        g = QLinearGradient(r.topLeft(), r.topRight())
        c1, c2 = (accent(), accent_end()) if grad else (QColor(c), QColor(c))
        e1, e2 = QColor(c1), QColor(c2)
        e1.setAlphaF(0.0)
        e2.setAlphaF(0.0)
        c1.setAlphaF(0.9)
        c2.setAlphaF(0.9)
        g.setColorAt(0, e1)
        g.setColorAt(0.3, c1)
        g.setColorAt(0.7, c2)
        g.setColorAt(1, e2)
        p.fillRect(QRectF(r.x(), r.y(), r.width(), 1.5), g)
        return
    if HUD['style'] == 'runkit' and side == 'top':
        bar = QRectF(r.x() - 4, r.y(), r.width() * 0.62 + 4, 3)
        p.fillPath(slant(bar, 3), accent_brush(bar, 'h') if grad else QBrush(c))
        tail = QColor(c)
        tail.setAlphaF(0.28)
        p.fillRect(QRectF(r.x(), r.y(), r.width(), 1), tail)
        return
    bar = QRectF(r.x(), r.y(), r.width(), 3) if side == 'top' else QRectF(r.x(), r.y(), 3, r.height())
    p.fillRect(bar, accent_brush(bar) if grad else c)

def panel_border(p, path, flat=False):
    if HUD['style'] == 'glass':
        pen = QPen(QColor(255, 255, 255, 30), 1)
    elif HUD['style'] == 'runkit':
        pen = QPen(QColor('#252B48' if flat else '#2A3152'), 1)
    else:
        pen = QPen(QColor(LINE if flat else '#2E3037'), 1)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)

def glow(p, center, radius, color, alpha=0.3):
    c0, c1 = QColor(color), QColor(color)
    c0.setAlphaF(alpha)
    c1.setAlphaF(0.0)
    g = QRadialGradient(center, radius)
    g.setColorAt(0, c0)
    g.setColorAt(1, c1)
    p.fillRect(QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2), g)

PAGE_ICON = {'home': 'home', 'guide': 'bolt', 'cards': 'cards', 'browser': 'key', 'cargo': 'box', 'grow': 'sprout', 'bench': 'bench', 'launder': 'cash', 'raid': 'shield', 'states': 'globe', 'settings': 'gear'}
PAGE_COLOR = {'cards': '#A47BFF', 'browser': '#FFC83D', 'cargo': '#5AA9FF', 'grow': '#5BD68A', 'bench': '#FF8A1F', 'launder': '#2EC4B6', 'raid': '#FF5A5F', 'states': '#8C7CFF', 'settings': '#9AA0AA'}
THEMES = {'charcoal': dict(WIN='#0E0F12', SIDE='#0A0B0D', FIELD='#17181C', HOVER='#1E1F24', LINE='#24262C', LINE2='#30323A', TILE='#111216', TILE_HI='#131418', SEL='#17181D'), 'black': dict(WIN='#060607', SIDE='#000000', FIELD='#111113', HOVER='#19191C', LINE='#1C1D21', LINE2='#2A2B30', TILE='#0B0B0D', TILE_HI='#0F0F12', SEL='#131316'), 'slate': dict(WIN='#111720', SIDE='#0C1118', FIELD='#19212C', HOVER='#202A37', LINE='#222C39', LINE2='#2E3A4A', TILE='#141B25', TILE_HI='#18202B', SEL='#1B2430')}
EXTRA = dict(DIM='#8B8F98', MUTE='#575B64', SEG='#2A2C33', TRACK='#202227', BOX='#3A3C44', BOX_HI='#4A4D56', SLIDE='#2C2E35', KEYSEL='#221E12')
GLASS = dict(**{
    'DIM': '#A3A7B0',
    'MUTE': '#7B808A',
    'WIN': '#E6121419',
    'SIDE': '#30000000',
    'FIELD': '#1AFFFFFF',
    'HOVER': '#29FFFFFF',
    'LINE': '#1FFFFFFF',
    'LINE2': '#33FFFFFF',
    'TILE': '#0FFFFFFF',
    'TILE_HI': '#17FFFFFF',
    'SEL': '#1FFFFFFF',
    'SEG': '#33FFFFFF',
    'TRACK': '#26FFFFFF',
    'BOX': '#59FFFFFF',
    'BOX_HI': '#80FFFFFF',
    'SLIDE': '#33FFFFFF',
    'KEYSEL': '#38FFC83D',
})
GLASS_SOLID = dict(WIN='#16181E', SIDE='#111318', FIELD='#1E2128', HOVER='#282C34', LINE='#2B2E37', LINE2='#3A3E48', TILE='#191B21', TILE_HI='#1D2026', SEL='#22252C')
GLASS_TINT = 0.4
THEMES['glass'] = GLASS
THEMES['runkit'] = dict(**{
    'WIN': '#0A0D1A',
    'SIDE': '#070914',
    'FIELD': '#141A2C',
    'HOVER': '#1B2239',
    'LINE': '#1C2238',
    'LINE2': '#29304D',
    'TILE': '#0E1222',
    'TILE_HI': '#12172A',
    'SEL': '#171D34',
    'DIM': '#9095B0',
    'MUTE': '#5C627F',
    'SEG': '#252B45',
    'TRACK': '#1B2034',
    'BOX': '#363D5D',
    'BOX_HI': '#4B5378',
    'SLIDE': '#283051',
    'KEYSEL': '#2B1530',
})
globals().update(EXTRA)
MENU = {'theme': 'runkit', 'colors': 'colorful', 'corners': 'soft', 'sidebar': 'full', 'size': 'normal'}
MENU_RADIUS = {'sharp': 0.3, 'soft': 1.0, 'round': 1.7}
MENU_SIZES = {'normal': (860, 560), 'large': (1000, 650)}

def set_menu(cfg):
    """The F4 menu's own look: background theme, section colours, corners, sidebar, size."""
    for k in MENU:
        v = cfg.get('menu_' + k)
        if v is not None:
            MENU[k] = v
    globals().update(EXTRA)
    if MENU['theme'] == 'custom' and cfg.get('menu_bg'):
        globals().update(derive_theme(cfg['menu_bg']))
        return
    globals().update(THEMES.get(MENU['theme'], THEMES['charcoal']))

def glass():
    return MENU['theme'] == 'glass'

def brand():
    """The menu is in the RUNKIT brand theme."""
    return MENU['theme'] == 'runkit'

def siren_glow(p, rect, alpha=0.16):
    """The RK logo's backdrop: the accent glowing in from the top left and its gradient end from the bottom right.
Paints a rectangle: clip first."""
    w, h = rect.width(), rect.height()
    big = max(w, h)
    glow(p, QPointF(rect.x() + w * 0.04, rect.y() + h * 0.02), big * 0.62, accent(), alpha)
    glow(p, QPointF(rect.right() - w * 0.03, rect.bottom() - h * 0.02), big * 0.68, accent_end(), alpha * 1.15)

def slant(r, lean=None):
    """A parallelogram in r leaning forward like the logo's letters (the top is shifted right by lean)."""
    lean = r.height() * 0.32 if lean is None else lean
    path = QPainterPath()
    path.moveTo(r.x() + lean, r.y())
    path.lineTo(r.right(), r.y())
    path.lineTo(r.right() - lean, r.bottom())
    path.lineTo(r.x(), r.bottom())
    path.closeSubpath()
    return path

_mark = None

def mark():
    """The RK logo cut out of its background (assets/rk_mark.png), or a null pixmap when it isn't there."""
    global _mark
    if _mark is None:
        import os
        from PySide6.QtGui import QPixmap
        _mark = QPixmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'rk_mark.png'))
    return _mark

def draw_mark(p, x, y, h):
    """The RK mark h px tall with its top left at (x, y); returns its width (0 when there's no mark)."""
    pm = mark()
    if pm.isNull():
        return 0
    w = h * pm.width() / pm.height()
    p.drawPixmap(QRectF(x, y, w, h), pm, QRectF(pm.rect()))
    return w

def solid(name):
    """A theme colour for a window that can't see through: the glass stand-in while the menu is glass."""
    return GLASS_SOLID.get(name, globals()[name]) if glass() else globals()[name]

def qss(h):
    """A theme colour for a style sheet: '#AARRGGBB' becomes rgba() so see-through colours work there too."""
    c = QColor(h)
    if c.alpha() == 255:
        return h
    return f'rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})'

def glass_window(p, path, rect, backdrop=None, pos=None):
    """Fill the menu window as glass: the blurred screen behind it (backdrop = (pixmap, screen rect)), a dark tint,
and a soft light sheen at the top. Without a backdrop it's a dark smoky gradient."""
    p.save()
    p.setClipPath(path)
    g = QLinearGradient(rect.topLeft(), rect.bottomRight())
    g.setColorAt(0, QColor('#232733'))
    g.setColorAt(1, QColor('#0C0D12'))
    p.fillRect(rect, g)
    if backdrop is not None and pos is not None:
        pm, geo = backdrop
        p.drawPixmap(QPointF(geo.x() - pos.x(), geo.y() - pos.y()), pm)
    tint = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    tint.setColorAt(0, col('#0D0F15', GLASS_TINT))
    tint.setColorAt(1, col('#07080C', GLASS_TINT + 0.1))
    p.fillRect(rect, tint)
    sheen = QLinearGradient(rect.topLeft(), QPointF(rect.x() + rect.width() * 0.35, rect.y() + 220))
    sheen.setColorAt(0, QColor(255, 255, 255, 22))
    sheen.setColorAt(1, QColor(255, 255, 255, 0))
    p.fillRect(rect, sheen)
    p.restore()

def dialog_bg(p, r, rad):
    """A dialog's background: solid WIN, or for glass a solid smoky gradient with a light edge."""
    path = QPainterPath()
    path.addRoundedRect(r, rad, rad)
    if glass():
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor('#1E2129'))
        g.setColorAt(1, QColor('#121419'))
        p.fillPath(path, g)
        sheen = QLinearGradient(r.topLeft(), QPointF(r.x(), r.y() + 90))
        sheen.setColorAt(0, QColor(255, 255, 255, 14))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillPath(path, sheen)
        p.setPen(QPen(QColor(255, 255, 255, 46), 1))
    else:
        p.fillPath(path, QColor(WIN))
        p.setPen(QPen(QColor(LINE2), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)

def mr(r):
    """A menu corner radius, scaled by the corner setting."""
    return r * MENU_RADIUS.get(MENU['corners'], 1.0)

def page_color(pid):
    """Each menu section has its own colour (or all follow the accent); Home always follows the accent."""
    if MENU['colors'] == 'accent':
        return accent().name()
    return PAGE_COLOR.get(pid) or accent().name()

def app_qss():
    """Buttons, text boxes, dropdown lists, right-click menus and tooltips, in the current menu theme."""
    r = max(1, round(mr(3)))
    F, H, L2, T = qss(FIELD), qss(HOVER), qss(LINE2), qss(TILE)
    PF, PH, PL = solid('FIELD'), solid('HOVER'), solid('LINE2')
    edge = qss(BOX) if glass() else '#3A3C44'
    focus, picked = '#4A4D56', '#4A3F1C'
    if brand():
        a = accent()
        edge = f'rgba({a.red()},{a.green()},{a.blue()},150)'
        focus, picked = a.name(), '#3A1733'
    return (
        f'QPushButton{{background:{F};border:1px solid {L2};border-radius:{r}px;color:{TEXT};'
        f'padding:0 12px;}}QPushButton:hover{{background:{H};border-color:{edge};'
        f'}}QPushButton:pressed{{background:{T};}}QPushButton:disabled{{color:{MUTE};'
        f'border-color:{qss(LINE)};}}QPushButton#danger{{background:#3A1719;border-color:#6E2A2F;'
        f'color:#FF9A9E;}}QPushButton#danger:hover{{background:#4A1C1F;border-color:#8A3339;'
        f'color:#FFC2C4;}}QLineEdit{{background:{F};border:1px solid {L2};border-radius:{r}px;'
        f'color:{TEXT};padding:0 5px;selection-background-color:{picked};}}'
        f'QLineEdit:focus{{border-color:{focus};}}'
        f'QComboBox QAbstractItemView{{background:{PF};color:{TEXT};border:1px solid {PL};'
        f'selection-background-color:{PH};selection-color:{TEXT};outline:0;padding:2px;}}'
        f'QMenu{{background:{PF};color:{TEXT};border:1px solid {PL};padding:4px;}}'
        f'QMenu::item{{padding:5px 18px;}}QMenu::item:selected{{background:{PH};}}'
        f'QMenu::item:disabled{{color:{MUTE};}}QMenu::separator{{height:1px;background:{PL};'
        f'margin:4px 6px;}}QToolTip{{background:{PF};color:{TEXT};border:1px solid {PL};'
        f'padding:6px 8px;}}QScrollBar:vertical{{background:transparent;width:6px;margin:0;}}'
        f'QScrollBar::handle:vertical{{background:{L2};border-radius:3px;min-height:30px;}}'
        f'QScrollBar::handle:vertical:hover{{background:#4A4D56;}}'
        f'QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{{height:0;}}'
        f'QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{{background:transparent;}}'
    )
