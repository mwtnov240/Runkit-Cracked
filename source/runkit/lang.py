import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
LANG_DIR = os.path.join(HERE, 'lang')
LANGS = [('en', 'English'), ('es', 'Español'), ('pt', 'Português'), ('fr', 'Français'), ('de', 'Deutsch'), ('ru', 'Русский'), ('tr', 'Türkçe'), ('id', 'Indonesia'), ('ja', '日本語'), ('zh', '中文'), ('ar', 'العربية')]
NAMES = dict(LANGS)
CODES = [code for code, _ in LANGS]
SCRIPT_FONTS = {'ja': ['Yu Gothic UI', 'Meiryo', 'MS Gothic', 'Noto Sans JP', 'Noto Sans CJK JP'], 'zh': ['Microsoft YaHei UI', 'Microsoft YaHei', 'Noto Sans SC', 'Noto Sans CJK SC'], 'ar': ['Segoe UI', 'Tahoma', 'Noto Sans Arabic']}
RTL = {'ar'}
LANG = 'en'
_cat = {}

def _load(code):
    if code in ('en', '') or code is None:
        return {}
    path = os.path.join(LANG_DIR, code + '.json')
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}

def set_lang(code):
    global LANG, _cat
    LANG = code if code in NAMES else 'en'
    _cat = _load(LANG)
    try:
        import theme
        theme.LANG_FAMILIES = SCRIPT_FONTS.get(LANG, [])
        theme.LANG_FONT_FIRST = LANG in ('ja', 'zh')
        theme._fonts.clear()
    except Exception:
        pass
    return LANG

def T(s):
    if LANG == 'en' or not s or not isinstance(s, str):
        return s
    return _cat.get(s, s)

def is_rtl():
    return LANG in RTL

def name(code):
    return NAMES.get(code, code)
