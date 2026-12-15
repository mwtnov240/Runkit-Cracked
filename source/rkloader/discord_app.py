"""Sign in with Discord inside the Discord app, through Discord's Social SDK (vendor/discord_sdk, bundled in the exe as
discord_sdk/discord_partner_sdk.dll). With the Discord desktop app running, Authorize opens in Discord itself; the
code comes back here with the PKCE verifier and goes to the server, which exchanges it with the client secret.
Without the SDK, or without the Discord app running, available() is False and the loader uses its browser sign-in."""

import ctypes
import os
import sys
from ctypes import CFUNCTYPE, POINTER, Structure, byref, c_bool, c_size_t, c_uint8, c_uint64, c_void_p

DLL = 'discord_partner_sdk.dll'
SCOPES = 'identify guilds.join'


class _Obj(Structure):
    _fields_ = [('opaque', c_void_p)]


class _Str(Structure):
    _fields_ = [('ptr', POINTER(c_uint8)), ('size', c_size_t)]


_AuthCb = CFUNCTYPE(None, POINTER(_Obj), _Str, _Str, c_void_p)
_FreeFn = CFUNCTYPE(None, c_void_p)
_lib = None


def dll_path():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for base in (getattr(sys, '_MEIPASS', None), os.path.join(here, 'vendor') if here else None):
        p = os.path.join(base, 'discord_sdk', DLL) if base else None
        if p and os.path.isfile(p):
            return p
    return None


def _load():
    global _lib
    if _lib is None:
        _lib = False
        p = dll_path()
        if p:
            try:
                lib = ctypes.CDLL(p)
                P = POINTER(_Obj)
                for name, args, res in (
                    ('Discord_Client_Init', [P], None),
                    ('Discord_Client_Drop', [P], None),
                    ('Discord_Client_SetApplicationId', [P, c_uint64], None),
                    ('Discord_Client_CreateAuthorizationCodeVerifier', [P, P], None),
                    ('Discord_Client_Authorize', [P, P, _AuthCb, _FreeFn, c_void_p], None),
                    ('Discord_Client_AbortAuthorize', [P], None),
                    ('Discord_AuthorizationCodeVerifier_Verifier', [P, POINTER(_Str)], None),
                    ('Discord_AuthorizationCodeVerifier_Challenge', [P, P], None),
                    ('Discord_AuthorizationCodeVerifier_Drop', [P], None),
                    ('Discord_AuthorizationCodeChallenge_Drop', [P], None),
                    ('Discord_AuthorizationArgs_Init', [P], None),
                    ('Discord_AuthorizationArgs_Drop', [P], None),
                    ('Discord_AuthorizationArgs_SetClientId', [P, c_uint64], None),
                    ('Discord_AuthorizationArgs_SetScopes', [P, _Str], None),
                    ('Discord_AuthorizationArgs_SetCodeChallenge', [P, P], None),
                    ('Discord_ClientResult_Successful', [P], c_bool),
                    ('Discord_ClientResult_Error', [P, POINTER(_Str)], None),
                    ('Discord_ClientResult_Drop', [P], None),
                    ('Discord_Free', [c_void_p], None),
                    ('Discord_RunCallbacks', [], None),
                ):
                    f = getattr(lib, name)
                    f.argtypes = args
                    f.restype = res
                _lib = lib
            except (OSError, AttributeError):
                _lib = False
    return _lib or None


def loadable():
    return _load() is not None


def discord_running():
    r"""The Discord desktop app is open (it listens on \\.\pipe\discord-ipc-0..9)."""
    try:
        return any(n.startswith('discord-ipc-') for n in os.listdir('\\\\.\\pipe\\'))
    except OSError:
        return False


def available():
    return discord_running() and loadable()


def _text(s):
    if s.ptr and s.size:
        return ctypes.string_at(s.ptr, s.size).decode('utf-8', 'replace')
    return ''


class Authorize:
    """One sign-in in the Discord app. pump() runs the SDK's callbacks (every ~50 ms on the GUI thread) and returns
the result once Discord answers: {'code', 'redirect', 'verifier'}, or {'error': text}. cancel() stops it."""

    def __init__(self, app_id):
        lib = _load()
        if not lib:
            raise RuntimeError('Discord SDK not available')
        self.lib = lib
        self.result = None
        self.live = True
        app_id = c_uint64(int(app_id))
        self.client, self.ver, self.chal, self.args = _Obj(), _Obj(), _Obj(), _Obj()
        lib.Discord_Client_Init(byref(self.client))
        lib.Discord_Client_SetApplicationId(byref(self.client), app_id)
        lib.Discord_Client_CreateAuthorizationCodeVerifier(byref(self.client), byref(self.ver))
        s = _Str()
        lib.Discord_AuthorizationCodeVerifier_Verifier(byref(self.ver), byref(s))
        self.verifier = _text(s)
        lib.Discord_Free(ctypes.cast(s.ptr, c_void_p))
        lib.Discord_AuthorizationCodeVerifier_Challenge(byref(self.ver), byref(self.chal))
        lib.Discord_AuthorizationArgs_Init(byref(self.args))
        lib.Discord_AuthorizationArgs_SetClientId(byref(self.args), app_id)
        scopes = SCOPES.encode()
        self._scopes = (c_uint8 * len(scopes)).from_buffer_copy(scopes)
        lib.Discord_AuthorizationArgs_SetScopes(
            byref(self.args),
            _Str(ctypes.cast(self._scopes, POINTER(c_uint8)), len(scopes)))
        lib.Discord_AuthorizationArgs_SetCodeChallenge(byref(self.args), byref(self.chal))
        self._cb = _AuthCb(self._answer)
        self._free = _FreeFn(lambda p: None)
        lib.Discord_Client_Authorize(byref(self.client), byref(self.args), self._cb, self._free, None)

    def _answer(self, result, code, redirect, _user):
        lib = self.lib
        try:
            if lib.Discord_ClientResult_Successful(result):
                self.result = {'code': _text(code), 'redirect': _text(redirect), 'verifier': self.verifier}
            else:
                e = _Str()
                lib.Discord_ClientResult_Error(result, byref(e))
                self.result = {'error': _text(e) or 'failed'}
                lib.Discord_Free(ctypes.cast(e.ptr, c_void_p))
        finally:
            lib.Discord_ClientResult_Drop(result)
            lib.Discord_Free(ctypes.cast(code.ptr, c_void_p))
            lib.Discord_Free(ctypes.cast(redirect.ptr, c_void_p))

    def pump(self):
        if not self.live:
            return None
        self.lib.Discord_RunCallbacks()
        if self.result is not None:
            self.close()
        return self.result

    def cancel(self):
        if self.live:
            self.lib.Discord_Client_AbortAuthorize(byref(self.client))
            self.lib.Discord_RunCallbacks()
            self.close()

    def close(self):
        if self.live:
            self.live = False
            lib = self.lib
            lib.Discord_AuthorizationArgs_Drop(byref(self.args))
            lib.Discord_AuthorizationCodeChallenge_Drop(byref(self.chal))
            lib.Discord_AuthorizationCodeVerifier_Drop(byref(self.ver))
            lib.Discord_Client_Drop(byref(self.client))


def cancelled(error):
    e = (error or '').lower()
    return any(w in e for w in ('denied', 'cancel', 'reject', 'closed'))
