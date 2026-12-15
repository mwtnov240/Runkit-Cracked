import time
import unicodedata
from PySide6.QtCore import Qt, QRectF, QTimer, QEvent, QPoint, QObject
from PySide6.QtGui import QColor, QPen, QFontMetricsF, QPainterPath, QShortcut, QKeySequence
from PySide6.QtWidgets import QWidget, QScrollArea, QPushButton, QLabel
import edition as E
import lang
import theme as th
from vippage import vip_chip
from widgets import painter, draw_text, GroupBox, Row, CheckRow, Slider, Segmented

PAGES = {
    'settings': None,
    'cards': None,
    'launder': ('Upgrades', 'Settings'),
    'states': ('Settings',),
    'grow': ('Settings',),
    'bench': ('Settings',),
    'raid': None,
}
SYNONYMS = {
    'overlay': ['Overlay', 'Cards and alerts'],
    'panel': ['Cards and alerts'],
    'monitor': ['Cards and alerts'],
    'second monitor': ['Cards and alerts'],
    'second screen': ['Cards and alerts'],
    'screen': ['Cards and alerts'],
    'keybind': ['Hotkeys'],
    'shortcut': ['Hotkeys'],
    'bind': ['Hotkeys'],
    'hotkey': ['Hotkeys'],
    'key': ['Hotkeys'],
    'theme': ['Menu style', 'Background'],
    'dark': ['Background'],
    'colour': ['Colors', 'Color'],
    'color': ['Colors', 'Color'],
    'rainbow': ['Accent'],
    'gradient': ['Accent'],
    'animated': ['Accent'],
    'transparent': ['Opacity'],
    'transparency': ['Opacity'],
    'see through': ['Opacity'],
    'mute': ['Volume', 'Sound'],
    'loud': ['Volume'],
    'quiet': ['Volume'],
    'sound': ['Sound', 'Volume'],
    'notification': ['Also send Windows notifications', 'Timer alerts', 'Phone alerts'],
    'popup': ['Show the startup popup', 'Cards and alerts'],
    'toast': ['Also send Windows notifications'],
    'alert': ['Timer alerts', 'Raid alarm', 'Phone alerts'],
    'boot': ['Start with Windows'],
    'autostart': ['Start with Windows'],
    'login': ['Start with Windows'],
    'translate': ['Language'],
    'lang': ['Language'],
    'english': ['Language'],
    'afk': ['Stay online (Anti-AFK)'],
    'kick': ['Stay online (Anti-AFK)'],
    'idle': ['Stay online (Anti-AFK)'],
    'logo': ['Watermark'],
    'reset': ['Reset the menu look', 'Reset the HUD to default'],
    'discord': ['Phone alerts', 'Link your phone'],
    'phone': ['Phone alerts', 'Link your phone'],
    'size': ['Size', 'Card size'],
    'bigger': ['Size', 'Card size'],
    'smaller': ['Size', 'Card size'],
}


def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(s.casefold().replace('\u2026', ' ').split())


def stem_match(t, w):
    if len(t) < 5 or len(w) < 4:
        return False
    n = 0
    for a, b in zip(t, w):
        if a != b:
            break
        n += 1
    return n >= max(5, min(len(t), len(w)) - 2)


def both(src):
    out = [norm(src)]
    t = norm(lang.T(src))
    if t and t not in out:
        out.append(t)
    return out


class Finder(QObject):
    MAX = 8

    def __init__(self, menu, field):
        super().__init__(menu)
        self.menu = menu
        self.field = field
        self.index = None
        self.results = Results(menu, self.go)
        self.field.textChanged.connect(self.query)
        self.field.installEventFilter(self)
        QShortcut(QKeySequence.Find, self.menu, self.focus)

    def build(self):
        L = 'rk_src'
        out = []
        seen = set()
        menu = self.menu
        for pid, allowed in PAGES.items():
            if pid not in menu.pages:
                continue
            page = menu.pages[pid][0]
            tab_name = menu.pages[pid][1]
            subtabs = getattr(page, 'subtabs', None)
            stack = getattr(page, 'stack', None)
            if stack is None or subtabs is None:
                continue
            for tab, option in enumerate(subtabs.options):
                if allowed is not None and option not in allowed:
                    continue
                widget = stack.widget(tab)
                if widget is None:
                    continue
                for box in widget.findChildren(GroupBox):
                    vip = bool(getattr(box, 'vip', False))
                    crumbs = [tab_name, option]
                    desc = [box.tip] if box.tip else []
                    items = []
                    for child in box.findChildren(QWidget):
                        if isinstance(child, Row) and child.text:
                            keys = [child.sub] if child.sub else []
                            for seg in child.findChildren(Segmented):
                                keys += list(seg.options)
                            items.append((child.text, child, keys))
                        elif isinstance(child, (CheckRow, Slider)) and child.text:
                            items.append((child.text, child, []))
                        elif isinstance(child, QPushButton) and child.property(L):
                            items.append((child.property(L), child, []))
                        elif (isinstance(child, QLabel) and child.property(L)
                              and not self._in_row(child, box)):
                            desc.append(child.property(L))
                        elif isinstance(child, Segmented):
                            if self._in_row(child, box):
                                continue
                            desc += list(child.options)
                    self._add(out, seen, box.title, 'group', pid, tab, crumbs,
                              box, widget, [], desc, vip)
                    for name, target, keys in items:
                        if norm(name) == norm(box.title):
                            continue
                        self._add(out, seen, name, 'item', pid, tab,
                                  crumbs + [box.title], target, widget, keys, [], vip)
        if not E.VIP:
            for name, pid in E.VIP_SEARCH:
                crumbs = [menu.pages[pid][1] if pid in menu.pages else name]
                self._add(out, seen, name, 'vip', pid, None, crumbs,
                          None, None, [], [], True)
        return out

    @staticmethod
    def _in_row(w, stop):
        p = w.parentWidget()
        while p is not None and p is not stop:
            if isinstance(p, Row):
                return True
            p = p.parentWidget()
        return False

    @staticmethod
    def _add(out, seen, name, kind, pid, tab, crumbs, target, root, keys, desc, vip):
        key = (name, pid, tab, tuple(crumbs))
        if not name or key in seen:
            return
        seen.add(key)
        out.append({
            'src': name,
            'kind': kind,
            'pid': pid,
            'tab': tab,
            'crumbs': crumbs,
            'target': target,
            'root': root,
            'vip': vip,
            'names': both(name),
            'keys': [x for k in keys if k for x in both(k)],
            'crumbs_n': [x for c in crumbs for x in both(c)],
            'desc': [x for d in desc if d for x in both(d)],
        })

    def score(self, e, q, toks, syn):
        D = 'name'
        B = 'name'
        A = 0
        for C in e['names']:
            if C == q:
                A = max(A, 100)
                continue
            if C.startswith(q):
                A = max(A, 85)
                continue
            if any(w.startswith(q) for w in C.split()):
                A = max(A, 70)
                continue
            if q in C:
                A = max(A, 60)
        if not A:
            if any(stem_match(tok, w)
                   for tok in toks
                   for n in e['names'] + e['keys']
                   for w in n.split()):
                A = 58
                B = D
        if e['src'] in syn and A < 55:
            A = 55
            B = 'syn'
        if not A:
            E2 = e['names'] + e['keys'] + e['crumbs_n'] + e['desc']
            if not all(any(tok in n for n in E2) for tok in toks):
                return (0, '')
            if any(q in k for k in e['keys']):
                A = 50
                B = 'keys'
            elif any(q in c for c in e['crumbs_n']):
                A = 38
                B = 'crumb'
            else:
                A = 22
                B = e['desc']
        return (A + (4 if e['kind'] == 'group' else 0), B)

    def query(self, text):
        B = norm(text)
        if not B:
            self.results.close_list()
            return
        if self.index is None:
            self.index = self.build()
        toks = B.split()
        syn = set()
        for key, words in SYNONYMS.items():
            if (len(B) >= 3 and key.startswith(B)) or key in B:
                syn.update(words)
        scored = []
        for entry in self.index:
            if (entry['root'] is not None
                    and not entry['target'].isVisibleTo(entry['root'])):
                continue
            s, field = self.score(entry, B, toks, syn)
            if not s:
                continue
            scored.append((s, field, entry))
        groups = {(e['pid'], e['tab'], e['src'])
                  for _, _, e in scored if e['kind'] == 'group'}
        rows = []
        for s, field, e in scored:
            if (field == 'crumb' and e['kind'] == 'item'
                    and (e['pid'], e['tab'], e['crumbs'][-1]) in groups):
                continue
            rows.append((-s, len(e['src']), e))
        rows.sort(key=lambda x: (x[0], x[1]))
        self.results.show_for(self.field, [b for _, _, b in rows[:self.MAX]],
                              text.strip())

    def eventFilter(self, obj, ev):
        if obj is self.field and ev.type() == QEvent.KeyPress:
            key = ev.key()
            if key == Qt.Key_Down:
                self.results.move_sel(1)
                return True
            if key == Qt.Key_Up:
                self.results.move_sel(-1)
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self.results.pick()
                return True
            if key == Qt.Key_Escape:
                if self.field.text() or self.results.isVisible():
                    self.field.clear()
                    self.results.close_list()
                    return True
        if obj is self.field and ev.type() == QEvent.FocusOut:
            QTimer.singleShot(160, self._maybe_close)
        return False

    def _maybe_close(self):
        if not self.field.hasFocus() and not self.results.underMouse():
            self.results.close_list()

    def focus(self):
        self.menu.show_page('settings')
        self.field.setFocus()
        self.field.selectAll()

    def hide(self):
        self.results.close_list()

    def go(self, e):
        self.results.close_list()
        self.field.blockSignals(True)
        self.field.clear()
        self.field.blockSignals(False)
        self.menu.show_page(e['pid'])
        if e['kind'] == 'vip' or e['target'] is None:
            return
        page = self.menu.pages[e['pid']][0]
        if e['tab'] is not None and getattr(page, 'subtabs', None) is not None:
            page.subtabs.set_index(e['tab'])
            page.stack.setCurrentIndex(e['tab'])
        QTimer.singleShot(40, lambda t=e['target']: self.reveal(t))

    @staticmethod
    def reveal(w):
        p = w.parentWidget()
        while p is not None and not isinstance(p, QScrollArea):
            p = p.parentWidget()
        if p is not None:
            p.ensureWidgetVisible(w, 24, 48)
        Glow(w)


class Results(QWidget):
    ROW = 44

    def __init__(self, menu, on_pick):
        super().__init__(menu)
        self.on_pick = on_pick
        self.items, self.sel, self.hover, self.text = [], 0, -1, ''
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.hide()

    def show_for(self, field, items, text):
        self.items, self.sel, self.hover, self.text = items, 0, -1, text
        pos = field.mapTo(self.parentWidget(), QPoint(0, field.height() + 4))
        count = max(1, len(items))
        self.setGeometry(pos.x(), pos.y(), field.width(),
                         count * self.ROW + 8)
        self.show()
        self.raise_()
        self.update()

    def close_list(self):
        self.hide()
        self.items = []

    def move_sel(self, d):
        if self.items:
            self.sel = (self.sel + d) % len(self.items)
            self.update()

    def pick(self, i=None):
        i = self.sel if i is None else i
        if not (0 <= i < len(self.items)):
            return
        self.on_pick(self.items[i])

    def _row_at(self, y):
        i = int((y - 4) // self.ROW)
        if 0 <= i < len(self.items):
            return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._row_at(e.position().y())
        if i != self.hover:
            self.hover = i
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._row_at(e.position().y())
        if i >= 0:
            self.pick(i)

    def paintEvent(self, e):
        p = painter(self)
        w = self.width()
        h = self.height()
        r = QRectF(0.5, 0.5, w - 1, h - 1)
        path = QPainterPath()
        path.addRoundedRect(r, th.mr(6), th.mr(6))
        p.fillPath(path, QColor(th.solid('FIELD')))
        p.setPen(QPen(QColor(th.LINE2), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        if not self.items:
            draw_text(p, 14, h / 2, lang.T('No settings match.'),
                      th.font(12.5), th.DIM)
            return
        f_semibold = th.font(13, 'semibold')
        f_bold = th.font(13, 'bold')
        f_small = th.font(11)
        for idx, item in enumerate(self.items):
            row = QRectF(4, 4 + idx * self.ROW, w - 8, self.ROW)
            if idx == self.sel or idx == self.hover:
                bg = QColor(th.accent())
                bg.setAlphaF(0.16 if idx == self.sel else 0.09)
                p.setPen(Qt.NoPen)
                p.setBrush(bg)
                p.drawRoundedRect(row.adjusted(0, 1, 0, -1), th.mr(4), th.mr(4))
            title = lang.T(item['src'])
            x = row.x() + 12
            y = row.y() + 15
            y2 = row.y() + 31
            right = row.right() - (52 if item['vip'] else 12)
            title = QFontMetricsF(f_semibold).elidedText(
                title, Qt.ElideRight, right - x)
            if self.text:
                at = title.casefold().find(self.text.casefold())
            else:
                at = -1
            if at >= 0:
                x += draw_text(p, x, y, title[:at], f_semibold, th.TEXT)
                x += draw_text(p, x, y, title[at:at + len(self.text)],
                               f_bold, th.accent().name())
                x += draw_text(p, x, y, title[at + len(self.text):],
                               f_semibold, th.TEXT)
            else:
                draw_text(p, x, y, title, f_semibold, th.TEXT)
            crumb = '  \u203a  '.join(lang.T(c) for c in item['crumbs'])
            crumb = QFontMetricsF(f_small).elidedText(
                crumb, Qt.ElideRight, right - row.x() - 12)
            draw_text(p, row.x() + 12, y2, crumb, f_small, th.MUTE)
            if item['vip']:
                vip_chip(p, row.right() - 44, row.y() + self.ROW / 2,
                         'VIP', 9.5)


class Glow(QWidget):
    LIFE = 1.6

    def __init__(self, target):
        parent = target.parentWidget()
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(target.geometry().adjusted(-6, -4, 6, 4))
        self.t0 = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)
        self.timer.start(30)
        self.show()
        self.raise_()

    def _step(self):
        if time.monotonic() - self.t0 > self.LIFE:
            self.timer.stop()
            self.deleteLater()
            return
        self.update()

    def paintEvent(self, e):
        g = min(1.0, (time.monotonic() - self.t0) / self.LIFE)
        c = (1 - g) ** 2
        p = painter(self)
        r = QRectF(1, 1, self.width() - 2, self.height() - 2)
        accent = th.accent()
        fill = QColor(accent)
        fill.setAlphaF(0.12 * c)
        line = QColor(accent)
        line.setAlphaF(0.9 * c)
        p.setPen(QPen(line, 1.6))
        p.setBrush(fill)
        p.drawRoundedRect(r, th.mr(7), th.mr(7))
