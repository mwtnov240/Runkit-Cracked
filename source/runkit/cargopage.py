import time
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QWidget, QHBoxLayout, QVBoxLayout, QGridLayout, QStackedWidget, QLineEdit
import cargo
import theme as th
from cardview import Card
from widgets import rarity_grid, fill_rarity_grid, label, Row, GroupBox, button, search_field, Dropdown, SubTabs, FilterTabs, KeyTile, CardView

HIDDEN = {'mature-bush'}


def ago(ts):
    s = int(time.time() - ts)
    if s < 60:
        return 'just now'
    if s < 3600:
        return f'{s // 60} min ago'
    if s < 86400:
        return f'{s // 3600} h ago'
    return f'{s // 86400} d ago'


def columns(parent):
    row = QHBoxLayout(parent)
    row.setContentsMargins(16, 14, 16, 16)
    row.setSpacing(14)
    cols = []
    for _ in range(2):
        col = QVBoxLayout()
        col.setSpacing(14)
        row.addLayout(col, 1)
        cols.append(col)
    return cols


class CargoPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.subtabs = SubTabs(['All cargo', 'Your openings'])
        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)
        self.subtabs.changed.connect(self.stack.setCurrentIndex)
        self.stack.addWidget(self.build_browse())
        self.stack.addWidget(self.build_openings())
        self.refresh()

    def build_browse(self):
        page = QWidget()
        root = QHBoxLayout(page)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)
        left = QWidget()
        left.setFixedWidth(378)
        col = QVBoxLayout(left)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.search = search_field('Search cargo')
        self.search.textChanged.connect(self.apply_filter)
        col.addWidget(self.search)
        self.listed = [item for item in cargo.CARGO if item['id'] not in HIDDEN]
        counts = {}
        for item in self.listed:
            counts[item['group']] = counts.get(item['group'], 0) + 1
        self.filters = FilterTabs([
            (name, len(self.listed) if group is None else counts.get(group, 0))
            for name, group in cargo.GROUPS
        ])
        self.filters.changed.connect(self.apply_filter)
        col.addWidget(self.filters)
        self.grid = rarity_grid(col)
        self.empty = label('No cargo matches.', 12, th.MUTE)
        self.empty.hide()
        col.addWidget(self.empty)
        col.addWidget(label('Data: wikily.gg, 17 Nov update', 10.5, th.MUTE))
        root.addWidget(left)
        self.detail = CardView()
        root.addWidget(self.detail, 1)
        self.order = sorted(
            ((item, grade, price) for item in self.listed for grade, price in item['grades']),
            key=lambda e: (cargo.RANK.get(e[1], 9), -e[2], e[0]['name']),
        )
        self.heads = {}
        self.tiles = {}
        for item, grade, price in self.order:
            tid = f"{item['id']}@{grade}"
            tile = KeyTile('cargo:' + tid, grade)
            tile.setToolTip(f"{item['name']} ({grade}) · {cargo.money(price)}")
            tile.clicked.connect(self.select)
            self.tiles[tid] = tile
        self.selected = None
        self.apply_filter()
        return page

    def matches(self, e):
        item, grade, price = e
        group = cargo.GROUPS[self.filters.index()][1]
        if group and item['group'] != group:
            return False
        query = self.search.text().strip().lower()
        if query:
            haystack = ' '.join([
                item['name'],
                item['station'] or 'sell only',
                item['group'],
                grade,
            ]).lower()
            return all(word in haystack for word in query.split())
        return True

    def apply_filter(self, *args):
        for tile in self.tiles.values():
            self.grid.removeWidget(tile)
            tile.hide()
        key = lambda e: f"{e[0]['id']}@{e[1]}"
        shown = fill_rarity_grid(
            self.grid,
            self.heads,
            [e for e in self.order if self.matches(e)],
            lambda e: self.tiles[key(e)],
            lambda e: e[1],
        )
        self.empty.setVisible(not shown)
        if shown:
            if self.selected is None or not any(key(e) == self.selected for e in shown):
                self.select('cargo:' + key(shown[0]))

    def select(self, tid):
        key = tid[6:]
        if self.selected in self.tiles:
            self.tiles[self.selected].set_selected(False)
        self.selected = key
        self.tiles[key].set_selected(True)
        self.refresh_detail()

    def refresh_detail(self):
        if self.selected:
            width = max(220, self.detail.width() or 262)
            cid, _, grade = self.selected.partition('@')
            self.detail.set_card(
                Card(
                    cargo.card_dict(cid, self.ctx.cargo_log, grade=grade, cfg=self.ctx.cfg),
                    W=width,
                    flat=True,
                )
            )

    def build_openings(self):
        page = QWidget()
        left, right = columns(page)
        box = GroupBox(
            'Log an opening',
            tip='When a cargo finishes opening, add up what the loot is worth (cash plus the items at their shown price) and log it here. Cards then use your own numbers instead of player reports.',
        )
        self.openable = [
            item for item in sorted(cargo.CARGO, key=lambda x: x['name'])
            if item['station'] == cargo.CW
        ]
        self.pick = Dropdown([item['name'] for item in self.openable], 200)
        box.add(Row('Cargo', self.pick))
        self.amount = QLineEdit()
        self.amount.setPlaceholderText('e.g. 120k')
        self.amount.setFont(th.font(12.5))
        self.amount.setFixedSize(120, 26)
        self.amount.returnPressed.connect(self.add_opening)
        box.add(Row('It gave', self.amount))
        self.add_msg = label('', 11.5, th.MUTE)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(button('Add', self.add_opening))
        row.addWidget(self.add_msg, 1)
        box.body.addLayout(row)
        left.addWidget(box)
        left.addStretch(1)
        box = GroupBox('Your openings', 11)
        self.open_rows = []
        for _ in range(10):
            line = label('', 11.5, th.DIM, mono=True)
            self.open_rows.append(line)
            box.add(line)
        box.body.addStretch(1)
        box.add(button('Remove the last one', self.remove_last))
        right.addWidget(box, 1)
        return page

    def add_opening(self):
        value = cargo.parse_money(self.amount.text())
        if value is None:
            self.add_msg.setText('Type an amount like 120k or 95000.')
            return
        item = self.openable[self.pick.currentIndex()]
        self.ctx.cargo_log.add(item['id'], value)
        self.amount.clear()
        self.add_msg.setText(f'Logged {item["name"]}: {cargo.money(value)}')
        self.refresh()

    def remove_last(self):
        self.ctx.cargo_log.remove_last()
        self.add_msg.setText('')
        self.refresh()

    def refresh(self):
        openings = list(reversed(self.ctx.cargo_log.openings))[:len(self.open_rows)]
        for i, row in enumerate(self.open_rows):
            if i < len(openings):
                o = openings[i]
                name = cargo.BY_ID.get(o['id'], {}).get('name', o['id'])
                row.setText(f'{cargo.money(o["value"]):>7}  {name}  ·  {ago(o["at"])}')
            else:
                row.setText('Nothing logged yet.' if i == 0 and not openings else '')
        self.refresh_detail()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.refresh_detail)
