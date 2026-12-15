"""benchread - screen timer readout (disabled: timers are entered on the Workbenches page)."""


def available():
    return False


def find_timers(img):
    return []


def agree(prev, cur, dt):
    return set()
