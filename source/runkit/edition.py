import importlib.util
import os
try:
    import rk_runtime
except ImportError:
    rk_runtime = None

EDITION = (getattr(rk_runtime, 'EDITION', '') if rk_runtime else '') or os.environ.get('RUNKIT_EDITION', 'vip')

def _vip_code_present():
    try:
        return all(importlib.util.find_spec(name) is not None for name in ('growscan', 'raid', 'phone', 'benches'))
    except Exception:
        return False

VIP = EDITION != 'free' and _vip_code_present()
USER = (getattr(rk_runtime, 'USER', '') if rk_runtime else '') or os.environ.get('RUNKIT_USER', '')
GET_VIP_URL = 'https://discord.com/channels/1581508968734269552/1581553337273421924'
PRICE_NOTE = 'once, yours for good'
VIP_PAGES = ('grow', 'bench', 'raid')
VIP_LOOKS = ('gradient', 'animated', 'rainbow')
VIP_GUIDE_STEPS = ('grow', 'bench', 'raid', 'phone')
PITCH = {
    'grow': (
        'Every grow table, timed.',
        'Know when each table is ready, and when it will be, without walking over',
        ['Timers for every table on both farms, from one quick scan', 'An alert when a table is ready, and a heads-up before', 'What your farm is worth right now'],
    ),
    'bench': (
        'Cargo opening timers.',
        'See when every workbench opens, with your upgrades counted in',
        ['A timer for each slot, read from the game log', 'An alert the moment cargo is open', 'Reads the timers over your benches to stay exact'],
    ),
    'raid': (
        'Know the second you are raided.',
        'A loud alarm and a phone ping when the red shield shows on your minimap',
        ['Works while you are tabbed out', 'Raid, timer and laundering alerts on your phone through Discord', 'Anti-AFK keeps you in the server while you are away'],
    ),
}
VIP_SEARCH = [
    ('Grow timers', 'grow'),
    ('Scan plants', 'grow'),
    ('Harvest detection', 'grow'),
    ('Heads-up before ready', 'grow'),
    ('Workbench timers', 'bench'),
    ('Read bench timers off the screen', 'bench'),
    ('Raid alarm', 'raid'),
    ('Test the alarm', 'raid'),
    ('Stay online (Anti-AFK)', 'raid'),
    ('Phone alerts', 'raid'),
    ('Link your phone', 'raid'),
]
PERKS = ['Grow timers', 'Workbench timers', 'Raid alarm', 'Phone alerts', 'Anti-AFK', 'VIP looks']

def look_cfg(cfg):
    mode = cfg.get('accent_mode')
    if VIP:
        return cfg
    if mode in VIP_LOOKS:
        return dict(cfg, accent_mode='solid')
    return cfg

def label():
    return 'VIP' if VIP else 'Free'
