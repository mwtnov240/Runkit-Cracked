from PIL import Image, ImageEnhance, ImageFilter, ImageGrab
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPixmap

SHRINK = 6
BLUR = 5
COLOR = 1.5
KNEE = 64
SQUASH = 0.2
CURVE = [i if i <= KNEE else int(KNEE + (i - KNEE) * SQUASH) for i in range(256)] * 3

def blur_image(img, size):
    mode = 'RGB'
    src = img
    small = src.convert(mode).resize((max(1, src.width // SHRINK), max(1, src.height // SHRINK)), Image.BOX)
    small = ImageEnhance.Color(small).enhance(COLOR)
    small = small.filter(ImageFilter.GaussianBlur(BLUR))
    small = small.point(CURVE)
    qimg = QImage(small.tobytes('raw', mode), small.width, small.height, small.width * 3, QImage.Format_RGB888).copy()
    return QPixmap.fromImage(qimg.scaled(int(size[0]), int(size[1]), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))

def capture(at):
    screen = QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()
    geo = screen.geometry()
    ratio = screen.devicePixelRatio()
    bbox = (geo.x(), geo.y(), geo.x() + round(geo.width() * ratio), geo.y() + round(geo.height() * ratio))
    shot = ImageGrab.grab(bbox=bbox, all_screens=True)
    return (blur_image(shot, (geo.width(), geo.height())), geo)
