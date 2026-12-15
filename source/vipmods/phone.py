"""phone - phone alerts through ntfy.sh topics or Discord webhooks (+ link codes, pager)."""
import json
import queue
import secrets
import threading
import time
import urllib.request


AWAY = 60.0
NAMES = {"ntfy": "ntfy", "discord": "Discord webhook", "bot": "Discord DM"}
BOT_ERRORS = {"unlinked": "unlinked"}
_LINK_PREFIX = "phone_"


def valid_topic(s):
    s = str(s or "").strip()
    if not (3 <= len(s) <= 64):
        return False
    return all(c.isalnum() or c in "-_" for c in s)


def new_topic():
    return "runkit-" + secrets.token_hex(8)


def _valid_webhook(url):
    u = str(url or "").strip()
    return u.startswith("https://") and ("discord.com/api/webhooks/" in u or "discordapp.com/api/webhooks/" in u)


def link_key(cfg, ch):
    try:
        if ch == "ntfy":
            t = str(cfg.get("phone_ntfy_topic", "") or "").strip()
            return t if valid_topic(t) else ""
        if ch == "discord":
            u = str(cfg.get("phone_discord_url", "") or "").strip()
            return u if _valid_webhook(u) else ""
        if ch == "bot":
            return str(cfg.get("phone_bot_key", "") or "").strip()
    except Exception:
        pass
    return ""


def linked_any(cfg):
    try:
        return bool(link_key(cfg, "ntfy") or link_key(cfg, "discord") or link_key(cfg, "bot"))
    except Exception:
        return False


def wants(cfg, kind):
    try:
        if kind == "kick":
            return bool(cfg.get("phone_send_kick", True))
        if kind in ("grow", "bench", "launder", "servers"):
            return bool(cfg.get("phone_send_" + kind, True))
        return True
    except Exception:
        return True


def _http_post(url, data, headers, timeout=10):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        r.read()
    return True


def _send_ntfy(topic, title, line, urgent=False):
    try:
        url = "https://ntfy.sh/" + str(topic)
        title = str(title or "RUNKIT")[:120]
        body = str(line or "").encode("utf-8", "replace")
        headers = {
            "User-Agent": "RUNKIT-alerts/1.0",
            "Title": title.encode("ascii", "replace").decode("ascii") or "RUNKIT",
            "Priority": "urgent" if urgent else "default",
            "Content-Type": "text/plain; charset=utf-8",
        }
        return _http_post(url, body, headers)
    except Exception:
        return False


def _send_discord(url, title, line, urgent=False):
    try:
        payload = {"content": "**%s**\n%s" % (str(title or "RUNKIT")[:250], str(line or "")[:1500])}
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": "RUNKIT-alerts/1.0"}
        return _http_post(url, data, headers)
    except Exception:
        return False


class Phone:
    def __init__(self, cfg, log=None):
        self.cfg = cfg if cfg is not None else {}
        self.log = log or (lambda *a: None)
        self._q = queue.Queue()
        self._lock = threading.Lock()

    def ready(self):
        return bool(link_key(self.cfg, "ntfy") or link_key(self.cfg, "discord") or link_key(self.cfg, "bot"))

    def channels(self):
        out = []
        if link_key(self.cfg, "ntfy"):
            out.append("ntfy")
        if link_key(self.cfg, "discord"):
            out.append("discord")
        return out

    def _dispatch(self, chs, title, line, kind, urgent):
        names = []
        for ch in chs:
            key = link_key(self.cfg, ch)
            if not key:
                continue
            names.append((ch, NAMES.get(ch, ch), key))
        if not names:
            return

        def work():
            parts = []
            for ch, disp, key in names:
                if ch == "ntfy":
                    ok = _send_ntfy(key, title, line, urgent)
                elif ch == "discord":
                    ok = _send_discord(key, title, line, urgent)
                else:
                    ok = False
                parts.append((disp, bool(ok), disp))
            self._q.put((time.time(), kind, parts))

        threading.Thread(target=work, daemon=True, name="runkit-phone").start()

    def send(self, title, line, kind="alert", urgent=False):
        chs = self.channels()
        if link_key(self.cfg, "bot"):
            chs.append("bot")
        self._dispatch(chs, title, line, kind, urgent)

    def send_one(self, ch, title, line, kind="alert"):
        self._dispatch([ch], title, line, kind, False)

    def drain(self):
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                break
        return out

    def bot_call(self, path, *args, **kwargs):
        return {}


class Pager:
    """Decides when a raid alert / reminder should go to the phone."""

    def __init__(self):
        self._start = None
        self._first_sent = False
        self._last = 0.0

    def step(self, now, active, started, away, repeat=True):
        if not active or not started:
            if not active:
                self._start = None
                self._first_sent = False
                self._last = 0.0
            return None
        if self._start != started:
            self._start = started
            self._first_sent = False
            self._last = 0.0
        if not self._first_sent:
            if away:
                self._first_sent = True
                self._last = now
                return "first"
            return None
        if not repeat:
            return None
        try:
            every = float(repeat or 10)
        except Exception:
            every = 10.0
        if every < 1:
            every = 1.0
        # config value is minutes (phone_repeat); keep minutes semantics
        if now - self._last >= every * 60.0:
            self._last = now
            return "again"
        return None


class Linker:
    """Link codes: send a code to the chosen channel, type it back in RUNKIT to link it."""

    def __init__(self):
        self.pending = None

    def start(self, ch, key, now=None):
        now = time.time() if now is None else now
        code = "%06d" % secrets.randbelow(1000000)
        self.pending = {"ch": ch, "key": key, "code": code, "until": now + 600.0, "now": now}
        return code

    def waiting(self, now=None):
        now = time.time() if now is None else now
        p = self.pending
        if not p or now > p["until"]:
            return (None, None)
        return (p["ch"], p["code"])

    def check(self, text, cfg, now=None):
        now = time.time() if now is None else now
        p = self.pending
        if not p:
            return None
        if now > p["until"]:
            self.pending = None
            return "expired"
        if str(text or "").strip() != str(p["code"]):
            return None
        try:
            links = dict(cfg.get("phone_links") or {})
            links[p["ch"]] = p["key"]
            cfg["phone_links"] = links
        except Exception:
            pass
        self.pending = None
        return "linked"


class BotLink:
    """'Link with Discord DM' is a server-side bot feature; unavailable offline -> report an error."""

    def __init__(self):
        self._q = queue.Queue()

    def start(self):
        self._q.put(("error", "offline build: use an ntfy topic or Discord webhook"))

    def cancel(self):
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def drain(self):
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                break
        return out
