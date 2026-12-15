#!/usr/bin/env python3
"""fetch_update.py - use the saved (DPAPI) RUNKIT loader session to fetch the latest
build from the real API, verify its manifest signature, download + decrypt it.

Prints no secrets (no refresh token, no user name). Saves:
  _analysis/realbuild/session_latest.json
  _analysis/realbuild/<build id>.rkb
  _analysis/realbuild/latest_build.zip
  _analysis/realbuild/latest_extracted/
"""
import base64
import ctypes
import ctypes.wintypes as wt
import hashlib
import io
import json
import os
import sys
import urllib.error
import urllib.request
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

API = "https://api.runkit.cc"
UA = "RUNKIT-Loader/1.0.14"
ENTROPY = b"RUNKIT-loader-session-v1"
OWNER_PUBKEY = "aDi4YMENC88ia1fHtyDPDIOAB5dJuxVNsjWg1KZh44c="
ROOT = os.path.join(os.environ.get("LOCALAPPDATA", ""), "RUNKIT")
SESSION_FILE = os.path.join(ROOT, "loader", "session.bin")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "_analysis", "realbuild")


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b))
    return _Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def dpapi_unprotect(data):
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    src, _a = _blob(data)
    ent, _b = _blob(ENTROPY)
    out = _Blob()
    ok = crypt32.CryptUnprotectData(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0, ctypes.byref(out))
    if not ok:
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def hwid():
    import winreg
    guid = ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                            winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            guid = winreg.QueryValueEx(k, "MachineGuid")[0]
    except OSError:
        pass
    serial = wt.DWORD(0)
    drive = os.environ.get("SystemDrive") or "C:"
    ctypes.windll.kernel32.GetVolumeInformationW(drive + "\\", None, 0, ctypes.byref(serial), None, None, None, 0)
    return hashlib.sha256(("RUNKIT-HWID-v1|" + str(guid) + "|%08X" % serial.value).encode()).hexdigest()


def post_json(path, body, timeout=25):
    data = json.dumps(body).encode()
    req = urllib.request.Request(API + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except Exception:
            return e.code, {}


def main():
    os.makedirs(OUT, exist_ok=True)
    raw = open(SESSION_FILE, "rb").read()
    refresh = dpapi_unprotect(raw).decode()
    print("session token decrypted: len=%d" % len(refresh))
    status, out = post_json("/v1/loader/session", {
        "refresh": refresh, "hwid": hwid(), "channel": "stable",
        "loader": "1.0.14", "py": "3.14",
    })
    print("session HTTP", status)
    if status != 200 or not isinstance(out, dict):
        print("error code:", out.get("error") if isinstance(out, dict) else out)
        return 1
    with open(os.path.join(OUT, "session_latest.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    ent = out.get("ent") or {}
    user = out.get("user") or {}
    print("ent: tier=%r channel=%r tester=%r plan=%r reason=%r" % (
        ent.get("tier"), ent.get("channel"), ent.get("tester"), ent.get("plan"), ent.get("reason")))
    print("user name present:", bool(user.get("name")))
    if out.get("kill"):
        print("kill:", out.get("kill"))
    if out.get("loader"):
        ld = out["loader"]
        print("loader update offered: version=%r keys=%s" % (ld.get("version"), sorted(ld.keys())))
    b = out.get("build") or {}
    if not b:
        print("no build in session response")
        return 2
    print("build: id=%r version=%r edition=%r size=%r" % (b.get("id"), b.get("version"), b.get("edition"), b.get("size")))
    raw_m = base64.b64decode(b["manifest"])
    sig = base64.b64decode(b["sig"])
    m = json.loads(raw_m.decode("utf-8"))
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(OWNER_PUBKEY)).verify(sig, raw_m)
        print("manifest Ed25519 signature: VALID")
    except Exception as e:
        print("manifest signature INVALID:", e)
        return 3
    print("manifest:", json.dumps({k: m.get(k) for k in ("v", "kind", "edition", "id", "version", "py", "loader_min", "size", "sha256", "entry", "built")}))
    print("modules:", len(m.get("modules") or []), "files:", len(m.get("files") or []))
    # download .rkb
    url = API + b["url"] if str(b["url"]).startswith("/") else b["url"]
    headers = {"User-Agent": UA}
    if b.get("ticket"):
        headers["Authorization"] = "Bearer " + b["ticket"]
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        blob = r.read()
    print("downloaded rkb bytes:", len(blob))
    if len(blob) != len(blob) or (m.get("size") and len(blob) != int(m["size"])):
        print("SIZE MISMATCH manifest", m.get("size"))
        return 4
    sha = hashlib.sha256(blob).hexdigest()
    print("sha256 match:", sha == m.get("sha256"), sha)
    rkb_path = os.path.join(OUT, (b.get("id") or "build") + ".rkb")
    open(rkb_path, "wb").write(blob)
    key = base64.b64decode(b["key"])
    zip_bytes = AESGCM(key).decrypt(blob[4:16], blob[16:], str(m["id"]).encode())
    zpath = os.path.join(OUT, "latest_build.zip")
    open(zpath, "wb").write(zip_bytes)
    exdir = os.path.join(OUT, "latest_extracted")
    if os.path.isdir(exdir):
        import shutil
        shutil.rmtree(exdir)
    zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    meta = json.loads(zf.read("meta.json"))
    print("zip entries:", len(zf.namelist()), "meta edition:", meta.get("edition"), "modules:", len(meta.get("modules") or []))
    for n in zf.namelist():
        if n.endswith("/"):
            continue
        target = os.path.normpath(os.path.join(exdir, n))
        if not target.startswith(os.path.normpath(exdir) + os.sep):
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "wb").write(zf.read(n))
    print("saved:", rkb_path, zpath, exdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
