import os
import queue
import threading
import time
import traceback

import cv2
import numpy as np
from PIL import ImageGrab
from PySide6.QtCore import QObject, Signal

import gamescreen
import winapi
from matcher import KeyMatcher, decide

HERE = os.path.dirname(os.path.abspath(__file__))


def log(msg):
    folder = 'logs'
    os.makedirs(os.path.join(HERE, folder), exist_ok=True)
    with open(os.path.join(HERE, folder, 'app.log'), 'a', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + msg + '\n')


class Engine(QObject):
    show_card = Signal(str, int, int, object)
    hide_card = Signal()
    identified = Signal(str, float, float)

    def __init__(self, cfg):
        super().__init__()
        self.halves = {}
        self.cfg = cfg
        self.matcher = None
        self.matcher_h = None
        self.last_pos = None
        self.still_since = time.time()
        self.evaluated_pos = None
        self.last_eval = 0
        self.busy = False
        self.results = queue.Queue()
        self.shown = None
        self.os_cursor_seen = False
        self.unsure_saved = 0
        seen_dir = os.path.join(HERE, 'samples', 'seen')
        self.seen_saved = set(os.listdir(seen_dir)) if os.path.isdir(seen_dir) else set()
        self.stats = {
            'identified': 0,
            'unsure': 0,
            'last_score': None,
            'last_ms': None,
            'last_key': None,
        }

    def ensure_matcher(self, game_h):
        if self.matcher_h != game_h:
            self.matcher = KeyMatcher(os.path.join(HERE, 'icons'), game_h, self.cfg['ui_scale'])
            self.matcher_h = game_h
            log(f'matcher for height {game_h}, cell {self.matcher.cell}')

    def cell(self):
        return self.matcher.cell if self.matcher else 96

    def card_half(self, kid):
        return self.halves.get(kid, (self.cell() * 0.55, self.cell() * 0.5))

    def region_half(self):
        return self.matcher.region_half if self.matcher else 100

    def worker(self, box, pos, game_rect):
        start = time.perf_counter()
        try:
            shot = ImageGrab.grab(bbox=box, all_screens=True)
            region = cv2.cvtColor(np.array(shot), cv2.COLOR_RGB2BGR)
            ranked = self.matcher.match(region)
            decision = decide(ranked, self.cfg['min_score'], self.cfg['min_gap'])
            self.results.put((pos, game_rect, ranked, decision, region, (time.perf_counter() - start) * 1000))
        except Exception:
            log('worker error ' + traceback.format_exc())
            self.results.put((pos, game_rect, [], None, None, 0))

    def save_sample(self, folder, name, region):
        path = os.path.join(HERE, 'samples', folder)
        os.makedirs(path, exist_ok=True)
        cv2.imwrite(os.path.join(path, name), region)

    def _hide(self):
        if self.shown:
            self.shown = None
            self.hide_card.emit()

    def handle_results(self):
        ext = '.png'
        while not self.results.empty():
            pos, game_rect, ranked, decision, region, ms = self.results.get()
            self.busy = False
            best = ranked[0] if ranked else None
            if decision:
                key = decision[1]
                self.stats['last_score'] = decision[0]
                self.stats['last_ms'] = ms
                if self.last_pos and abs(self.last_pos[0] - pos[0]) < 6 and abs(self.last_pos[1] - pos[1]) < 6:
                    if self.shown is None or self.shown[0] != key:
                        self.stats['identified'] += 1
                        self.stats['last_key'] = key
                        half = self.matcher.region_half
                        self.halves[key] = self.matcher.item_half(key, decision[2])
                        self.show_card.emit(
                            key,
                            int(pos[0] - half + decision[3][0]),
                            int(pos[1] - half + decision[3][1]),
                            game_rect,
                        )
                        self.identified.emit(key, decision[0], ms)
                        log(f'show {key} score {decision[0]:.3f} cc {decision[4]} cd {decision[5]} 2nd {ranked[1][1] if len(ranked) > 1 else "-"} {(ranked[1][0] if len(ranked) > 1 else 0):.3f} {ms:.0f} ms')
                    self.shown = (key, pos)
                    if region is not None and key + ext not in self.seen_saved:
                        self.save_sample('seen', key + ext, region)
                        self.seen_saved.add(key + ext)
                continue
            self._hide()
            if not best:
                continue
            if 0.6 <= best[0] < self.cfg['min_score'] + 0.05:
                self.stats['unsure'] += 1
                if region is not None and self.cfg['save_unsure_captures'] and self.unsure_saved < 150:
                    self.save_sample('unsure', f'{int(time.time() * 1000)}_{best[1]}_{best[0]:.2f}.png', region)
                    self.unsure_saved += 1

    def idle(self):
        self._hide()
        self.last_pos = None

    def step(self, game_hwnd):
        now = time.time()
        self.handle_results()
        if not self.cfg['cards_enabled'] or not self.cfg.get('key_cards', True):
            self.idle()
            return
        game_rect = gamescreen.picture(game_hwnd)
        self.ensure_matcher(int(round(gamescreen.REF_H * gamescreen.k(game_rect))))
        x, y, over_game = winapi.cursor()
        if over_game:
            self.os_cursor_seen = True
        if self.os_cursor_seen and not over_game:
            self._hide()
            self.last_pos = (x, y)
            return
        if self.last_pos is None or abs(x - self.last_pos[0]) > 3 or abs(y - self.last_pos[1]) > 3:
            self.still_since = now
            self.last_pos = (x, y)
            if self.shown:
                sx, sy = self.shown[1]
                lim = self.matcher.cell * 0.55
                if abs(x - sx) > lim or abs(y - sy) > lim:
                    self._hide()
            return
        still = (now - self.still_since) * 1000
        if self.busy or still < self.cfg['still_ms']:
            return
        moved = self.evaluated_pos is None or abs(x - self.evaluated_pos[0]) > 3 or abs(y - self.evaluated_pos[1]) > 3
        elapsed = now - self.last_eval > (1.0 if (over_game or self.shown) else 2.5)
        if not moved and not elapsed:
            return
        self.evaluated_pos = (x, y)
        self.last_eval = now
        self.busy = True
        box = self.matcher.region_box(x, y)
        threading.Thread(target=self.worker, args=(box, (x, y), game_rect), daemon=True).start()
