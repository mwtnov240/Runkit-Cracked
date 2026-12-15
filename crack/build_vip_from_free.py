#!/usr/bin/env python3
"""build_vip_from_free.py - rebuild the real (free-edition) RUNKIT build as a VIP build
with our reconstructed VIP modules added, re-encrypted and signed with the local key.

Run with Python 3.14.

  python build_vip_from_free.py \
      --zip ..\\_analysis\\realbuild\\free-0.4.6-202612141949.zip \
      --mods .\\vipmods --out .\\vip_site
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


def load_key(path):
    if not os.path.isfile(path):
        raise SystemExit("missing key file: %s (run build_build.py once)" % path)
    d = json.load(open(path, "r", encoding="utf-8"))
    priv = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(d["private_hex"]))
    return priv, d["public_b64"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", required=True, help="decrypted original build zip")
    ap.add_argument("--mods", default=os.path.join(HERE, "vipmods"))
    ap.add_argument("--out", default=os.path.join(HERE, "vip_site"))
    ap.add_argument("--keyfile", default=DEFAULT_KEYFILE)
    ap.add_argument("--id", default=None)
    ap.add_argument("--edition", default="vip")
    ap.add_argument("--tier", default="vip")
    args = ap.parse_args()
    if sys.version_info[:2] != (3, 14):
        raise SystemExit("run with Python 3.14")

    zin = zipfile.ZipFile(args.zip, "r")
    entries = {n: zin.read(n) for n in zin.namelist()}
    meta = json.loads(entries["meta.json"].decode("utf-8"))
    modules = list(meta.get("modules") or [])
    files = list(meta.get("files") or [])

    mods_dir = os.path.abspath(args.mods)
    added = []
    for fn in sorted(os.listdir(mods_dir)):
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        name = fn[:-3]
        src = open(os.path.join(mods_dir, fn), "r", encoding="utf-8").read()
        co = compile(src, fn, "exec", optimize=0)
        entries["code/" + name] = marshal.dumps(co)
        if name not in modules:
            modules.append(name)
        added.append(name)
    print("injected modules:", ", ".join(added))

    meta["modules"] = modules
    meta["files"] = files
    meta["edition"] = args.edition
    meta["entry"] = meta.get("entry", "app")
    meta["py"] = "3.14"
    entries["meta.json"] = json.dumps(meta, indent=1).encode("utf-8")

    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in entries.items():
            zout.writestr(n, data)
    zip_bytes = zbuf.getvalue()

    build_id = args.id or ("vipcrack-" + meta.get("version", "0.4.6") + "-" + time.strftime("%Y%m%d%H%M%S"))
    key = os.urandom(32)
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, zip_bytes, build_id.encode())
    blob = b"RKB1" + nonce + ct
    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    rkb_name = build_id + ".rkb"
    open(os.path.join(outdir, rkb_name), "wb").write(blob)
    sha = hashlib.sha256(blob).hexdigest()

    manifest = {
        "v": 1, "kind": "payload", "edition": args.edition, "id": build_id,
        "py": "3.14", "loader_min": "1.0.0", "version": meta.get("version", "0.4.6"),
        "size": len(blob), "sha256": sha,
        "modules": modules, "files": files,
        "notes": ["VIP unlock build (free %s + reconstructed VIP modules)" % meta.get("version", "0.4.6")],
        "built": int(time.time() * 1000),
    }
    raw = json.dumps(manifest, separators=(",", ":"), sort_keys=True).encode("utf-8")
    priv, pub_b64 = load_key(os.path.abspath(args.keyfile))
    sig = priv.sign(raw)

    site = {
        "id": build_id, "version": manifest["version"], "edition": args.edition, "tier": args.tier,
        "channel": "stable", "tester": True, "user": "cracked", "plan": "lifetime", "until": None,
        "devices": {"used": 1, "max": 3}, "check": 600,
        "heartbeat_state": "ok", "heartbeat_check": 600, "heartbeat_message": "",
        "links": {"invite": "https://discord.gg/local", "guild": "local", "buy": "local"},
        "rkb": rkb_name, "size": len(blob), "sha256": sha,
        "manifest_b64": base64.b64encode(raw).decode(), "sig_b64": base64.b64encode(sig).decode(),
        "key_b64": base64.b64encode(key).decode(), "pubkey_b64": pub_b64, "manifest": manifest,
    }
    json.dump(site, open(os.path.join(outdir, "site.json"), "w", encoding="utf-8"), indent=1)
    print("build:", build_id, "zip", len(zip_bytes), "rkb", len(blob), "sha", sha)
    print("site :", os.path.join(outdir, "site.json"))
    print("pub  :", pub_b64)


if __name__ == "__main__":
    main()
