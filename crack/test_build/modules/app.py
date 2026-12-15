"""Test payload for the cracked RUNKIT loader (stands in for the real RUNKIT build)."""
import json
import os
import time


def main():
    import rk_runtime as rt
    out = os.environ.get("RK_TEST_OUT") or os.path.join(rt.APP_DIR, "rk_test_out.json")
    sleep_s = float(os.environ.get("RK_TEST_SLEEP", "2.5"))
    time.sleep(sleep_s)
    info = {
        "time": time.time(),
        "EDITION": rt.EDITION,
        "TESTER": rt.TESTER,
        "CHANNEL": rt.CHANNEL,
        "VERSION": rt.VERSION,
        "BUILD": rt.BUILD,
        "USER": rt.USER,
        "LOADER": rt.LOADER,
        "APP_DIR": rt.APP_DIR,
        "status": rt.status(),
        "update_ready": rt.update_ready(),
        "start_command": rt.start_command(),
        "cwd": os.getcwd(),
        "hello": open("hello.txt", "r", encoding="utf-8").read() if os.path.exists("hello.txt") else None,
        "shipped": sorted(os.listdir(".")),
    }
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=1)
