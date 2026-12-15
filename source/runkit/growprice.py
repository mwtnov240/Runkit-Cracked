BAG_PRICE = {'U': 4000, 'E': 6000, 'L': 8000}
MATURE = {'U': 30000, 'E': 45000, 'L': 60000}

def bags_per_bush(cfg=None):
    cfg = cfg or {}
    if cfg.get('grow_reservoir'):
        return (2, 6, 3.75)
    return (2, 4, 3.0)

def bag_price(rarity, cfg=None):
    cfg = cfg or {}
    return BAG_PRICE.get(rarity, 0)
