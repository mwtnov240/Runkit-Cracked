"""Talks to the RUNKIT license API (the bot on Railway). Everything is HTTPS + JSON; builds stream in chunks."""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from . import API, VERSION, trust
from .payload import PY

trust.install()

UA = f'RUNKIT-Loader/{VERSION}'


def base():
    if not getattr(sys, 'frozen', False) and os.environ.get('RUNKIT_API'):
        return os.environ['RUNKIT_API'].rstrip('/')
    return API


class ApiError(Exception):
    def __init__(self, code, status=0, data=None):
        super().__init__(code)
        self.code, self.status, self.data = code, status, data or {}


def call(path, body=None, timeout=15):
    """POST (or GET with body=None) -> (dict, ms). Raises ApiError('offline') when the server can't be reached."""
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base() + path, data=data,
                                 method='GET' if body is None else 'POST',
                                 headers={'Content-Type': 'application/json', 'User-Agent': UA})
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            out = json.loads(r.read() or b'{}')
        return out, round((time.monotonic() - t0) * 1000)
    except urllib.error.HTTPError as e:
        try:
            d = json.loads(e.read() or b'{}')
        except Exception:
            d = {}
        raise ApiError(d.get('error') or f'http_{e.code}', e.code, d)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ApiError('offline', 0, {'why': trust.why(e)})


def start_code(port=None):
    """A sign-in: the /link code, and with a port the Discord page to open in the browser ('oauth')."""
    return call('/v1/loader/code', {'port': port} if port else {})[0]


def poll_code(poll, hwid):
    """/v1/loader/code/poll"""
    return call('/v1/loader/code/poll', {'poll': poll, 'hwid': hwid})[0]


def dm_start(poll, name):
    """Approve in a Discord DM: the bot DMs the person with this Discord name three numbers. Answers state 'sent'
with the number to show, or why not ('not_found', 'dms_closed', 'slow_down', ...)."""
    return call('/v1/loader/code/dm', {'poll': poll, 'name': name})[0]


def app_sign_in(poll, got, hwid):
    """Authorize in the Discord app gave a code (with its PKCE verifier): the server exchanges it and signs in."""
    return call('/v1/loader/discord/app', {
        'poll': poll, 'code': got['code'], 'redirect': got['redirect'], 'verifier': got['verifier'], 'hwid': hwid,
    })[0]


def complete_code(poll, k, hwid):
    """The browser handed back k after Discord: finish the sign-in."""
    return call('/v1/loader/code/complete', {'poll': poll, 'k': k, 'hwid': hwid})[0]


def redeem(refresh, hwid, code):
    """A VIP redeem code: VIP goes on the signed-in Discord account."""
    return call('/v1/loader/redeem', {'refresh': refresh, 'hwid': hwid, 'code': code})[0]


def session(refresh, hwid, channel):
    """/v1/loader/session"""
    return call('/v1/loader/session', {
        'refresh': refresh, 'hwid': hwid, 'channel': channel, 'loader': VERSION, 'py': PY,
    })


def heartbeat(refresh, hwid, build, channel):
    """Stays signed in while RUNKIT runs."""
    return call('/v1/loader/heartbeat', {
        'refresh': refresh, 'hwid': hwid, 'build': build, 'channel': channel,
    })[0]


def sign_out(refresh):
    """Signs out everywhere."""
    return call('/v1/loader/signout', {'refresh': refresh})[0]


def download(url, ticket, dest, size, progress=None, cancelled=lambda: False):
    """Streams url to dest, picking up from dest.part if a past download stopped. progress(done, total)."""
    part = dest + '.part'
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have > size:
        os.remove(part)
        have = 0
    headers = {'User-Agent': UA}
    if ticket:
        headers['Authorization'] = f'Bearer {ticket}'
    if have:
        headers['Range'] = f'bytes={have}-'
    req = urllib.request.Request(base() + url, headers=headers)
    try:
        r = urllib.request.urlopen(req, timeout=30)
    except urllib.error.HTTPError as e:
        if e.code == 416:
            os.remove(part)
            return download(url, ticket, dest, size, progress, cancelled)
        raise ApiError('download_failed', e.code)
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ApiError('offline', 0, {'why': trust.why(e)})
    with r:
        if have and r.status != 206:
            have = 0
        with open(part, 'ab' if have else 'wb') as f:
            done = have
            while True:
                if cancelled():
                    raise ApiError('cancelled')
                try:
                    chunk = r.read(65536)
                except (TimeoutError, OSError) as e:
                    raise ApiError('offline', 0, {'why': trust.why(e)})
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, size)
    if os.path.getsize(part) != size:
        raise ApiError('download_short')
    os.replace(part, dest)
