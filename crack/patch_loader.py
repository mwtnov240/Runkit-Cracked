#!/usr/bin/env python3
"""patch_loader.py - rebuild RUNKITLoader.exe with a patched PyInstaller entry script.

Run this with Python 3.14 (the interpreter matching the exe's Python 3.14.10).
It keeps every CArchive entry untouched except the entry script "RUNKITLoader",
which is replaced by a compiled hook (see hook_src.py). The CArchive is rebuilt
with fresh offsets and cookie; the PE/bootloader prefix is byte-identical.

Usage:
  python patch_loader.py --src RUNKITLoader.exe --out RUNKITLoader.cracked.exe \
      [--edition vip] [--tester 1] [--no-stop] [--api URL] [--auto-token TOK] \
      [--pubkey B64] [--nosig] [--autolaunch] [--log PATH]
"""
import argparse
import itertools
import json
import marshal
import os
import struct
import sys
import time
import zlib

MAGIC = b"MEI\014\013\012\013\016"
ENTRY_NAME = "RUNKITLoader"
HOOK_SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hook_src.py")


def parse_archive(data):
    cookie_pos = data.rfind(MAGIC)
    if cookie_pos < 0:
        raise SystemExit("PyInstaller cookie not found")
    _, pkg_len, toc_off, toc_len, pyver = struct.unpack("!8sIIII", data[cookie_pos:cookie_pos + 24])
    pylib = data[cookie_pos + 24:cookie_pos + 88]
    start = cookie_pos + 88 - pkg_len
    if start < 0:
        raise SystemExit("bad archive length")
    toc_abs = start + toc_off
    p = toc_abs
    end = toc_abs + toc_len
    entries = []
    while p < end:
        elen, off, clen, ulen, cmpr, typ = struct.unpack("!iIIIBc", data[p:p + 18])
        if elen < 18 or p + elen > end:
            raise SystemExit("bad TOC entry at %#x" % p)
        name = data[p + 18:p + elen].split(b"\0")[0].decode("utf-8", "replace")
        rec = data[p:p + elen]
        entries.append({
            "rec": rec, "elen": elen, "off": off, "clen": clen, "ulen": ulen,
            "cmpr": cmpr, "typ": typ.decode("latin1"), "name": name,
            "data": data[start + off:start + off + clen],
        })
        p += elen
    if p != end:
        raise SystemExit("TOC does not end cleanly")
    return {
        "prefix": data[:start], "entries": entries, "pyver": pyver,
        "pylib": pylib, "start": start, "toc_off": toc_off, "toc_len": toc_len,
    }


def rebuild(prefix, entries, pyver, pylib):
    out = bytearray()
    toc = bytearray()
    for e in entries:
        data = e["data"]
        if len(data) != e["clen"]:
            e["ulen"] = e["ulen"] if e["ulen"] else len(data)
            e["clen"] = len(data)
        off = len(out)
        out += data
        rec = bytearray(e["rec"])
        struct.pack_into("!iIII", rec, 0, e["elen"], off, e["clen"], e["ulen"])
        # keep compression flag / typecode / name bytes from the original record
        toc += bytes(rec)
    toc_off = len(out)
    # "lengthofPackage" includes the 88-byte cookie itself
    pkg_len = toc_off + len(toc) + 88
    cookie = MAGIC + struct.pack("!IIII", pkg_len, toc_off, len(toc), pyver) + pylib.ljust(64, b"\0")[:64]
    blob = prefix + bytes(out) + bytes(toc) + cookie
    return blob


def compile_hook(default_cfg):
    src = open(HOOK_SRC, "r", encoding="utf-8").read()
    marker = "DEFAULT_CFG = {}"
    if marker not in src:
        raise SystemExit("DEFAULT_CFG marker missing in hook_src.py")
    src = src.replace(marker, "DEFAULT_CFG = " + repr(default_cfg), 1)
    code = compile(src, "<runkit-crack-hook>", "exec", optimize=0)
    return marshal.dumps(code)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(os.path.dirname(HOOK_SRC), "..", "RUNKITLoader.exe"))
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HOOK_SRC), "..", "RUNKITLoader.cracked.exe"))
    ap.add_argument("--edition", default=None, help="force rk_runtime.EDITION (e.g. vip)")
    ap.add_argument("--tester", default=None, help="force rk_runtime.TESTER (1/0)")
    ap.add_argument("--no-stop", action="store_true", help="ignore heartbeat stop/kill states")
    ap.add_argument("--no-update", action="store_true", help="disable loader self-update overwriting the crack")
    ap.add_argument("--api", default=None, help="override API base URL")
    ap.add_argument("--auto-token", default=None, help="skip Discord sign-in with this refresh token")
    ap.add_argument("--pubkey", default=None, help="base64 Ed25519 public key trusted for manifests")
    ap.add_argument("--nosig", action="store_true", help="disable manifest signature verification")
    ap.add_argument("--autolaunch", action="store_true", help="auto click Launch when ready")
    ap.add_argument("--capture-session", default=None, help="save the raw session response JSON to this path")
    ap.add_argument("--vip-site", default=None, help="embed a local VIP build (site.json) into the exe and serve it on every session")
    ap.add_argument("--vip-rkb", default=None, help="override path to the VIP .rkb (default: next to site.json)")
    ap.add_argument("--fake-user", default=None, help="fake account name shown by the local sign-in (default Player)")
    ap.add_argument("--no-fake-signin", action="store_true", help="keep the real Discord sign-in UI (requires network)")
    ap.add_argument("--log", default=None, help="hook log path")
    ap.add_argument("--no-default-crack", action="store_true", help="do not bake edition/tester/no-stop defaults")
    ap.add_argument("--config", default=None, help="JSON dict of default config (overrides flags)")
    args = ap.parse_args()

    if sys.version_info[:2] != (3, 14):
        raise SystemExit("patch_loader.py must run under Python 3.14 (got %s)" % (sys.version,))

    cfg = {}
    if not args.no_default_crack:
        cfg.update({
            "edition": "vip",
            "tester": True,
            "no_stop": True,
            "no_update": True,
            "autolaunch": True,
            "capture_session": "%LOCALAPPDATA%\\RUNKIT\\last_session.json",
            "fake_signin": True,
            "fake_user": "Player",
        })
    for key, val in (("edition", args.edition), ("tester", args.tester), ("api", args.api),
                     ("auto_token", args.auto_token), ("pubkey", args.pubkey), ("log", args.log),
                     ("capture_session", args.capture_session), ("fake_user", args.fake_user)):
        if val is not None:
            cfg[key] = val
    if args.tester is not None:
        cfg["tester"] = str(args.tester).strip().lower() in ("1", "true", "yes", "on")
    for flag, key in ((args.no_stop, "no_stop"), (args.no_update, "no_update"),
                      (args.nosig, "nosig"), (args.autolaunch, "autolaunch")):
        if flag:
            cfg[key] = True
    if args.no_fake_signin:
        cfg["fake_signin"] = False
    if args.vip_site:
        cfg["vip_build"] = True
    if args.config:
        cfg.update(json.loads(args.config))

    data = open(args.src, "rb").read()
    arc = parse_archive(data)
    hook_payload = compile_hook(cfg)
    packed = zlib.compress(hook_payload, 9)
    idx = None
    for i, e in enumerate(arc["entries"]):
        if e["name"] == ENTRY_NAME and e["typ"] == "s":
            idx = i
            break
    if idx is None:
        raise SystemExit("entry script RUNKITLoader not found")
    old = arc["entries"][idx]
    print("entry[%d] %s: off=%#x clen=%d ulen=%d cmpr=%d" % (idx, old["name"], old["off"], old["clen"], old["ulen"], old["cmpr"]))
    e = arc["entries"][idx]
    e["data"] = packed
    e["clen"] = len(packed)
    e["ulen"] = len(hook_payload)
    e["cmpr"] = 1
    # optional embedded VIP build (site.json + .rkb) as extra CArchive data entries
    if args.vip_site:
        site_path = os.path.abspath(args.vip_site)
        site = json.load(open(site_path, "r", encoding="utf-8"))
        rkb_path = os.path.abspath(args.vip_rkb) if args.vip_rkb else os.path.join(os.path.dirname(site_path), site["rkb"])
        rkb = open(rkb_path, "rb").read()
        if len(rkb) != int(site["size"]):
            raise SystemExit("vip rkb size mismatch")
        site2 = dict(site)
        site2["rkb"] = "rk_vip.rkb"
        extra = [("rk_vip_site.json", json.dumps(site2).encode("utf-8")), ("rk_vip.rkb", rkb)]
        for name, raw in extra:
            comp = zlib.compress(raw, 9)
            nb = name.encode("utf-8") + b"\0"
            elen = 18 + len(nb)
            rec = struct.pack("!iIIIBc", elen, 0, len(comp), len(raw), 1, b"b") + nb
            arc["entries"].append({
                "rec": rec, "elen": elen, "off": 0, "clen": len(comp), "ulen": len(raw),
                "cmpr": 1, "typ": "b", "name": name, "data": comp,
            })
            print("embedded %s: raw=%d packed=%d" % (name, len(raw), len(comp)))
    # type/name stay the same; rebuild all offsets
    blob = rebuild(arc["prefix"], arc["entries"], arc["pyver"], arc["pylib"])
    with open(args.out, "wb") as f:
        f.write(blob)
    print("wrote %s (%d bytes, delta %+d)" % (args.out, len(blob), len(blob) - len(data)))
    print("baked config:", json.dumps(cfg, default=str))


if __name__ == "__main__":
    main()
