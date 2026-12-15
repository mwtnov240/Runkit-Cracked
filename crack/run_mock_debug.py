#!/usr/bin/env python3
"""run_mock_debug.py - launch the cracked loader against a site.json via mock_api, wait, print logs."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.abspath(os.path.join(HERE, "..", "RUNKITLoader.cracked.exe"))
PY = sys.executable


def main():
    site_path = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "vip_site", "site.json"))
    wait_s = float(sys.argv[2]) if len(sys.argv) > 2 else 12.0
    port = int(sys.argv[3]) if len(sys.argv) > 3 else 8770
    site = json.load(open(site_path, "r", encoding="utf-8"))
    hook_log = os.path.join(HERE, "hook_vip.log")
    api_log = os.path.join(HERE, "mock_vip.log")
    app_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "RUNKIT", "app")
    app_log = os.path.join(app_dir, "logs", "app.log")
    crash_log = os.path.join(app_dir, "logs", "crash.log")
    for f in (hook_log, api_log, app_log, crash_log):
        try:
            os.remove(f)
        except OSError:
            pass
    srv = subprocess.Popen([PY, os.path.join(HERE, "mock_api.py"), "--site", site_path, "--port", str(port)],
                           cwd=HERE, stdout=subprocess.DEVNULL, stderr=open(api_log, "w", encoding="utf-8"))
    time.sleep(0.7)
    env = os.environ.copy()
    env.update({
        "RK_API": "http://127.0.0.1:%d" % port,
        "RK_AUTO_TOKEN": "local-token",
        "RK_PUBKEY": site.get("pubkey_b64", ""),
        "RK_AUTOLAUNCH": "1",
        "RK_LOG": hook_log,
        "QT_QPA_PLATFORM": os.environ.get("RK_QPA", "offscreen"),
    })
    p = subprocess.Popen([EXE], env=env, cwd=os.path.dirname(EXE),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        cmds = [c for c in (os.environ.get("RK_IPC", "") or "").split(",") if c]
        sent = 0
        while time.time() - t0 < wait_s:
            if p.poll() is not None:
                break
            if cmds and sent < len(cmds) and time.time() - t0 > 6.0 + sent * 1.5:
                try:
                    with open(r"\\.\pipe\RUNKIT_ipc", "r+b", buffering=0) as f:
                        f.write(cmds[sent].encode())
                        time.sleep(0.1)
                        try:
                            resp = f.read(200)
                        except Exception:
                            resp = b""
                    print("ipc %r -> %r" % (cmds[sent], resp))
                except Exception as e:
                    print("ipc %r failed: %r" % (cmds[sent], e))
                sent += 1
            time.sleep(0.2)
        print("loader exited early:", p.poll())
    finally:
        if p.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        srv.terminate()
        try:
            srv.wait(timeout=2)
        except Exception:
            srv.kill()
    for title, path in (("hook_vip.log", hook_log), ("app.log", app_log), ("crash.log", crash_log), ("mock_vip.log", api_log)):
        print("=" * 20, title)
        try:
            txt = open(path, "r", encoding="utf-8", errors="replace").read()
            print(txt[-6000:])
        except Exception as e:
            print("(missing:", e, ")")


if __name__ == "__main__":
    main()
