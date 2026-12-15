import copy
import json
import os
import safejson

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(HERE, 'config.json')
SECTIONS = [
    ('net', 'Net after drills'),
    ('bring', 'What to bring'),
    ('sometimes', 'Sometimes also'),
    ('also_here', 'Also in this building'),
    ('notes', 'Notes'),
    ('sell', 'Sell price and verdict'),
]
SPARE = ('sometimes', 'also_here', 'notes')
DEFAULTS = {
    'config_version': 7,
    'lang': 'en',
    'game_window_title': 'ROB RUN',
    'menu_key': 'F4',
    'toggle_key': 'F10',
    'quit_key': 'CTRL+F8',
    'key_cards_key': '',
    'cargo_cards_key': '',
    'grow_key': '',
    'bench_key': '',
    'launder_key': '',
    'states_key': '',
    'cards_enabled': True,
    'card_side': 'right',
    'card_layout': 'compact',
    'card_scale': 1.0,
    'still_ms': 110,
    'show': {section: section not in SPARE for section, label in SECTIONS},
    'ui_scale': 1.0,
    'game_screen': 'auto',
    'min_score': 0.7,
    'min_gap': 0.04,
    'save_unsure_captures': True,
    'accent': '#FF1F4B',
    'accent_mode': 'gradient',
    'accent_speed': 'normal',
    'accent2': '#1A63FF',
    'menu_bg': None,
    'recent_colors': [],
    'menu_opacity': 0.96,
    'watermark': 'corner',
    'only_over_game': True,
    'display': 'overlay',
    'panel_toasts': True,
    'start_with_windows': False,
    'startup_popup': True,
    'open_menu_on_launch': False,
    'grow_recorder': True,
    'grow_alert': 'each',
    'grow_alert_tables': True,
    'grow_alert_farms': True,
    'grow_alert_harvest': True,
    'grow_heads_up': 0,
    'grow_alert_windows': True,
    'grow_alert_sound': False,
    'sound_ready': True,
    'sound_soon': False,
    'sound_harvest': False,
    'sound_volume': 0.35,
    'sound_file': None,
    'start_sound': True,
    'start_sound_volume': 0.35,
    'start_sound_file': None,
    'raid_watch': True,
    'raid_background': True,
    'raid_sound': True,
    'raid_sound_volume': 0.8,
    'raid_sound_file': None,
    'raid_repeat': True,
    'raid_windows': True,
    'raid_flash': True,
    'raid_pop_seconds': 20,
    'phone_bot': True,
    'phone_bot_key': '',
    'phone_bot_name': '',
    'phone_link_with': 'bot',
    'phone_ntfy': True,
    'phone_links': {},
    'phone_ntfy_topic': '',
    'phone_discord': True,
    'phone_discord_url': '',
    'phone_when': 'away',
    'phone_repeat': True,
    'phone_game_closed': True,
    'phone_keep_awake': True,
    'phone_send_grow': True,
    'phone_send_bench': True,
    'phone_send_launder': True,
    'phone_send_kick': True,
    'phone_send_servers': False,
    'guide_done': {},
    'guide_seen': False,
    'guide_strip_hidden': False,
    'afk_guard': False,
    'afk_every': 5,
    'afk_random': True,
    'afk_mouse': 'circle',
    'afk_keys': 'ws',
    'grow_alert_seconds': 9,
    'grow_sync_harvest': True,
    'grow_harvest_gap': 7.0,
    'grow_farms': 1,
    'grow_reservoir': False,
    'bench_watch': True,
    'bench_read_screen': True,
    'bench_alert_each': True,
    'bench_alert_all': True,
    'bench_pop_placed': True,
    'launder_alert_done': True,
    'launder_alert_soon': False,
    'launder_pop_aim': True,
    'launder_read': True,
    'states_read': True,
    'states_online': True,
    'states_menu': True,
    'states_autoscroll': False,
    'states_sort': 'age',
    'states_desc': False,
    'states_snaps': True,
    'states_alert_hour': True,
    'states_alert_ten': True,
    'states_alert_new': False,
    'launder_snaps': True,
    'menu_theme': 'runkit',
    'menu_colors': 'colorful',
    'menu_corners': 'soft',
    'menu_sidebar': 'full',
    'menu_size': 'normal',
    'grow_farm_here': 1,
    'hud_style': 'runkit',
    'hud_colors': 'rarity',
    'hud_corners': 'soft',
    'hud_opacity': 0.94,
    'hud_icons': True,
    'hud_shadow': True,
    'key_cards': True,
    'cargo_cards': True,
    'cargo_card_seconds': 6,
    'cargo_card_delay': 0.4,
    'cargo_card_side': 'left',
    'menu_pos': None,
}

def load():
    legacy_key = 'quit_with_ctrl_toggle'
    base = copy.deepcopy(DEFAULTS)
    cfg = {}
    if os.path.exists(PATH):
        cfg = safejson.read(PATH)
        if not isinstance(cfg, dict):
            cfg = {}
    if cfg and cfg.get('config_version', 1) < 2:
        if cfg.get('card_side') == 'right':
            cfg['card_side'] = 'auto'
        if cfg.get(legacy_key, True):
            cfg['quit_key'] = 'CTRL+' + cfg.get('toggle_key', 'F8')
        cfg.pop(legacy_key, None)
        cfg['config_version'] = 2
    if cfg and cfg.get('config_version', 1) < 3:
        if cfg.get('card_side') == 'auto':
            cfg['card_side'] = 'right'
        cfg['card_layout'] = 'compact'
        cfg.setdefault('show', {}).update({key: False for key in SPARE})
        cfg['config_version'] = 3
    if cfg and cfg.get('config_version', 1) < 4:
        if cfg.get('toggle_key') == 'F8':
            cfg['toggle_key'] = 'F10'
        cfg['config_version'] = 4
    if cfg and cfg.get('config_version', 1) < 5:
        if cfg.get('cargo_card_delay') == 0.8:
            cfg['cargo_card_delay'] = 0.4
        cfg['config_version'] = 5
    if cfg and cfg.get('config_version', 1) < 6:
        if cfg.get('sound_volume') == 0.7:
            cfg['sound_volume'] = 0.35
        cfg['config_version'] = 6
    if cfg and cfg.get('config_version', 1) < 7:
        if cfg.get('min_score') == 0.8:
            cfg['min_score'] = 0.7
        cfg['config_version'] = 7
    show = dict(base['show'])
    show.update(cfg.get('show', {}))
    base.update(cfg)
    base['show'] = show
    save(base)
    return base

def save(cfg):
    safejson.write(PATH, cfg)
