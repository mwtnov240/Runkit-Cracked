#!/usr/bin/env python3
"""mock_api.py - local stand-in for https://api.runkit.cc, driven by site.json.

Serves the subset of the RUNKIT loader API used to launch a build:
  GET  /                         -> {}                                  (ping)
  POST /v1/loader/session        -> session dict with ent/user/devices/build
  POST /v1/loader/heartbeat      -> {"state": "ok", "check": ...}
  POST /v1/loader/signout|redeem -> {"ok": true}
  GET  /builds/<id>.rkb          -> the encrypted .rkb (with optional Range)

Usage: python mock_api.py --site site/site.json --port 8765
"""
import argparse
import http.server
import json
import os
import re
import socketserver
import sys


def make_handler(site, site_dir):
    rkb_path = os.path.join(site_dir, site["rkb"])
    rkb = open(rkb_path, "rb").read()
    assert len(rkb) == site["size"], "rkb size mismatch with site.json"
    build_obj = {
        "id": site["id"],
        "version": site["version"],
        "edition": site["edition"],
        "size": site["size"],
        "sha256": site["sha256"],
        "manifest": site["manifest_b64"],
        "sig": site["sig_b64"],
        "key": site["key_b64"],
        "url": "/builds/" + site["rkb"],
        "ticket": "local-ticket",
    }
    session_obj = {
        "ent": {
            "tier": site.get("tier", site["edition"]),
            "channel": site.get("channel", "stable"),
            "tester": bool(site.get("tester", True)),
            "plan": site.get("plan", "lifetime"),
            "until": site.get("until"),
            "reason": None,
        },
        "user": {"name": site.get("user", "cracked")},
        "devices": site.get("devices", {"used": 1, "max": 3}),
        "check": int(site.get("check", 600)),
        "links": site.get("links", {"invite": "https://discord.gg/local", "guild": "local", "buy": "local"}),
        "build": build_obj,
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *a):
            sys.stderr.write("[mock_api] " + (fmt % a) + "\n")

        def _json(self, obj, status=200):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self):
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            try:
                return json.loads(raw or b"{}")
            except Exception:
                return {}

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/":
                return self._json({})
            m = re.match(r"^/builds/(.+\.rkb)$", path)
            if m:
                data = rkb
                start = 0
                rng = self.headers.get("Range")
                if rng:
                    mm = re.match(r"bytes=(\d+)-", rng)
                    if mm:
                        start = int(mm.group(1))
                if start:
                    data = rkb[start:]
                    self.send_response(206)
                    self.send_header("Content-Range", "bytes %d-%d/%d" % (start, len(rkb) - 1, len(rkb)))
                else:
                    self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._json({"error": "not_found"}, 404)

        def do_POST(self):
            path = self.path.split("?", 1)[0]
            body = self._read_json()
            if path == "/v1/loader/session":
                return self._json(session_obj)
            if path == "/v1/loader/heartbeat":
                return self._json({
                    "state": site.get("heartbeat_state", "ok"),
                    "check": int(site.get("heartbeat_check", site.get("check", 600))),
                    "message": site.get("heartbeat_message", ""),
                })
            if path in ("/v1/loader/signout", "/v1/loader/redeem"):
                return self._json({"ok": True})
            if path.startswith("/v1/loader/code"):
                return self._json({"state": "waiting"})
            return self._json({"error": "not_found"}, 404)

    return Handler


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True, help="path to site.json")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    site_path = os.path.abspath(args.site)
    site_dir = os.path.dirname(site_path)
    site = json.load(open(site_path, "r", encoding="utf-8"))
    srv = Server((args.host, args.port), make_handler(site, site_dir))
    print("[mock_api] %s:%d serving build %s (%s, %d bytes)" % (
        args.host, args.port, site["id"], site["edition"], site["size"]), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("[mock_api] bye")


if __name__ == "__main__":
    main()
