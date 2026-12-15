import os
import cv2
import numpy as np

REF_TO_SCREEN_1440 = 0.6341463414634146
CELL_FRACTION = 0.06666666666666667
COARSE = 0.5
FINE_STEPS = (0.96, 1.0, 1.04)
SHORTLIST = 8
FINE_WIN = 6
COLOR_WEIGHT = 0.012
LUM = np.array([0.0722, 0.7152, 0.2126], np.float32)
SATS = np.array([0.0, 0.3, 0.55, 0.8, 1.0, 1.25, 1.6, 2.0, 2.5], np.float32)
GAMMAS = (0.75, 1.0, 1.35)
TINT = 1.4
PRIOR = 4.0
TINT_W = 5.0
LUMA_W = 0.35
FIT_PX = 256
SMOOTH = 0.7
SCORE_SHIFT = 0.04
BIG_CELLS = 1.6
BIG_SCALES = (0.85, 0.95, 1.05, 1.15, 1.25, 1.35)
BIG_COARSE = 0.25
BIG_REFINE = (0.95, 0.975, 1.0, 1.025, 1.05)


def load_icon(path):
    img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    alpha = img[:, :, 3]
    rows, cols = np.nonzero(alpha > 10)
    return img[rows.min():rows.max() + 1, cols.min():cols.max() + 1]


def _prep(rgba, scale):
    w = max(6, int(round(rgba.shape[1] * scale)))
    h = max(6, int(round(rgba.shape[0] * scale)))
    resized = cv2.resize(rgba, (w, h), interpolation=cv2.INTER_AREA)
    bgr = np.ascontiguousarray(resized[:, :, :3])
    mask = (resized[:, :, 3] > 128).astype(np.uint8) * 255
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), mask, mask > 0, bgr


def _best(img, tpl, mask, cx, cy, win):
    th, tw = tpl.shape[:2]
    x0 = int(round(cx - tw / 2 - win))
    y0 = int(round(cy - th / 2 - win))
    y1 = y0 + th + 2 * win
    x1 = x0 + tw + 2 * win
    fy = max(0, y0)
    fx = max(0, x0)
    ky = min(img.shape[0], y1)
    kx = min(img.shape[1], x1)
    if kx - fx < tw or ky - fy < th:
        return -2.0, None
    score = cv2.matchTemplate(img[fy:ky, fx:kx], tpl, cv2.TM_CCOEFF_NORMED, mask=mask)
    score = np.nan_to_num(score, nan=-1.0, posinf=-1.0, neginf=-1.0)
    _, max_val, _, max_loc = cv2.minMaxLoc(score)
    return max_val, (fx + max_loc[0], fy + max_loc[1])


def filter_fit(obs, tpl):
    C = obs
    best = np.inf
    O = 3 * len(C)
    P = C.sum(axis=0)
    for G in GAMMAS:
        J = np.power(np.clip(tpl, 0.0001, 1.0), G) if G != 1.0 else tpl
        K = J @ LUM
        A = K[None, :, None] + SATS[:, None, None] * (J - K[:, None])[None]
        D, H, L = (
            A.sum(axis=1),
            (A * A).sum(axis=1) + 1e-06,
            (A * C[None]).sum(axis=1),
        )
        I = np.clip(
            (P[None] - D * L / H).sum(axis=1)
            / np.maximum(O - (D * D / H).sum(axis=1), 1e-06),
            -0.25,
            0.3,
        )
        B = np.clip((L - I[:, None] * D) / H, 0.25, 3.0)
        E = np.exp(np.log(B).mean(axis=1, keepdims=True))
        B = np.clip(B, E / np.sqrt(TINT), E * np.sqrt(TINT))
        M = B[:, None, :] * A + I[:, None, None] - C[None]
        N = M @ LUM
        Q = (
            np.abs(M - N[..., None]).mean(axis=(1, 2))
            + LUMA_W * np.abs(N).mean(axis=1)
        ) * 255.0
        R = PRIOR * (
            0.5 * np.abs(np.log(E[:, 0]))
            + 0.35 * np.abs(np.log(np.maximum(SATS, 0.05)))
            + TINT_W * np.abs(np.log(B / E)).max(axis=1)
            + 0.5 * abs(np.log(G))
            + 2 * np.abs(I)
        )
        best = min(best, float((Q + R).min()))
    return best


def _color_dist(img, bgr, maskb, tl):
    x, y = tl
    bh, bw = bgr.shape[:2]
    region = img[y:y + bh, x:x + bw]
    a = cv2.GaussianBlur(region, (5, 5), 0)[maskb]
    b = cv2.GaussianBlur(bgr, (5, 5), 0)[maskb]
    if len(a) > FIT_PX:
        idx = np.linspace(0, len(a) - 1, FIT_PX).astype(int)
        b = b[idx]
        a = a[idx]
    return filter_fit(a.astype(np.float32) / 255.0, b.astype(np.float32) / 255.0)


class KeyMatcher:
    def __init__(self, icon_dir, screen_h, ui_scale=1.0):
        self.base = REF_TO_SCREEN_1440 * (screen_h / 1440) * ui_scale
        self.cell = int(round(CELL_FRACTION * screen_h * ui_scale))
        self.region_half = int(round(self.cell * 1.05))
        self.smooth = SMOOTH * screen_h * ui_scale / 1440
        self.coarse = {}
        self.fine = {}
        self.big = {}
        self.big_src = {}
        self.big_fine = {}
        for fname in sorted(os.listdir(icon_dir)):
            if not fname.endswith('.webp'):
                continue
            key = fname[:-5]
            icon = load_icon(os.path.join(icon_dir, fname))
            if max(icon.shape[:2]) * self.base > BIG_CELLS * self.cell:
                self.big[key] = [
                    (s, _prep(icon, self.base * s * BIG_COARSE))
                    for s in BIG_SCALES
                ]
                self.big_src[key] = icon
                continue
            self.coarse[key] = _prep(icon, self.base * COARSE)
            self.fine[key] = [
                (s, _prep(icon, self.base * s)) for s in FINE_STEPS
            ]
        if self.big:
            biggest = max(
                max(img.shape[:2]) for img in self.big_src.values()
            ) * self.base * max(BIG_SCALES) * max(BIG_REFINE)
            self.region_half = max(self.region_half, int(biggest) + 6)

    @property
    def keys(self):
        return list(self.coarse) + list(self.big)

    def item_half(self, key, step):
        if key in self.big_src:
            h, w = self.big_src[key].shape[:2]
            return (
                w * self.base * step / 2 + self.cell * 0.05,
                h * self.base * step / 2,
            )
        return self.cell * 0.55, self.cell * 0.5

    def region_box(self, cx, cy):
        half = self.region_half
        return cx - half, cy - half, cx + half, cy + half

    def match(self, region_bgr):
        H = region_bgr
        U, V = H.shape[:2]
        gray = cv2.cvtColor(H, cv2.COLOR_BGR2GRAY)
        if self.smooth >= 0.25:
            gray = cv2.GaussianBlur(gray, (0, 0), self.smooth)
        small = cv2.resize(
            gray, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA
        )
        win = int(round(self.cell * 0.5 * COARSE)) + 2
        cx0 = small.shape[1] / 2.0
        cy0 = small.shape[0] / 2.0
        candidates = []
        for key, (tpl, mask, _, _) in self.coarse.items():
            score, pos = _best(small, tpl, mask, cx0, cy0, win)
            if pos is None:
                continue
            cx = (pos[0] + tpl.shape[1] / 2) / COARSE
            cy = (pos[1] + tpl.shape[0] / 2) / COARSE
            candidates.append((score, key, cx, cy))
        candidates.sort(reverse=True)
        results = []
        for _, key, cx, cy in candidates[:SHORTLIST]:
            best = None
            for scale, (tpl, mask, maskb, bgr) in self.fine[key]:
                score, pos = _best(gray, tpl, mask, cx, cy, FINE_WIN)
                if pos is None:
                    continue
                if best is not None and score <= best[0]:
                    continue
                best = (score, pos, scale, bgr, maskb)
            if not best:
                continue
            score, pos, scale, bgr, maskb = best
            color = _color_dist(H, bgr, maskb, pos)
            center = (pos[0] + bgr.shape[1] / 2, pos[1] + bgr.shape[0] / 2)
            entry = (
                score - COLOR_WEIGHT * color + SCORE_SHIFT,
                key,
                scale,
                center,
                round(score, 3),
                round(color, 1),
            )
            lim = self.cell * 0.45
            if abs(entry[3][0] - V / 2.0) <= lim and abs(entry[3][1] - U / 2.0) <= lim:
                results.append(entry)
        if self.big:
            results.extend(self._match_big(H, gray))
        results.sort(reverse=True)
        return results

    def _match_big(self, region_bgr, gray):
        P = region_bgr
        V, W = P.shape[:2]
        small = cv2.resize(
            gray, None, fx=BIG_COARSE, fy=BIG_COARSE, interpolation=cv2.INTER_AREA
        )
        cy0 = small.shape[0] / 2.0
        cx0 = small.shape[1] / 2.0
        out = []
        for key, entries in self.big.items():
            best = None
            for scale, (tpl, mask, _, _) in entries:
                th, tw = tpl.shape[:2]
                score, pos = _best(
                    small, tpl, mask, cx0, cy0, int(max(tw, th) / 2) + 1
                )
                if pos is None:
                    continue
                if best is not None and score <= best[0]:
                    continue
                best = (score, scale, pos, tpl)
            if best is None:
                continue
            score, scale, pos, tpl = best
            cx = (pos[0] + tpl.shape[1] / 2) / BIG_COARSE
            cy = (pos[1] + tpl.shape[0] / 2) / BIG_COARSE
            fine = None
            for f in BIG_REFINE:
                s = round(scale * f, 4)
                prep = self.big_fine.get((key, s))
                if prep is None:
                    prep = _prep(self.big_src[key], self.base * s)
                    self.big_fine[(key, s)] = prep
                tpl_gray, mask, maskb, bgr = prep
                fscore, fpos = _best(
                    gray, tpl_gray, mask, cx, cy, int(1 / BIG_COARSE) + FINE_WIN
                )
                if fpos is None:
                    continue
                if fine is not None and fscore <= fine[0]:
                    continue
                fine = (fscore, fpos, s, bgr, maskb)
            if fine is None:
                continue
            fscore, fpos, s, bgr, maskb = fine
            color = _color_dist(P, bgr, maskb, fpos)
            entry = (
                fscore - COLOR_WEIGHT * color + SCORE_SHIFT,
                key,
                s,
                (fpos[0] + bgr.shape[1] / 2, fpos[1] + bgr.shape[0] / 2),
                round(fscore, 3),
                round(color, 1),
                bgr.shape[1],
                bgr.shape[0],
            )
            lim = self.cell * 0.5
            if abs(entry[3][0] - W / 2.0) <= entry[6] / 2 + lim and abs(entry[3][1] - V / 2.0) <= entry[7] / 2 + lim:
                out.append(entry[:6])
        return out


def decide(ranked, min_score=0.8, min_gap=0.04):
    if not ranked:
        return None
    best = ranked[0]
    runner_up = ranked[1][0] if len(ranked) > 1 else -1
    if best[0] >= min_score and best[0] - runner_up >= min_gap:
        return best
    return None
