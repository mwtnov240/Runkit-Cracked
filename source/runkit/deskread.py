import asyncio
import re
import threading
import numpy as np
from PIL import Image, ImageGrab
import gamescreen

REF_W, REF_H = 2560, 1440
OCR_LOCK = threading.Lock()
TAB = (915, 262, 1155, 302)
TAB2 = (1180, 262, 1410, 302)
NUMBER = (907, 340, 1423, 450)
GRAB = (900, 255, 1430, 455)
PANEL = (886, 306, 1444, 940)
_engine = None
_tried = False


def engine():
    global _tried, _engine
    if not _tried:
        _tried = True
        try:
            from winrt.windows.media.ocr import OcrEngine
            _engine = OcrEngine.try_create_from_user_profile_languages()
        except Exception:
            _engine = None
    return _engine


def available():
    return engine() is not None


def scale_box(box, rect):
    C, B, E, F = rect
    G = E - C
    H = F - B
    A = H / REF_H
    D = C + G / 2
    I, J, K, L = box
    return (
        int(round(D + (I - REF_W / 2) * A)),
        int(round(B + J * A)),
        int(round(D + (K - REF_W / 2) * A)),
        int(round(B + L * A)),
    )


def lime(a):
    red = a[..., 0].astype(int)
    green = a[..., 1].astype(int)
    blue = a[..., 2].astype(int)
    return (green > 150) & (red > 110) & (blue < 140) & ((green - blue) > 80)


def is_storage(img, s=1.0):
    def crop_box(box):
        x0, y0, x1, y1 = box
        gx, gy = GRAB[0], GRAB[1]
        return np.asarray(img.crop((
            int((x0 - gx) * s),
            int((y0 - gy) * s),
            int((x1 - gx) * s),
            int((y1 - gy) * s),
        )))

    C = crop_box(TAB2)
    B = crop_box(TAB)
    if B.size == 0 or C.size == 0:
        return False
    return lime(B).mean() > 0.6 and lime(C).mean() < 0.2


def is_laundering_tab(img, s=1.0):
    def crop_box(box):
        x0, y0, x1, y1 = box
        gx, gy = GRAB[0], GRAB[1]
        return np.asarray(img.crop((
            int((x0 - gx) * s),
            int((y0 - gy) * s),
            int((x1 - gx) * s),
            int((y1 - gy) * s),
        )))

    C = crop_box(TAB2)
    B = crop_box(TAB)
    if B.size == 0 or C.size == 0:
        return False
    return lime(C).mean() > 0.6 and lime(B).mean() < 0.2


def button_state(text):
    A = re.sub('[^A-Z]', '', (text or '').upper().replace('0', 'O'))
    if re.search('S?TARTLAUND', A):
        return 'stopped'
    if re.search('S?TOPLAUND', A):
        return 'running'
    return None


def read_tab(panel):
    from PIL import ImageOps
    A = panel
    if A.height < 900:
        C = min(2.0, 1300 / max(1, A.height))
        A = A.resize((int(A.width * C), int(A.height * C)), Image.LANCZOS)
    B = []
    for G in (A, ImageOps.invert(A.convert('L')).convert('RGB')):
        D = ocr(G)
        B.append(D)
        E = button_state(D)
        if E:
            return E, B
    return None, B


VARIANTS = [('bin', 2), ('nodollar', 2), ('bin', 3), ('nodollar', 3), ('soft', 3), ('bin', 4), ('soft', 2)]


def number_crop(img, s=1.0):
    A = GRAB
    B, C, D, E = NUMBER
    return img.crop((
        int((B - A[0]) * s),
        int((C - A[1]) * s),
        int((D - A[0]) * s),
        int((E - A[1]) * s),
    ))


def empty_icon(crop):
    A = np.asarray(crop).astype(int)
    C = A[..., 0]
    F = A[..., 1]
    I = A[..., 2]
    if lime(A).mean() > 0.002:
        return False
    B = (abs(C - F) < 14) & (abs(F - I) < 14) & (C > 120) & (C < 215)
    if not (0.002 < B.mean() < 0.03):
        return False
    D, E = np.nonzero(B)
    G, H = B.shape
    if not (0.4 < E.mean() / H < 0.6):
        return False
    if not (0.35 < D.mean() / G < 0.65):
        return False
    if E.max() - E.min() > 0.3 * H:
        return False
    if D.max() - D.min() > 0.8 * G:
        return False
    J = A[~B].mean()
    return J < 80


def strip_dollar(ink):
    E = ink
    D = E.any(axis=0)
    A = 0
    B = []
    while A < len(D):
        if D[A]:
            H = A
            while A < len(D) and D[A]:
                A += 1
            B.append((H, A))
        A += 1
    if len(B) < 2:
        return None
    def I(r):
        A = np.flatnonzero(E[:, r[0]:r[1]].any(axis=1))
        return A[0], A[-1]

    J = [I(a) for a in B]
    C = [b - a + 1 for a, b in J]
    F = [a for a in C[1:] if a >= 0.6 * max(C[1:])]
    if not F:
        return None
    K = float(np.median(F))
    L = B[0][1] - B[0][0]
    M = np.median([
        a[1] - a[0]
        for a, b in zip(B[1:], C[1:])
        if b >= 0.6 * max(C[1:])
    ])
    if C[0] < 1.08 * K or L > 1.6 * M:
        return None
    G = E.copy()
    G[:, :B[1][0]] = 0
    return G


def prepared(crop, kind, k):
    B = np.asarray(crop).astype(int)
    if kind == 'bin':
        C = lime(B).astype(float)
    elif kind == 'nodollar':
        C = strip_dollar(lime(B))
        if C is None:
            return None
        C = C.astype(float)
    else:
        C = np.clip((B[..., 1] - B[..., 2] - 70) / 110.0, 0, 1) * (
            (B[..., 0] > 90) & (B[..., 1] > 120)
        )
    A = Image.fromarray((255 - C * 255).astype(np.uint8)).convert('RGB')
    A = A.resize((A.width * k, A.height * k), Image.LANCZOS)
    D = Image.new('RGB', (A.width + 40, A.height + 40), 'white')
    D.paste(A, (20, 20))
    return D


FIX = str.maketrans({'S': '5', 's': '5', 'O': '0', 'o': '0', 'D': '0', 'l': '1', 'I': '1', 'i': '1', '|': '1', 'B': '8', 'Z': '2', 'z': '2', 'g': '9', ']': '7'})


def parse(text, dollar=True):
    B = dollar
    A = (text or '').replace(' ', '').strip()
    if B:
        if not A.startswith('$'):
            return None
        A = A[1:]
    A = A.translate(FIX)
    if not re.fullmatch(r'\d{1,3}(?:[.,]\d{3})*', A):
        return None
    if not B and A[0] == '0' and A != '0':
        return None
    return int(re.sub('[.,]', '', A))


async def _ocr(im):
    from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.storage.streams import DataWriter
    F = np.asarray(im.convert('RGBA'))[..., [2, 1, 0, 3]].copy()
    A = DataWriter()
    A.write_bytes(F.tobytes())
    G = SoftwareBitmap.create_copy_from_buffer(
        A.detach_buffer(),
        BitmapPixelFormat.BGRA8,
        im.width,
        im.height,
        BitmapAlphaMode.PREMULTIPLIED,
    )
    H = await engine().recognize_async(G)
    return H.text


def ocr(im):
    with OCR_LOCK:
        return asyncio.run(_ocr(im))


def read_image(img, s=1.0):
    I = 'unreadable'
    H = 'value'
    if not is_storage(img, s):
        return 'closed', None
    B = number_crop(img, s)
    if lime(np.asarray(B)).mean() < 0.01:
        if empty_icon(B):
            return H, 0
        return I, []
    C = {}
    D = []
    for E, J in VARIANTS:
        F = prepared(B, E, J)
        if F is None:
            continue
        G = ocr(F)
        D.append(G)
        A = parse(G, dollar=(E != 'nodollar'))
        if A is None:
            continue
        C[A] = C.get(A, 0) + 1
        if C[A] >= 2:
            return H, A
    return I, D


def read(rect):
    A = rect
    A = gamescreen.frame(A)
    K, F, L, G = A
    C = (G - F) / REF_H
    H = scale_box(GRAB, A)
    B = ImageGrab.grab(bbox=H, all_screens=True).convert('RGB')
    D, I = read_image(B, C)
    if D == 'closed' and is_laundering_tab(B, C):
        E = ImageGrab.grab(bbox=scale_box(PANEL, A), all_screens=True).convert('RGB')
        J, M = read_tab(E)
        return 'ltab', J, E
    return D, I, B
