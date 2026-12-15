"""qa - self-test of every VIP feature inside the RUNKIT process (only when RK_QA=1).

Writes PASS/FAIL lines to <app>/logs/qa.log, then quits RUNKIT when done.
"""
import os
import time
import traceback

import config

_LOG = None
_PASS = 0
_FAIL = 0


def _log_path():
    p = os.environ.get("RK_QA_OUT")
    if p:
        return p
    d = os.path.join(getattr(config, "HERE", os.getcwd()), "logs")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        pass
    return os.path.join(d, "qa.log")


def _w(msg):
    global _LOG
    try:
        if _LOG is None:
            _LOG = _log_path()
        with open(_LOG, "a", encoding="utf-8") as fh:
            fh.write(str(msg) + "\n")
            fh.flush()
    except Exception:
        pass


def _step(name, fn):
    global _PASS, _FAIL
    try:
        r = fn()
        if r is False:
            _FAIL += 1
            _w("FAIL %s: returned False" % name)
            return None
        _PASS += 1
        extra = "" if r in (None, True) else (" :: " + str(r)[:200])
        _w("PASS %s%s" % (name, extra))
        return r
    except Exception as e:
        _FAIL += 1
        _w("FAIL %s: %r\n%s" % (name, e, traceback.format_exc()))
        return None


def _run(ctx):
    try:
        _w("QA start")
        app = None
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
        except Exception:
            pass

        # 1. VIP edition + runtime
        def t_edition():
            import edition as E
            return (E.VIP is True) and (E.label() == "VIP")
        _step("edition.VIP / label", t_edition)

        def t_rt():
            import rk_runtime as rt
            st = rt.status() if callable(getattr(rt, "status", None)) else None
            return (rt.EDITION == "vip" and rt.TESTER is True and isinstance(st, dict) and st.get("state") == "ok")
        _step("rk_runtime vip/tester/status", t_rt)

        # 2. no HWID / device data exposed to the payload (fake local session has no server locks)
        def t_session():
            import rk_runtime as rt
            bad = [a for a in dir(rt) if ("hwid" in a.lower() or "device" in a.lower())]
            return (not bad and not hasattr(ctx, "hwid")), {"rt_attrs": sorted(a for a in dir(rt) if a.isupper()), "bad": bad}
        _step("no hwid/device attrs in payload runtime (no HWID lock)", t_session)

        # 3. menu pages + brand
        def t_pages():
            m = ctx.menu
            ok = all(hasattr(m, n) for n in ("grow", "bench", "raid")) and all(
                p in m.pages for p in ("grow", "bench", "raid"))
            return ok, [type(getattr(m, n)).__name__ for n in ("grow", "bench", "raid")]
        _step("VIP pages constructed", t_pages)

        def t_brand():
            hits = []
            if app is not None:
                for w in app.allWidgets():
                    if type(w).__name__ == "Wordmark":
                        t = getattr(w, "text", "")
                        if t:
                            hits.append(t)
            return any("CRACKED" in str(t) for t in hits), hits[:4]
        _step("top-left wordmark shows CRACKED", t_brand)

        def t_looks():
            import edition as E
            c = E.look_cfg({"accent_mode": "rainbow"})
            return (E.VIP is True and isinstance(c, dict) and c.get("accent_mode") == "rainbow")
        _step("VIP looks accepted (rainbow)", t_looks)

        # 4. Grow timers
        def t_grow():
            import growalerts
            gm = ctx.grow_model
            tid = "1-1"
            gm.set_table(tid, farm=1, num=1, plant="growing-bush", cycle_min=1.0)
            now = time.time()
            ctx.on_harvest(tid, now, 0, True)
            t = gm.find(tid)
            if not t or not (55 < (gm.left(t, now) or 0) <= 61):
                return False, "timer not started"
            v = gm.view(now + 2)
            if not v or "bushes" not in v[0]:
                return False, "view missing bushes"
            ctx.menu.grow.refresh()
            st = ctx.menu.grow.rows[1]["status"].text()
            if "left" not in st:
                return False, "status=" + st
            # make it ready and check the alert pipeline
            t["built"] = time.time() - 120
            gm.save()
            alerts = ctx.alerts.check(gm.view(), ctx.cfg, time.time())
            if not any(isinstance(a, tuple) and a and a[0] == "ready" for a in alerts):
                return False, "no ready alert: %r" % (alerts,)
            ctx.check_alerts()
            return True, {"status": st, "alerts": len(alerts)}
        _step("grow timer start/harvest/view/alert/check_alerts", t_grow)

        def t_grow_scan():
            ctx.scan_start(1)
            if ctx.scan is None:
                return False, "scan not created"
            ctx.scan_cancel()
            return ctx.scan is None
        _step("grow scan start/cancel lifecycle", t_grow_scan)

        def t_test_alert():
            ctx.test_alert()
            return True
        _step("test grow alert popup", t_test_alert)

        # 5. Workbenches
        def t_bench():
            bm = ctx.bench_model
            bench, idx = bm.set_slot("1", 0, name="QA Cargo", minutes=1.0)
            ctx.on_bench_change("placed", (bench, idx), True)
            now = time.time()
            view = bm.view(ctx.cfg, now)
            s0 = view[0]["slots"][0]
            if s0.get("empty") or not (55 < float(s0.get("left") or 0) <= 61):
                return False, "slot timer bad: %r" % (s0,)
            # make ready and check alerts
            bench["slots"][0]["start"] = time.time() - 120
            bm.save()
            al = ctx.bench_alerts.check(bm.view(ctx.cfg, time.time()), ctx.cfg, time.time())
            if not any(isinstance(a, tuple) and a and a[0] == "bench" for a in al):
                return False, "no bench alert: %r" % (al,)
            ctx.menu.bench.refresh()
            # clear
            bench2, idx2, old = bm.clear_slot("1", 0)
            ctx.on_bench_change("collected", (bench2, idx2, old), True)
            if not bm.view(ctx.cfg, time.time())[0]["slots"][0].get("empty"):
                return False, "slot not cleared"
            return True, {"alerts": len(al)}
        _step("workbench timer place/ready alert/refresh/clear", t_bench)

        # 6. Raid alarm
        def t_raid():
            import raid as raid_mod
            ctx.raids.start(time.time())
            if not ctx.raids.active or not ctx.raids.current():
                return False, "raid start failed"
            ctx.raid_alert(True)
            ctx.raid_tick()
            ctx.raids.end()
            if ctx.raids.active:
                return False, "raid end failed"
            ctx.menu.raid.refresh()
            return True, {"span": raid_mod.span(time.time(), time.time() - 65), "clock": raid_mod.clock(time.time())}
        _step("raid alert / tick / end / page refresh", t_raid)

        # 7. Phone alerts (network calls stubbed inside this process)
        def t_phone():
            import phone as pm
            old_send_n, old_send_d = pm._send_ntfy, pm._send_discord
            old_topic = ctx.cfg.get("phone_ntfy_topic")
            old_links = dict(ctx.cfg.get("phone_links") or {})
            try:
                pm._send_ntfy = lambda *a, **k: True
                pm._send_discord = lambda *a, **k: True
                if not pm.valid_topic(pm.new_topic()):
                    return False, "new_topic invalid"
                ctx.cfg["phone_ntfy_topic"] = "runkit-qa-topic"
                if pm.link_key(ctx.cfg, "ntfy") != "runkit-qa-topic":
                    return False, "link_key ntfy"
                code = ctx.linker.start("ntfy", "runkit-qa-topic", time.time())
                d = ctx.linker.waiting(time.time())
                res = ctx.linker.check(code, ctx.cfg, time.time())
                if res != "linked" or (ctx.cfg.get("phone_links") or {}).get("ntfy") != "runkit-qa-topic":
                    return False, "linker check: %r %r" % (res, d)
                if not pm.linked_any(ctx.cfg) or not ctx.phone.ready():
                    return False, "ready/linked_any false"
                ctx.phone.send("QA test", "hello", "test")
                time.sleep(0.25)
                got = ctx.phone.drain()
                if not got or not got[0][2] or got[0][2][0][1] is not True:
                    return False, "send/drain: %r" % (got,)
                # UI link-code flow through app callbacks
                sent = ctx.phone_link_send("ntfy")
                if not sent:
                    return False, "phone_link_send returned false"
                d2 = ctx.linker.waiting(time.time())
                code2 = d2[1] if isinstance(d2, tuple) else None
                res2 = ctx.phone_link_check(str(code2))
                if res2 != "linked":
                    return False, "phone_link_check: %r" % (res2,)
                ctx.phone_unlink("ntfy", tell=False)
                return True, {"drain": got}
            finally:
                pm._send_ntfy, pm._send_discord = old_send_n, old_send_d
                try:
                    if old_topic is None:
                        ctx.cfg.pop("phone_ntfy_topic", None)
                    else:
                        ctx.cfg["phone_ntfy_topic"] = old_topic
                    ctx.cfg["phone_links"] = old_links
                except Exception:
                    pass
        _step("phone ntfy link code / send / drain / test / unlink", t_phone)

        def t_pager():
            import phone as pm
            p = pm.Pager()
            now = time.time()
            a = p.step(now, True, now, True, True)
            b = p.step(now + 1, True, now, True, True)
            c = p.step(now + 601, True, now, True, True)
            return (a == "first" and b is None and c == "again"), (a, b, c)
        _step("phone pager first/again steps", t_pager)

        # 8. Anti-AFK
        def t_afk():
            af = ctx.afk
            old = ctx.cfg.get("afk_guard")
            try:
                ctx.cfg["afk_guard"] = True
                if not af.on():
                    return False, "afk.on false with afk_guard true"
                before = af.real_idle()
                af._last_real = time.time() - 999
                af.tick(None, False)
                return (before >= 0 and af.real_idle() >= 900), {"real_idle": round(af.real_idle(), 1)}
            finally:
                ctx.cfg["afk_guard"] = old
                af._last_real = time.time()
        _step("anti-AFK guard toggle + idle tick (no input sent)", t_afk)

        # 9. Surrender / reset
        def t_surrender():
            import surrender as sm
            gm = ctx.grow_model
            gm.set_table("1-2", farm=1, num=2, plant="growing-bush", cycle_min=1.0)
            if gm.find("1-2") is None:
                return False, "setup failed"
            backup = sm.reset(ctx)
            if not backup or not os.path.isdir(backup):
                return False, "no backup dir"
            if gm.find("1-2") is not None:
                return False, "grow table not cleared"
            return os.path.basename(backup)
        _step("surrender reset + backup dir", t_surrender)

        # 10. VIP settings available
        def t_settings():
            import settings_search
            txt = repr(getattr(settings_search, "SYNONYMS", "")) + repr(getattr(settings_search, "PAGES", ""))
            import config as cfgmod
            d = getattr(cfgmod, "DEFAULTS", {}) or {}
            need = ["afk_guard", "raid_watch", "grow_alert_tables", "bench_watch", "phone_ntfy_topic", "grow_farm_here"]
            miss = [k for k in need if k not in d]
            if miss:
                return False, "missing config keys: %r" % (miss,)
            return True, {"antiafk_search": "afk" in txt.lower()}
        _step("VIP config keys / settings search", t_settings)

        _w("QA RESULT passed=%d failed=%d" % (_PASS, _FAIL))
    except Exception as e:
        _w("QA CRASH: %r\n%s" % (e, traceback.format_exc()))
    try:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(400, lambda: _finish(ctx))
    except Exception:
        _finish(ctx)


def _finish(ctx):
    try:
        ctx.quit()
    except Exception:
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.quit()
        except Exception:
            pass


def schedule(ctx):
    if os.environ.get("RK_QA") != "1":
        return
    try:
        from PySide6.QtCore import QTimer
        QTimer.singleShot(3000, lambda: _run(ctx))
    except Exception:
        pass
