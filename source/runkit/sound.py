import ctypes
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, 'assets', 'sounds', 'ding.mp3')
USER_DIR = os.path.join(HERE, 'sounds')
TYPES = 'Sound files (*.mp3 *.wav *.wma *.m4a *.aac)'
SOUNDS = {
    'alert': {'default': DEFAULT, 'name': 'Ding', 'file': 'sound_file', 'volume': 'sound_volume', 'vol': 0.35},
    'start': {'default': os.path.join(HERE, 'assets', 'sounds', 'pop.mp3'), 'name': 'Pop', 'file': 'start_sound_file', 'volume': 'start_sound_volume', 'vol': 0.35},
    'raid': {'default': os.path.join(HERE, 'assets', 'sounds', 'raid.wav'), 'name': 'Siren', 'file': 'raid_sound_file', 'volume': 'raid_sound_volume', 'vol': 0.8},
}
_winmm = ctypes.WinDLL('winmm')
_winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_void_p]


def mci(cmd):
    buf = ctypes.create_unicode_buffer(256)
    err = _winmm.mciSendStringW(cmd, buf, 255, None)
    return (err, buf.value)


def sound_path(cfg, which='alert'):
    path = cfg.get(SOUNDS[which]['file'])
    if path and os.path.isfile(path):
        return path
    return SOUNDS[which]['default']


def sound_volume(cfg, which='alert'):
    return float(cfg.get(SOUNDS[which]['volume'], SOUNDS[which]['vol']))


def is_default(cfg, which='alert'):
    return sound_path(cfg, which) == SOUNDS[which]['default']


def sound_name(cfg, which='alert'):
    if is_default(cfg, which):
        return f"{SOUNDS[which]['name']} (built in)"
    name = os.path.splitext(os.path.basename(sound_path(cfg, which)))[0]
    return name if len(name) <= 22 else name[:21] + '\u2026'


def keep_copy(src):
    os.makedirs(USER_DIR, exist_ok=True)
    dst = os.path.join(USER_DIR, os.path.basename(src))
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)
    return dst


class Player:
    def __init__(self, log=print, alias='runkit_alert'):
        self.log = log
        self.alias = alias
        self.opened = None

    def load(self, path):
        if self.opened == path:
            return True
        self.close()
        err, _msg = mci(f'open "{path}" type mpegvideo alias {self.alias}')
        if err:
            self.log(f'sound: cannot open {path} (mci {err})')
            return False
        self.opened = path
        return True

    def length_ms(self, path):
        if not self.load(path):
            return None
        err, out = mci(f'status {self.alias} length')
        return int(out) if not err and out.isdigit() else None

    def play(self, path, volume):
        if not self.load(path):
            return False
        mci(f'setaudio {self.alias} volume to {int(max(0.0, min(1.0, volume)) * 1000)}')
        err, _msg = mci(f'play {self.alias} from 0')
        if err:
            self.log(f'sound: cannot play {path} (mci {err})')
        return not err

    def close(self):
        if self.opened:
            mci(f'close {self.alias}')
            self.opened = None
