import math
from collections import OrderedDict
import os
import cv2
import numpy as np
import gamescreen

HERE = os.path.dirname(os.path.abspath(__file__))
TILE, PITCH = 200, 202
X0, Y0 = -465, -365
COLS, ROWS = 3, 3
BOX_W, BOX_H = 132, 112
ICON_ROWS = 150
TAB = (-210, -458, 30, -402)
SCALES = (0.86, 0.93, 1.0, 1.07)
TRUNK = (X0, Y0, ROWS)
RACK = (-464, -461, 3)


def lime_share(bgr):
    B = bgr[:, :, 0].astype(int)
    C = bgr[:, :, 1].astype(int)
    D = bgr[:, :, 2].astype(int)
    return float(((C > 190) & (D > 140) & (B < 110)).mean())


def cargo_tab(tab):
    B = tab.shape[1]
    return (
        lime_share(tab) >= 0.6
        and lime_share(tab[:, :B // 5]) >= 0.5
        and lime_share(tab[:, -(B // 5):]) >= 0.5
    )


def tile_kind(tile, s):
    E = tile
    B = lambda v: max(1, int(round(v * s)))
    I = E[B(20):B(120), B(20):B(180)]
    H = E[B(150):B(190), B(40):B(160)]
    if lime_share(H) >= 0.08 and lime_share(I) < 0.3:
        return 'full'
    D = cv2.cvtColor(E, cv2.COLOR_BGR2GRAY).astype(np.float32)
    A = B(8)
    C = B(14)
    F = [
        D[A:A + C, A:A + C],
        D[A:A + C, -A - C:-A],
        D[-A - C:-A, A:A + C],
        D[-A - C:-A, -A - C:-A],
    ]
    G = float(np.mean([p.mean() for p in F]))
    if not (20 <= G <= 75):
        return None
    if max(p.std() for p in F) > 5 or max(abs(p.mean() - G) for p in F) > 6:
        return None
    J = D[B(84):B(116), B(84):B(116)]
    if float((J > G + 40).mean()) >= 0.3:
        return 'empty'
    return None


def rack_rows(kinds):
    B = kinds
    C = 0
    for A in range(0, len(B) - 2, 3):
        D = B[A:A + 3]
        if sum(v is not None for v in D) >= (2 if A == 0 else 3):
            C += 1
        else:
            break
    return C


WORK = 0.5


class CargoTiles:
    def __init__(self, icon_dir=os.path.join(HERE, 'cargo_icons'), tile_dir=os.path.join(HERE, 'cargo_tiles')):
        G = '.png'
        E = icon_dir
        C = tile_dir
        self.icons = {}
        self.learned = {}
        for B in sorted(os.listdir(icon_dir)):
            if not B.endswith(G):
                continue
            D = cv2.imread(os.path.join(icon_dir, B), cv2.IMREAD_UNCHANGED)
            if D is None or D.shape[2] != 4:
                continue
            self.icons[B[:-4]] = D
        if os.path.isdir(tile_dir):
            for B in sorted(os.listdir(tile_dir)):
                if not B.endswith(G):
                    continue
                F = cv2.imread(os.path.join(tile_dir, B))
                if F is None:
                    continue
                self.learned[B[:-4]] = F
        self.s = None
        self.tm = {}
        self.lt = {}
        self.seen = OrderedDict()

    def prep(self, s):
        if self.s == s:
            return
        self.seen.clear()
        D = s * WORK
        self.tm = {}
        for E, F in self.icons.items():
            G, H = F.shape[:2]
            I = min(BOX_W / H, BOX_H / G) * D
            J = []
            for K in SCALES:
                L = max(6, round(H * I * K))
                M = max(6, round(G * I * K))
                C = cv2.resize(F, (L, M), interpolation=cv2.INTER_AREA)
                B = (C[:, :, 3] > 160).astype(np.float32)
                J.append((
                    C[:, :, :3].astype(np.float32),
                    cv2.merge([B, B, B]),
                    float(B.sum() * 3),
                ))
            self.tm[E] = J
        self.lt = {}
        for E, N in self.learned.items():
            C = cv2.resize(N, None, fx=D, fy=D, interpolation=cv2.INTER_AREA)
            B = 3
            self.lt[E] = C[B:-B, B:-B]
        self.s = s

    @staticmethod
    def tab_box(rect):
        F, B, G, C = gamescreen.frame(rect)
        D = (F + G) / 2
        E = (B + C) / 2
        A = (C - B) / 1440
        return (
            int(D + TAB[0] * A),
            int(E + TAB[1] * A),
            int(D + TAB[2] * A),
            int(E + TAB[3] * A),
        )

    @staticmethod
    def grid(rect, layout=TRUNK):
        D, B, E, C = gamescreen.frame(rect)
        F, G, H = layout
        A = (C - B) / 1440
        I = (D + E) / 2
        J = (B + C) / 2
        K = int(round(TILE * A))
        return [
            (
                int(round(I + (F + col * PITCH) * A)),
                int(round(J + (G + row * PITCH) * A)),
                K,
            )
            for row in range(H)
            for col in range(COLS)
        ]

    @staticmethod
    def tile_at(rect, x, y, layout=TRUNK):
        G, E, H, F = gamescreen.frame(rect)
        I, J, K = layout
        A = (F - E) / 1440
        B = TILE * A
        L = (G + H) / 2
        M = (E + F) / 2
        for N in range(K):
            for O in range(COLS):
                C = L + (I + O * PITCH) * A
                D = M + (J + N * PITCH) * A
                if C <= x < C + B and D <= y < D + B:
                    return int(round(C)), int(round(D)), int(round(B))
        return None

    def match(self, tile_bgr, s):
        self.prep(s)
        F = tile_bgr[:int(ICON_ROWS * s)]
        C = cv2.resize(F, None, fx=WORK, fy=WORK, interpolation=cv2.INTER_AREA)
        B = (cv2.resize(C, (32, 16), interpolation=cv2.INTER_AREA) >> 3).tobytes()
        D = self.seen.get(B)
        if D is not None:
            self.seen.move_to_end(B)
            return D
        E = self._match(C)
        self.seen[B] = E
        if len(self.seen) > 400:
            self.seen.popitem(last=False)
        return E

    def _match(self, region):
        D = region
        if float(cv2.cvtColor(D, cv2.COLOR_BGR2GRAY).std()) < 14:
            return None, 'empty'
        A = []
        for F, G in self.lt.items():
            if G.shape[0] > D.shape[0] or G.shape[1] > D.shape[1]:
                continue
            E = cv2.matchTemplate(D, G, cv2.TM_CCOEFF_NORMED)
            A.append((float(E.max()), F))
        A.sort(reverse=True)
        if A and A[0][0] >= 0.82 and (len(A) == 1 or A[0][0] - A[1][0] >= 0.06):
            return A[0][1], f'learned {A[0][0]:.2f}'
        H = D.astype(np.float32)
        B = []
        for F, L in self.tm.items():
            C = None
            for I, M, N in L:
                if I.shape[0] > H.shape[0] or I.shape[1] > H.shape[1]:
                    continue
                E = cv2.matchTemplate(H, I, cv2.TM_SQDIFF, mask=M)
                if E.size:
                    O = float(np.nanmin(E))
                else:
                    O = float('inf')
                K = math.sqrt(max(0.0, O) / N)
                if C is None or K < C:
                    C = K
            if C is not None:
                B.append((C, F))
        B.sort()
        result = decide(B)
        if len(B) > 1:
            return result, f'icons {B[0][1]} {B[0][0]:.0f} / {B[1][1]} {B[1][0]:.0f}'
        return result, 'icons'


def decide(ranked, max_rmse=32.0, min_gap=7.0):
    if not ranked:
        return None
    best = ranked[0]
    runner_up = ranked[1][0] if len(ranked) > 1 else 999
    if best[0] <= max_rmse and runner_up - best[0] >= min_gap:
        return best[1]
    return None
