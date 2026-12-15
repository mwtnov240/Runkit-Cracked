"""Small line icons drawn in a 24-unit box, so they stay sharp at any card size."""

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainterPath, QPen, QColor

def _pin(p):
    p.moveTo(12, 21.5)
    p.cubicTo(12, 21.5, 4.5, 15.2, 4.5, 9.5)
    p.arcTo(QRectF(4.5, 2, 15, 15), 180, -180)
    p.cubicTo(19.5, 15.2, 12, 21.5, 12, 21.5)
    p.addEllipse(QRectF(9.4, 6.9, 5.2, 5.2))

def _clock(p):
    p.addEllipse(QRectF(3, 3, 18, 18))
    p.moveTo(12, 7.5)
    p.lineTo(12, 12)
    p.lineTo(15.2, 14)

def _box(p):
    p.moveTo(12, 2.8)
    for x, y in ((20.5, 7.4), (20.5, 16.6), (12, 21.2), (3.5, 16.6), (3.5, 7.4)):
        p.lineTo(x, y)
    p.closeSubpath()
    p.moveTo(3.5, 7.4)
    p.lineTo(12, 12)
    p.lineTo(20.5, 7.4)
    p.moveTo(12, 12)
    p.lineTo(12, 21.2)

def _bag(p):
    p.addRoundedRect(QRectF(3.5, 8, 17, 12.5), 2.5, 2.5)
    p.moveTo(8.5, 8)
    p.lineTo(8.5, 6.2)
    p.cubicTo(8.5, 3.6, 15.5, 3.6, 15.5, 6.2)
    p.lineTo(15.5, 8)
    p.moveTo(3.5, 13.2)
    p.lineTo(20.5, 13.2)

def _plus(p):
    p.addEllipse(QRectF(3, 3, 18, 18))
    p.moveTo(12, 8)
    p.lineTo(12, 16)
    p.moveTo(8, 12)
    p.lineTo(16, 12)

def _building(p):
    p.addRoundedRect(QRectF(5, 3, 14, 18.5), 1.5, 1.5)
    for x in (9, 14):
        for y in (7.5, 11.5):
            p.moveTo(x, y)
            p.lineTo(x + 1, y)
    p.moveTo(10.5, 21.5)
    p.lineTo(10.5, 17)
    p.lineTo(13.5, 17)
    p.lineTo(13.5, 21.5)

def _info(p):
    p.addEllipse(QRectF(3, 3, 18, 18))
    p.moveTo(12, 11)
    p.lineTo(12, 16.5)
    p.moveTo(12, 7.7)
    p.lineTo(12, 7.8)

def _tag(p):
    p.moveTo(3, 4.5)
    p.lineTo(11.5, 4.5)
    p.lineTo(20.5, 13.5)
    p.lineTo(13.5, 20.5)
    p.lineTo(3, 10)
    p.closeSubpath()
    p.moveTo(7.5, 8.6)
    p.lineTo(7.6, 8.6)

def _check(p):
    p.moveTo(5, 12.5)
    p.lineTo(10, 17.5)
    p.lineTo(19.5, 7)

def _trend(p):
    p.moveTo(3, 17)
    p.lineTo(9, 11)
    p.lineTo(13, 15)
    p.lineTo(21, 7)
    p.moveTo(15, 7)
    p.lineTo(21, 7)
    p.lineTo(21, 13)

def _lock(p):
    p.addRoundedRect(QRectF(5, 11, 14, 10), 2, 2)
    p.moveTo(8, 11)
    p.lineTo(8, 8)
    p.cubicTo(8, 3.2, 16, 3.2, 16, 8)
    p.lineTo(16, 11)

def _bolt(p):
    p.moveTo(13, 2.5)
    for x, y in ((4.5, 13.5), (11.5, 13.5), (10.5, 21.5), (19.5, 10.5), (12.5, 10.5)):
        p.lineTo(x, y)
    p.closeSubpath()

def _leaf(p):
    p.moveTo(5, 19)
    p.cubicTo(5, 10, 10, 4.5, 20, 4)
    p.cubicTo(19.5, 14, 14, 19, 5, 19)
    p.closeSubpath()
    p.moveTo(5, 19)
    p.lineTo(13, 11)

def _flask(p):
    p.moveTo(9.5, 3)
    p.lineTo(9.5, 9)
    p.lineTo(4.5, 18.5)
    p.cubicTo(3.8, 19.8, 4.6, 21, 6, 21)
    p.lineTo(18, 21)
    p.cubicTo(19.4, 21, 20.2, 19.8, 19.5, 18.5)
    p.lineTo(14.5, 9)
    p.lineTo(14.5, 3)
    p.moveTo(8, 3)
    p.lineTo(16, 3)
    p.moveTo(7, 15)
    p.lineTo(17, 15)

def _hand(p):
    p.moveTo(4, 14)
    p.lineTo(9, 14)
    p.lineTo(13, 11)
    p.cubicTo(14.2, 10.2, 15.6, 11.6, 14.6, 12.8)
    p.lineTo(12.5, 15)
    p.lineTo(17.5, 15)
    p.lineTo(20, 12.5)
    p.moveTo(4, 19.5)
    p.lineTo(15, 19.5)
    p.lineTo(21, 15)

def _home(p):
    p.moveTo(3.5, 11.2)
    p.lineTo(12, 3.8)
    p.lineTo(20.5, 11.2)
    p.moveTo(6, 9.2)
    p.lineTo(6, 20)
    p.lineTo(18, 20)
    p.lineTo(18, 9.2)
    p.moveTo(10, 20)
    p.lineTo(10, 14.5)
    p.lineTo(14, 14.5)
    p.lineTo(14, 20)

def _key(p):
    p.addEllipse(QRectF(2.5, 7.5, 9, 9))
    p.moveTo(11.5, 12)
    p.lineTo(21, 12)
    p.moveTo(18.2, 12)
    p.lineTo(18.2, 15.6)
    p.moveTo(15, 12)
    p.lineTo(15, 14.6)
    p.moveTo(6.6, 12)
    p.lineTo(7.4, 12)

def _cards(p):
    p.addRoundedRect(QRectF(3.5, 7, 13.5, 14), 2, 2)
    p.moveTo(7, 7)
    p.lineTo(7, 5.5)
    p.quadTo(7, 3.5, 9, 3.5)
    p.lineTo(18.5, 3.5)
    p.quadTo(20.5, 3.5, 20.5, 5.5)
    p.lineTo(20.5, 15.5)
    p.quadTo(20.5, 17.5, 18.5, 17.5)
    p.lineTo(17, 17.5)
    p.moveTo(6.5, 12)
    p.lineTo(13.5, 12)
    p.moveTo(6.5, 15.5)
    p.lineTo(11, 15.5)

def _sprout(p):
    p.moveTo(12, 20.5)
    p.lineTo(12, 11)
    p.moveTo(12, 13.5)
    p.cubicTo(12, 9, 8.8, 6.5, 4, 6.5)
    p.cubicTo(4, 11, 7.2, 13.5, 12, 13.5)
    p.moveTo(12, 11)
    p.cubicTo(12, 6.2, 15, 3.5, 20, 3.5)
    p.cubicTo(20, 8.3, 17, 11, 12, 11)
    p.moveTo(7, 20.5)
    p.lineTo(17, 20.5)

def _gear(p):
    import math
    pts = []
    for i in range(8):
        a = i * math.pi / 4
        for da, r in ((-0.36, 7.0), (-0.2, 9.6), (0.2, 9.6), (0.36, 7.0)):
            pts.append((12 + r * math.cos(a + da), 12 + r * math.sin(a + da)))
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    p.closeSubpath()
    p.addEllipse(QRectF(8.8, 8.8, 6.4, 6.4))

def _keyboard(p):
    p.addRoundedRect(QRectF(2.5, 6, 19, 12.5), 2, 2)
    for y in (9.6, 12.6):
        for x in (6, 9.3, 12.6, 15.9):
            p.moveTo(x, y)
            p.lineTo(x + 2.1, y)
    p.moveTo(8, 15.5)
    p.lineTo(16, 15.5)

def _bench(p):
    p.addRoundedRect(QRectF(2.5, 10.2, 19, 3.2), 1, 1)
    p.moveTo(5, 13.4)
    p.lineTo(5, 21)
    p.moveTo(19, 13.4)
    p.lineTo(19, 21)
    p.moveTo(5, 17.6)
    p.lineTo(19, 17.6)
    p.addRoundedRect(QRectF(8, 3.6, 8, 6.6), 1, 1)
    p.moveTo(8, 6.6)
    p.lineTo(16, 6.6)

def _globe(p):
    p.addEllipse(QPointF(12, 12), 9, 9)
    p.addEllipse(QPointF(12, 12), 4, 9)
    p.moveTo(3, 12)
    p.lineTo(21, 12)
    p.moveTo(4.6, 7.5)
    p.lineTo(19.4, 7.5)
    p.moveTo(4.6, 16.5)
    p.lineTo(19.4, 16.5)

def _cash(p):
    p.addRoundedRect(QRectF(2.5, 6.5, 19, 11), 1.6, 1.6)
    p.addEllipse(QPointF(12, 12), 2.6, 2.6)
    p.moveTo(5.5, 9.5)
    p.lineTo(7, 9.5)
    p.moveTo(17, 14.5)
    p.lineTo(18.5, 14.5)

def _shield(p):
    p.moveTo(12, 2.8)
    p.lineTo(19.5, 5.6)
    p.lineTo(19.5, 11)
    p.cubicTo(19.5, 15.8, 16.4, 19.2, 12, 21.2)
    p.cubicTo(7.6, 19.2, 4.5, 15.8, 4.5, 11)
    p.lineTo(4.5, 5.6)
    p.closeSubpath()
    p.moveTo(8.6, 12)
    p.lineTo(12, 9)
    p.lineTo(15.4, 12)
    p.moveTo(9.8, 11.2)
    p.lineTo(9.8, 15.2)
    p.lineTo(14.2, 15.2)
    p.lineTo(14.2, 11.2)

_SHAPES = {
    'pin': _pin,
    'clock': _clock,
    'box': _box,
    'bag': _bag,
    'plus': _plus,
    'building': _building,
    'info': _info,
    'tag': _tag,
    'check': _check,
    'trend': _trend,
    'lock': _lock,
    'bolt': _bolt,
    'leaf': _leaf,
    'flask': _flask,
    'hand': _hand,
    'home': _home,
    'key': _key,
    'cards': _cards,
    'sprout': _sprout,
    'gear': _gear,
    'keyboard': _keyboard,
    'bench': _bench,
    'cash': _cash,
    'globe': _globe,
    'shield': _shield,
}
_cache = {}

def path(name):
    if name not in _cache:
        p = QPainterPath()
        _SHAPES.get(name, _info)(p)
        _cache[name] = p
    return _cache[name]

def draw(p, name, rect, color, weight=2.0):
    """Stroke icon `name` into `rect` (square) with `color`; weight is in 24-unit space."""
    s = rect.width() / 24.0
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(s, s)
    pen = QPen(QColor(color), weight, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPath(path(name))
    p.restore()

NAMES = list(_SHAPES)
PLANT_COLOR = {'U': '#5BD68A', 'E': '#A47BFF', 'L': '#FFC83D'}

def _leaflet(length, width):
    lp = QPainterPath()
    lp.moveTo(0, 0)
    lp.cubicTo(width, -length * 0.35, width * 0.6, -length * 0.8, 0, -length)
    lp.cubicTo(-width * 0.6, -length * 0.8, -width, -length * 0.35, 0, 0)
    return lp

def _plant_shape():
    """A fan leaf (five leaflets) on a short stem, in 24-unit space; the pot is drawn separately."""
    from PySide6.QtGui import QTransform
    leaf = QPainterPath()
    for ang, ln, wd in ((0, 10.2, 2.5), (-34, 8.4, 2.2), (34, 8.4, 2.2), (-70, 6.2, 1.8), (70, 6.2, 1.8)):
        t = QTransform()
        t.translate(12, 14.2)
        t.rotate(ang)
        leaf.addPath(t.map(_leaflet(ln, wd)))
    leaf.addRect(QRectF(11.4, 13.6, 1.2, 3))
    return leaf.simplified()

_PLANT = None

def plant(p, rect, rarity, hot=False):
    """A plant tile in its rarity colour (green uncommon, purple epic, gold legendary), like the game's table slots.
rarity None draws an empty pot slot."""
    global _PLANT
    if _PLANT is None:
        _PLANT = _plant_shape()
    from PySide6.QtGui import QLinearGradient
    s = rect.width() / 24.0
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(s, s)
    box = QRectF(0.5, 0.5, 23, 23)
    if rarity is None:
        p.setPen(QPen(QColor('#3A3C44'), 1.2 / s * 0.9, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, 5, 5)
        p.restore()
        return
    c = QColor(PLANT_COLOR[rarity])
    g = QLinearGradient(0, 0, 0, 24)
    top, bot = QColor(c), QColor(c)
    top.setAlphaF(0.22 if not hot else 0.34)
    bot.setAlphaF(0.55 if not hot else 0.75)
    g.setColorAt(0, top)
    g.setColorAt(1, bot)
    edge = QColor(c)
    edge.setAlphaF(0.95)
    p.setPen(QPen(edge, 1.3))
    p.setBrush(g)
    p.drawRoundedRect(box, 5, 5)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#C8A57E'))
    pot = QPainterPath()
    pot.moveTo(7.6, 16.6)
    pot.lineTo(16.4, 16.6)
    pot.lineTo(15.4, 21.4)
    pot.lineTo(8.6, 21.4)
    pot.closeSubpath()
    p.drawPath(pot)
    p.setBrush(QColor('#8E6E4E'))
    p.drawRect(QRectF(7.2, 16.0, 9.6, 1.5))
    p.setBrush(QColor('#EAF8DE'))
    p.drawPath(_PLANT)
    if rarity == 'L':
        p.setBrush(QColor('#FFF4C8'))
        sp = QPainterPath()
        cx, cy, r = 19.6, 4.6, 2.6
        sp.moveTo(cx, cy - r)
        sp.quadTo(cx, cy, cx + r, cy)
        sp.quadTo(cx, cy, cx, cy + r)
        sp.quadTo(cx, cy, cx - r, cy)
        sp.quadTo(cx, cy, cx, cy - r)
        p.drawPath(sp)
    p.restore()
