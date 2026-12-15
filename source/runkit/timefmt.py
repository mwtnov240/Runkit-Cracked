import time

def clock(at):
    return time.strftime('%I:%M %p', time.localtime(at)).lstrip('0')
