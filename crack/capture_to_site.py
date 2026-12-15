#!/usr/bin/env python3
"""capture_to_site.py - turn a captured loader session into a mock_api site.json.

The cracked loader saves the last /v1/loader/session response to
%LOCALAPPDATA%\\RUNKIT\\last_session.json (config: capture_session). The real
.rkb is cached in %LOCALAPPDATA%\\RUNKIT\\builds\\<id>.rkb. This tool combines
them into a site.json so mock_api.py / run_offline.py can replay the authentic,
server-signed build offline (signature still verifies with the loader's built-in
public key; no key override needed).

Usage:
  python capture_to_site.py [session.json] --out replay/ [--rkb path\\to\\build.rkb]
"""
import argparse
import base64
import hashlib
import json
import os
import shutil

OWNER_PUBKEY = "aDi4YMENC88ia1fHtyDPDIOAB5dJuxVNsjWg1KZh44c="


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session", nargs="?", default=os.path.expandvars(
        r"%LOCALAPPDATA%\RUNKIT\last_session.json"))
    ap.add_argument("--out", default="replay", help="output directory")
    ap.add_argument("--rkb", default=None,
                    help="path to the .rkb (default: %%LOCALAPPDATA%%\\RUNKIT\\builds\\<id>.rkb)")
    ap.add_argument("--pubkey", default=OWNER_PUBKEY,
                    help="base64 Ed25519 public key the loader should trust (default: official key)")
    args = ap.parse_args()

    sess = json.load(open(args.session, "r", encoding="utf-8"))
    build = sess.get("build") or {}
    ent = sess.get("ent") or {}
    user = sess.get("user") or {}
    bid = build.get("id") or "build"
    if not build.get("manifest") or not build.get("key"):
        raise SystemExit("session has no build/manifest/key (did the account receive a build?)")

    manifest_raw = base64.b64decode(build["manifest"])
    manifest = json.loads(manifest_raw.decode("utf-8"))
    src = args.rkb or os.path.join(os.environ.get("LOCALAPPDATA", ""), "RUNKIT", "builds", bid + ".rkb")
    if not os.path.isfile(src):
        raise SystemExit("rkb not found: %s (pass --rkb)" % src)
    blob = open(src, "rb").read()
    sha = hashlib.sha256(blob).hexdigest()
    if manifest.get("sha256") and manifest["sha256"] != sha:
        raise SystemExit("rkb sha256 mismatch: cache has %s, manifest says %s" % (sha, manifest["sha256"]))
    if manifest.get("size") and manifest["size"] != len(blob):
        raise SystemExit("rkb size mismatch: %d vs manifest %d" % (len(blob), manifest["size"]))

    outdir = os.path.abspath(args.out)
    os.makedirs(outdir, exist_ok=True)
    rkb_name = bid + ".rkb"
    dst = os.path.join(outdir, rkb_name)
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copyfile(src, dst)

    site = {
        "id": bid,
        "version": build.get("version") or manifest.get("version") or "0",
        "edition": build.get("edition") or manifest.get("edition") or ent.get("tier") or "free",
        "tier": ent.get("tier") or manifest.get("edition") or "free",
        "channel": ent.get("channel") or "stable",
        "tester": True,
        "user": user.get("name") or "player",
        "plan": ent.get("plan") if ent.get("tier") == "vip" else None,
        "until": None,
        "devices": sess.get("devices") or {"used": 1, "max": 3},
        "check": int(sess.get("check") or 600),
        "heartbeat_state": "ok",
        "heartbeat_check": int(sess.get("check") or 600),
        "links": sess.get("links") or {},
        "rkb": rkb_name,
        "size": len(blob),
        "sha256": sha,
        "manifest_b64": build["manifest"],
        "sig_b64": build.get("sig", ""),
        "key_b64": build["key"],
        "pubkey_b64": args.pubkey,
        "manifest": manifest,
    }
    out = os.path.join(outdir, "site.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(site, fh, indent=1)
    print("wrote", out)
    print("build %s v%s edition=%s size=%d" % (bid, site["version"], site["edition"], len(blob)))
    print("replay with: python run_offline.py %s" % out)


if __name__ == "__main__":
    main()
