# RUNKIT Loader crack hook. This source is compiled with Python 3.14 and
# injected as the PyInstaller entry script ("RUNKITLoader") of a patched copy
# of RUNKITLoader.exe. It runs before rkloader.__main__.main().
#
# With the baked defaults the loader behaves like the normal app (Discord
# sign-in button, browser/DM/code sign-in) but forces vip/tester runtime flags,
# ignores heartbeat stop/kill states, blocks self-update overwriting the crack,
# launches RUNKIT automatically once ready, and saves the last server session
# (build manifest/sig/key) to %LOCALAPPDATA%\RUNKIT\last_session.json.
#
# Configuration (in increasing priority):
#   1. DEFAULT_CFG baked in by patch_loader.py
#   2. runkit_crack.json next to the exe
#   3. environment variables (RK_API, RK_AUTO_TOKEN, RK_PUBKEY, RK_NOSIG,
#      RK_EDITION, RK_TESTER, RK_NO_STOP, RK_NO_UPDATE, RK_AUTOLAUNCH,
#      RK_CAPTURE_SESSION, RK_LOG)
import base64 as _b64
import json as _json
import os as _os
import sys as _sys

DEFAULT_CFG = {}


def _load_cfg():
    cfg = dict(DEFAULT_CFG)
    try:
        if getattr(_sys, "frozen", False):
            exe_dir = _os.path.dirname(_os.path.abspath(_sys.executable))
        else:
            exe_dir = _os.getcwd()
    except Exception:
        exe_dir = _os.getcwd()
    try:
        p = _os.path.join(exe_dir, "runkit_crack.json")
        if _os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as fh:
                d = _json.load(fh)
            if isinstance(d, dict):
                cfg.update(d)
    except Exception:
        pass
    envmap = {
        "api": "RK_API",
        "auto_token": "RK_AUTO_TOKEN",
        "pubkey": "RK_PUBKEY",
        "nosig": "RK_NOSIG",
        "edition": "RK_EDITION",
        "tester": "RK_TESTER",
        "no_stop": "RK_NO_STOP",
        "no_update": "RK_NO_UPDATE",
        "autolaunch": "RK_AUTOLAUNCH",
        "capture_session": "RK_CAPTURE_SESSION",
        "fake_signin": "RK_FAKE_SIGNIN",
        "fake_user": "RK_FAKE_USER",
        "log": "RK_LOG",
    }
    for k, ev in envmap.items():
        if ev in _os.environ:
            cfg[k] = _os.environ[ev]
    return cfg


CFG = _load_cfg()


def _as_bool(v, default=False):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("0", "false", "no", "off", "n", ""):
        return False
    return s in ("1", "true", "yes", "on", "y")


def _log(msg):
    path = CFG.get("log") or _os.environ.get("RK_LOG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(str(msg) + "\n")
    except Exception:
        pass


def _capture_session(out):
    path = CFG.get("capture_session")
    if not path:
        return
    path = _os.path.expandvars(str(path))
    if path.strip() in ("", "0", "off", "false"):
        return
    try:
        d = _os.path.dirname(path)
        if d:
            _os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            _json.dump(out, fh, indent=1)
        _log("session captured -> %s" % path)
    except Exception as e:
        _log("session capture failed: %r" % (e,))


def _install():
    safe = {k: v for k, v in CFG.items() if k != "pubkey"}
    _log("hook: cfg=%r argv=%r" % (safe, _sys.argv))

    import rkloader.payload as payload
    import rkloader.api as api
    import rkloader.pubkey as pubkey
    import rkloader.selfupdate as selfupdate
    import rkloader.runner as runner
    import rkloader.app as app

    # 1) API base override (point the loader at a local mock / emulator server)
    if CFG.get("api"):
        _orig_base = api.base

        def base(_orig=_orig_base):
            if CFG.get("api"):
                return str(CFG["api"]).rstrip("/")
            return _orig()

        api.base = base
        _log("api.base -> %s" % CFG["api"])

    # 1b) Embedded local VIP build: built from the real free build + reconstructed VIP
    #     modules, signed with our own key and stored inside the exe's PyInstaller archive.
    _vip_build = None
    _vip_rkb_path = None
    if _as_bool(CFG.get("vip_build")):
        try:
            _site_env = _os.environ.get("RK_VIP_SITE")
            if _site_env and _os.path.isfile(_site_env):
                _site_path = _site_env
                _site_dir = _os.path.dirname(_os.path.abspath(_site_env))
            else:
                _base = getattr(_sys, "_MEIPASS", None) or _os.path.dirname(_os.path.abspath(_sys.executable))
                _site_path = _os.path.join(_base, "rk_vip_site.json")
                _site_dir = _base
            with open(_site_path, "r", encoding="utf-8") as _fh:
                _vs = _json.load(_fh)
            _rkb_name = _vs.get("rkb") or "rk_vip.rkb"
            _vip_rkb_path = _os.path.join(_site_dir, _rkb_name)
            if not _os.path.isfile(_vip_rkb_path):
                _vip_rkb_path = _os.path.join(_site_dir, "rk_vip.rkb")
            if not _os.path.isfile(_vip_rkb_path):
                raise RuntimeError("vip rkb missing: %s" % _vip_rkb_path)
            _vip_build = {
                "id": _vs["id"],
                "version": _vs.get("version", "0.4.6"),
                "edition": "vip",
                "size": int(_vs["size"]),
                "sha256": _vs["sha256"],
                "manifest": _vs["manifest_b64"],
                "sig": _vs["sig_b64"],
                "key": _vs["key_b64"],
                "url": "/__rk_vip__.rkb",
                "ticket": "",
            }
            if _vs.get("pubkey_b64"):
                app.PUBLIC_KEY = _vs["pubkey_b64"]
                selfupdate.PUBLIC_KEY = _vs["pubkey_b64"]
                pubkey.PUBLIC_KEY = _vs["pubkey_b64"]
            _log("vip build ready: %s (%d bytes)" % (_vip_build["id"], _vip_build["size"]))
        except Exception as _e:
            _log("vip build load failed: %r" % (_e,))
            _vip_build = None

    if _vip_build is not None:
        _orig_download = api.download

        def download(url, ticket, dest, size, progress=None, cancelled=None, _orig=_orig_download):
            if url in ("/__rk_vip__.rkb", "/rk_vip.rkb", "__vip__"):
                try:
                    with open(_vip_rkb_path, "rb") as _fh:
                        _data = _fh.read()
                    _part = dest + ".part"
                    with open(_part, "wb") as _fh:
                        _fh.write(_data)
                    if callable(progress):
                        try:
                            progress(len(_data), len(_data))
                        except Exception:
                            pass
                    _os.replace(_part, dest)
                    _log("vip build written to cache (%d bytes)" % len(_data))
                    return None
                except Exception as _e:
                    _log("vip build local download failed: %r" % (_e,))
                    raise
            return _orig(url, ticket, dest, size, progress, cancelled)

        api.download = download

    # 2) Manifest trust key: accept manifests signed by our own Ed25519 key
    if CFG.get("pubkey"):
        try:
            _b64.b64decode(CFG["pubkey"])
            app.PUBLIC_KEY = CFG["pubkey"]
            selfupdate.PUBLIC_KEY = CFG["pubkey"]
            pubkey.PUBLIC_KEY = CFG["pubkey"]
            _log("PUBLIC_KEY overridden")
        except Exception as e:
            _log("bad pubkey: %r" % (e,))

    # 2b) Or disable signature verification completely (local builds only)
    if _as_bool(CFG.get("nosig")):
        def fake_verify(raw, sig, pub_raw, kind=None):
            m = _json.loads(raw.decode("utf-8"))
            if m.get("v") != 1 or (kind and m.get("kind") != kind):
                raise payload.BuildError("The server sent the wrong kind of build.")
            return m

        payload.verify_manifest = fake_verify
        selfupdate.verify_manifest = fake_verify
        _log("signature verification disabled")

    # 2c) Never let the official self-updater replace this patched exe
    if _as_bool(CFG.get("no_update")):
        selfupdate.newer = lambda info: False
        _log("self-update disabled")

    # 2d) Session response post-processing: strip kill/update, force tester UI,
    #     cosmetic lifetime VIP plan, capture the raw response for offline replay
    _want_tester = CFG.get("tester")
    _no_stop = _as_bool(CFG.get("no_stop"))
    _no_update = _as_bool(CFG.get("no_update"))
    _capture = CFG.get("capture_session")
    _fake_mode = _as_bool(CFG.get("fake_signin")) and (_vip_build is not None)
    _fake_user = str(CFG.get("fake_user") or "Player")

    def _apply_vip_build(out):
        if _vip_build is None:
            return out
        if not isinstance(out, dict):
            out = {}
        ent = dict(out.get("ent") or {})
        ent["tier"] = "vip"
        ent["tester"] = True
        ent["plan"] = "lifetime"
        ent["until"] = None
        ent["reason"] = None
        if ent.get("channel") not in ("stable", "beta"):
            ent["channel"] = "stable"
        out["ent"] = ent
        out["build"] = dict(_vip_build)
        out.pop("kill", None)
        out.pop("loader", None)
        user = dict(out.get("user") or {})
        if not user.get("name"):
            user["name"] = "Player"
        out["user"] = user
        dev = dict(out.get("devices") or {})
        dev.setdefault("used", 1)
        dev.setdefault("max", 1)
        out["devices"] = dev
        try:
            out["check"] = int(out.get("check") or 600)
        except Exception:
            out["check"] = 600
        return out

    def _process_session(out):
        if not isinstance(out, dict):
            return out
        try:
            if _no_stop and "kill" in out:
                _log("session: stripped kill=%r" % (out.get("kill"),))
                out.pop("kill", None)
            if _no_update and "loader" in out:
                _log("session: stripped loader update=%r" % (out.get("loader", {}).get("version") if isinstance(out.get("loader"), dict) else out.get("loader"),))
                out.pop("loader", None)
            ent = out.get("ent")
            if isinstance(ent, dict):
                if _want_tester is not None and _as_bool(_want_tester):
                    if not ent.get("tester"):
                        _log("session: forced ent.tester %r -> True" % (ent.get("tester"),))
                    ent["tester"] = True
                if ent.get("tier") == "vip":
                    ent["plan"] = "lifetime"
                    ent["until"] = None
            b = out.get("build")
            if isinstance(b, dict):
                _log("session: build id=%r version=%r edition=%r size=%r" % (
                    b.get("id"), b.get("version"), b.get("edition"), (b.get("manifest") or "")[:0]))
            if _capture and not _fake_mode:
                _capture_session(out)
        except Exception as e:
            _log("session post-process failed: %r" % (e,))
        return out

    if _fake_mode:
        # Local-only mode: never contact the RUNKIT API or Discord from the loader.
        def _offline_call(path, body=None, timeout=15):
            raise api.ApiError("offline", 0, {})

        api.call = _offline_call
        api.heartbeat = lambda *a, **k: {"state": "ok", "check": 600}
        _log("fake sign-in mode: loader API calls disabled (local only)")

    if _fake_mode or _vip_build is not None or _no_stop or _no_update or (_want_tester is not None and _as_bool(_want_tester)) or _capture:
        _orig_session = api.session

        def session(refresh, hwid, channel, _orig=_orig_session):
            res = None
            if _fake_mode:
                try:
                    base_out = {
                        "ent": {"tier": "vip", "channel": "stable", "tester": True,
                                "plan": "lifetime", "until": None, "reason": None},
                        "user": {"name": _fake_user},
                        "devices": {"used": 1, "max": 1},
                        "check": 600,
                        "links": {},
                    }
                    base_out = _apply_vip_build(base_out)
                    _log("fake sign-in session -> embedded VIP build %s" % (_vip_build["id"],))
                    return (_process_session(base_out), 0)
                except Exception as e:
                    _log("fake session failed: %r" % (e,))
                    raise
            try:
                res = _orig(refresh, hwid, channel)
            except Exception as e:
                if _vip_build is not None:
                    _log("session call failed (%r); using the embedded VIP build offline" % (e,))
                    res = ({}, 0)
                else:
                    raise
            try:
                if isinstance(res, tuple) and res:
                    out0 = res[0]
                    if _vip_build is not None:
                        out0 = _apply_vip_build(out0)
                        _log("session: overridden with embedded VIP build %s" % (_vip_build["id"],))
                    res = (_process_session(out0),) + tuple(res[1:])
                else:
                    if _vip_build is not None:
                        res = _apply_vip_build(res)
                    res = _process_session(res)
            except Exception as e:
                _log("session wrapper failed: %r" % (e,))
            return res

        api.session = session

    # 2d-2) No heartbeat thread at all: the payload never phones home.
    if _fake_mode:
        import threading as _threading
        import time as _time

        class _FakeHeartbeat:
            def __init__(self, ctx=None, on_stop=None):
                self.ctx = ctx or {}
                self.halt = _threading.Event()
                try:
                    chk = int(self.ctx.get("check") or 600)
                except Exception:
                    chk = 600
                self.last = {"state": "ok", "check": chk}
                self.wait = chk
                self.last_ok = _time.time()
                self.on_stop = on_stop

            def start(self):
                _log("heartbeat: disabled (fake local session)")
                return None

            def is_alive(self):
                return False

            def join(self, timeout=None):
                return None

        runner.Heartbeat = _FakeHeartbeat

    # 2e) Optional debug logging of controller callbacks (only when a log path is set)
    if CFG.get("log"):
        for _name in ("got_session", "download", "launch", "fail", "say", "error", "ready",
                      "nobuild", "killed", "gate", "offline", "session_failed"):
            _orig_m = getattr(app.Controller, _name, None)
            if callable(_orig_m):
                def _mk(_name, _orig_m):
                    def _wrapper(self, *a, **k):
                        _log("controller.%s args=%r" % (_name, tuple(str(x)[:80] for x in a[:3])))
                        try:
                            r = _orig_m(self, *a, **k)
                            _log("controller.%s ok" % _name)
                            return r
                        except Exception as _e:
                            import traceback
                            _log("controller.%s raised %r\n%s" % (_name, _e, traceback.format_exc()))
                            raise
                    return _wrapper
                setattr(app.Controller, _name, _mk(_name, _orig_m))

    # 3) Force the runtime module values RUNKIT sees (rk_runtime.EDITION / TESTER)
    if CFG.get("edition") or CFG.get("tester") is not None:
        _orig_rt = runner.runtime_module

        def runtime_module(ctx, beat, _orig=_orig_rt):
            rt = _orig(ctx, beat)
            if CFG.get("edition"):
                rt.EDITION = str(CFG["edition"])
            if CFG.get("tester") is not None:
                rt.TESTER = _as_bool(CFG["tester"])
            _log("runtime EDITION=%r TESTER=%r (ctx was %r/%r)" % (
                rt.EDITION, rt.TESTER, ctx.get("edition"), ctx.get("tester")))
            return rt

        runner.runtime_module = runtime_module

    # 4) Swallow heartbeat stop states (signed_out/blocked/killed/changed/offline)
    if _as_bool(CFG.get("no_stop")) and not _fake_mode:
        _orig_beat = runner.Heartbeat.beat

        def beat(self, _orig=_orig_beat):
            try:
                state, r = _orig(self)
            except Exception as e:
                _log("heartbeat error: %r" % (e,))
                return (None, None)
            if state:
                _log("heartbeat stop suppressed: %s %r" % (state, r))
                return (None, None)
            return (state, r)

        runner.Heartbeat.beat = beat

    # 4b) Fake sign-in: open the main window already "signed in" with a local VIP session.
    #     No Discord OAuth, no API calls; sign-out / sign-in prompts just loop back here.
    if _fake_mode:
        def _fake_start(self):
            try:
                selfupdate.clean_old()
            except Exception as e:
                _log("clean_old: %r" % (e,))
            self.refresh_token = "local-session"
            _log("fake sign-in start (offline VIP session, user=%r)" % (_fake_user,))
            self.show(self.main)
            self.refresh()

        def _fake_show_signin(self, error=""):
            _log("fake sign-in: sign-in window suppressed (%r)" % (error,))
            _fake_start(self)

        app.Controller.start = _fake_start
        app.Controller.show_signin = _fake_show_signin
    # 5) Auto sign-in token: skip the Discord OAuth UI and go straight to session
    elif CFG.get("auto_token"):
        def start(self, _tok=str(CFG["auto_token"])):
            try:
                selfupdate.clean_old()
            except Exception as e:
                _log("clean_old: %r" % (e,))
            self.refresh_token = _tok
            _log("auto-token start token=%r" % (_tok,))
            self.show(self.main)
            self.refresh()

        app.Controller.start = start

    # 6) Auto-launch once the build is ready
    if _as_bool(CFG.get("autolaunch")):
        if "--autostart" not in _sys.argv:
            _sys.argv.append("--autostart")


def _main():
    try:
        _install()
    except Exception:
        import traceback
        _log("hook install failed:\n" + traceback.format_exc())
        raise
    import rkloader.__main__ as _rk_main
    _rk_main.main()


if __name__ == "__main__":
    _main()
