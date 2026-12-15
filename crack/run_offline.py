#!/usr/bin/env python3
"""run_offline.py - start the local mock RUNKIT API and launch the cracked loader against it.

Usage:
  python run_offline.py test_build/out/site.json [--exe ..\\RUNKITLoader.cracked.exe]
                           [--port 8765] [--edition vip] [--tester 1] [--keep-log]

It sets RK_API / RK_AUTO_TOKEN / RK_PUBKEY / RK_AUTOLAUNCH / RK_EDITION / RK_TESTER
only for the child loader process, waits for the payload to finish, then stops the
mock server. Use --no-autolaunch to click Launch yourself in the loader window.
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("site", help="path to site.json produced by build_build.py")
    ap.add_argument("--exe", default=os.path.join(HERE, "..", "RUNKITLoader.cracked.exe"))
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--edition", default="vip")
    ap.add_argument("--tester", default="1")
    ap.add_argument("--no-autolaunch", action="store_true")
    ap.add_argument("--no-stop", default="1", help="set RK_NO_STOP (default 1)")
    ap.add_argument("--timeout", type=float, default=120.0)
    args = ap.parse_args()

    site_path = os.path.abspath(args.site)
    site = json.load(open(site_path, "r", encoding="utf-8"))
    log_path = os.path.join(HERE, "offline_hook.log")
    try:
        os.remove(log_path)
    except OSError:
        pass

    srv = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "mock_api.py"), "--site", site_path, "--port", str(args.port)],
        cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.7)
    env = os.environ.copy()
    env.update({
        "RK_API": "http://127.0.0.1:%d" % args.port,
        "RK_AUTO_TOKEN": "local-token",
        "RK_PUBKEY": site.get("pubkey_b64", ""),
        "RK_EDITION": args.edition,
        "RK_TESTER": args.tester,
        "RK_NO_STOP": args.no_stop,
        "RK_LOG": log_path,
    })
    if not args.no_autolaunch:
        env["RK_AUTOLAUNCH"] = "1"
    exe = os.path.abspath(args.exe)
    print("[run_offline] mock api on 127.0.0.1:%d, build %s (%s), exe %s" % (
        args.port, site["id"], site["edition"], exe))
    try:
        p = subprocess.Popen([exe], env=env, cwd=os.path.dirname(exe))
        rc = p.wait(timeout=args.timeout)
        print("[run_offline] loader exited with %s" % rc)
    except subprocess.TimeoutExpired:
        print("[run_offline] loader still running after %.0fs; leaving it (Ctrl+C to stop server)" % args.timeout)
        try:
            p.wait()
        except KeyboardInterrupt:
            pass
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=3)
        except Exception:
            srv.kill()
        if os.path.isfile(log_path):
            print("[run_offline] hook log:")
            print(open(log_path, "r", encoding="utf-8", errors="replace").read())


if __name__ == "__main__":
    main()
