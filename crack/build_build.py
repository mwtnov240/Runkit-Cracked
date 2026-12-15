#!/usr/bin/env python3
"""build_build.py - pack a local RUNKIT-style .rkb build + signed manifest + site.json.

Run with Python 3.14 (same magic as the loader's embedded Python 3.14.10).
Reimplements rkloader.payload.encrypt and the manifest signature layout:

  .rkb   = b"RKB1" + nonce(12) + AES-256-GCM(zip_bytes, aad=build_id)
  zip    = meta.json + code/<module> (raw marshal.dumps(code)) + files/<rel>
  manifest (Ed25519-signed raw bytes):
     {"v":1,"kind":"payload","edition":...,"id":...,"version":...,"py":"3.14",
      "loader_min":...,"size":...,"sha256":...,"modules":[...],"files":[...],
      "notes":[...],"built":<ms>}

Project layout (see test_build/):
  build.json           config (id, version, edition, tier, channel, tester, entry, modules, files)
  modules/<name>.py    module sources (or modules/<name>.pyc) ; dotted names use subdirs
  files/<rel>          data files extracted into the RUNKIT app folder
"""
import argparse
import base64
import hashlib
import io
import json
import marshal
import os
import sys
import time
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_KEYFILE = os.path.join(HERE, "rk_ed25519.json")
MAGIC = b"RKB1"


def load_or_make_key(path):
    if os.path.isfile(path):
        d = json.load(open(path, "r", encoding="utf-8"))
        priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(d["private_hex"]))
        return priv, d["public_b64"]
    priv = Ed25519PrivateKey.generate()
    raw = priv.private_bytes_raw() if hasattr(priv, "private_bytes_raw") else None
    if raw is None:
        from cryptography.hazmat.primitives.serialization import PrivateFormat, NoEncryption
        raw = priv.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub = priv.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    d = {"private_hex": raw.hex(), "public_b64": base64.b64encode(pub).decode()}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=1)
    return priv, d["public_b64"]


def load_module_code(proj, name):
    rel = name.replace(".", os.sep)
    py = os.path.join(proj, "modules", rel + ".py")
    pyc = os.path.join(proj, "modules", rel + ".pyc")
    if os.path.isfile(py):
        src = open(py, "r", encoding="utf-8").read()
        co = compile(src, os.path.basename(py), "exec", optimize=0)
    elif os.path.isfile(pyc):
        data = open(pyc, "rb").read()
        if data[:4] != b"\x2b\x0e\x0d\x0a":
            raise SystemExit("pyc %s is not Python 3.14 (magic %s)" % (pyc, data[:4].hex()))
        co = marshal.loads(data[16:])
        co = marshal.loads(marshal.dumps(co))
    else:
        raise SystemExit("module %s not found (%s or .pyc)" % (name, py))
    return marshal.dumps(co)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project", help="build project directory")
    ap.add_argument("--out", default=None, help="output dir (default: <project>/out)")
    ap.add_argument("--keyfile", default=DEFAULT_KEYFILE)
    ap.add_argument("--no-sign", action="store_true", help="emit empty sig (use with RK_NOSIG=1)")
    args = ap.parse_args()

    if sys.version_info[:2] != (3, 14):
        raise SystemExit("build_build.py must run under Python 3.14 (got %s)" % (sys.version,))

    proj = os.path.abspath(args.project)
    cfg = json.load(open(os.path.join(proj, "build.json"), "r", encoding="utf-8"))
    outdir = os.path.abspath(args.out or os.path.join(proj, "out"))
    os.makedirs(outdir, exist_ok=True)

    build_id = cfg["id"]
    version = cfg.get("version", "1.0.0")
    edition = cfg.get("edition", "vip")
    tier = cfg.get("tier", edition)
    entry = cfg.get("entry", "app")
    modules = cfg.get("modules") or [entry]
    files = cfg.get("files") or []
    py = cfg.get("py", "3.14")

    # ---- zip payload ----
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
        meta = {
            "entry": entry, "modules": modules, "files": files,
            "edition": edition, "version": version, "py": py,
        }
        z.writestr("meta.json", json.dumps(meta, indent=1))
        for m in modules:
            z.writestr("code/" + m, load_module_code(proj, m))
        for rel in files:
            p = os.path.join(proj, "files", rel.replace("/", os.sep))
            if not os.path.isfile(p):
                raise SystemExit("file missing: %s" % p)
            z.writestr("files/" + rel, open(p, "rb").read())
    zip_bytes = zbuf.getvalue()

    # ---- encrypt (.rkb) ----
    key = os.urandom(32)
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, zip_bytes, build_id.encode())
    blob = MAGIC + nonce + ct
    rkb_name = build_id + ".rkb"
    rkb_path = os.path.join(outdir, rkb_name)
    with open(rkb_path, "wb") as fh:
        fh.write(blob)
    sha = hashlib.sha256(blob).hexdigest()

    # ---- manifest + signature ----
    manifest = {
        "v": 1,
        "kind": "payload",
        "edition": edition,
        "id": build_id,
        "py": py,
        "loader_min": cfg.get("loader_min", "1.0.0"),
        "version": version,
        "size": len(blob),
        "sha256": sha,
        "modules": modules,
        "files": files,
        "notes": cfg.get("notes", []),
        "built": int(cfg.get("built", time.time() * 1000)),
    }
    raw = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8")
    if args.no_sign:
        sig = b""
        pub_b64 = ""
    else:
        priv, pub_b64 = load_or_make_key(os.path.abspath(args.keyfile))
        sig = priv.sign(raw)

    site = {
        "id": build_id,
        "version": version,
        "edition": edition,
        "tier": tier,
        "channel": cfg.get("channel", "stable"),
        "tester": bool(cfg.get("tester", True)),
        "user": cfg.get("user", "cracked"),
        "plan": cfg.get("plan", "lifetime"),
        "until": cfg.get("until"),
        "devices": cfg.get("devices", {"used": 1, "max": 3}),
        "check": int(cfg.get("check", 600)),
        "heartbeat_state": cfg.get("heartbeat_state", "ok"),
        "heartbeat_check": int(cfg.get("heartbeat_check", cfg.get("check", 600))),
        "heartbeat_message": cfg.get("heartbeat_message", ""),
        "links": cfg.get("links", {"invite": "https://discord.gg/local", "guild": "local", "buy": "local"}),
        "rkb": rkb_name,
        "size": len(blob),
        "sha256": sha,
        "manifest_b64": base64.b64encode(raw).decode(),
        "sig_b64": base64.b64encode(sig).decode(),
        "key_b64": base64.b64encode(key).decode(),
        "pubkey_b64": pub_b64,
        "manifest": manifest,
    }
    with open(os.path.join(outdir, "site.json"), "w", encoding="utf-8") as fh:
        json.dump(site, fh, indent=1)
    with open(os.path.join(outdir, rkb_name + ".manifest.json"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(manifest, indent=1))

    print("build id   :", build_id, "v" + version, "edition=" + edition)
    print("rkb        :", rkb_path, len(blob), "bytes", sha)
    print("site.json  :", os.path.join(outdir, "site.json"))
    if pub_b64:
        print("pubkey_b64 :", pub_b64)
    else:
        print("pubkey_b64 : (unsigned; use RK_NOSIG=1)")


if __name__ == "__main__":
    main()
