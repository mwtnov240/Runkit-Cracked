import os
import re
from PySide6.QtCore import QObject, Signal

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_LOG = os.path.join(os.path.expanduser('~'), 'AppData', 'LocalLow', 'Kefir', 'ROB RUN', 'Player.log')
TS = re.compile('^\\[(\\d{4}-\\d\\d-\\d\\d \\d\\d:\\d\\d:\\d\\d)\\.(\\d+)\\]')
TARGET = re.compile('^\\[Info\\] Use target: (\\S+) via (\\S+)')
ROLE = re.compile('^\\[Info\\] (?:Init role: (\\w+)|Role changed: \\w+ -> (\\w+))')
STATE = re.compile('^\\[Info\\] Change state: (\\w+) -> (\\w+)')
HANDS = re.compile('^\\[Info\\] Item (taken in hands|removed from hands|switched): (.+)')
NETSTEP = re.compile('^\\[Network\\] NetworkStep - Changed on "(\\w+)"')
TRUNK = 'CarTrunkTargetProvider'
SHELF = 'ShelvingTargetProvider'


class LogTail:
    def __init__(self, path=GAME_LOG):
        self.path = path
        self.pos = None
        self.buf = b''

    def read(self):
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return []
        if self.pos is None:
            self.pos = size
            return []
        if size < self.pos:
            self.pos = 0
            self.buf = b''
        if size == self.pos:
            return []
        try:
            with open(self.path, 'rb') as f:
                f.seek(self.pos)
                data = f.read(min(size - self.pos, 4194304))
        except OSError:
            return []
        self.pos += len(data)
        parts = (self.buf + data).split(b'\n')
        self.buf = parts.pop()
        return [line.decode('utf-8', 'ignore').rstrip('\r') for line in parts]


class LogWatcher(QObject):
    event = Signal(dict)

    def __init__(self, path=GAME_LOG):
        super().__init__()
        self.tail = LogTail(path)
        self.stamp = None
        self.role = None
        self.target = None
        self.net = None
        self.primed = []
        self.prime()

    def prime(self, back=3145728):
        try:
            size = os.path.getsize(self.tail.path)
            with open(self.tail.path, 'rb') as f:
                f.seek(max(0, size - back))
                data = f.read(size - max(0, size - back))
        except OSError:
            return
        self.primed = self.parse(data.decode('utf-8', 'ignore').splitlines())
        self.tail.pos = size
        self.tail.buf = b''

    def parse(self, lines):
        role = 'role'
        at = 'at'
        kind = 'kind'
        events = []
        for line in lines:
            m = TS.match(line)
            if m:
                self.stamp = f'{m.group(1)}.{m.group(2)[:3]}'
                continue
            if line.startswith('[Network] NetworkStep'):
                m = NETSTEP.match(line)
                if m:
                    self.net = m.group(1)
                    events.append({kind: 'net', 'step': m.group(1), at: self.stamp})
                continue
            if not line.startswith('[Info]'):
                continue
            m = TARGET.match(line)
            if m:
                self.target = m.group(1)
                events.append({kind: 'target', 'name': m.group(1), 'via': m.group(2), at: self.stamp})
                continue
            m = ROLE.match(line)
            if m:
                self.role = m.group(1) or m.group(2)
                events.append({kind: role, role: self.role, at: self.stamp})
                continue
            m = STATE.match(line)
            if m:
                events.append({kind: 'state', 'from': m.group(1), 'to': m.group(2), at: self.stamp})
                continue
            m = HANDS.match(line)
            if m:
                events.append({kind: 'hands', 'what': m.group(1), 'item': m.group(2).strip(), at: self.stamp})
        return events

    def poll(self):
        for ev in self.parse(self.tail.read()):
            self.event.emit(ev)
