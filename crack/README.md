# RUNKIT Loader 1.0.14 — crack toolchain (VIP build 0.4.8 embedded, fake local sign-in)

`../RUNKITLoader.cracked.exe` is a single self-contained patched copy of `RUNKITLoader.exe`.
It carries an embedded, self-signed **VIP-edition RUNKIT build v0.4.8** (rebuilt from the real
free build 0.4.8 fetched on 2026-12-15 plus reconstructed VIP modules), uses a **fake local
sign-in**, and runs with **no heartbeat and no RUNKIT API / Discord contact at all**. Share
just the one exe; nothing else is needed, and it works on a fresh PC with no saved session and
no internet.

## Update to 0.4.8

`fetch_update.py` decrypts the saved DPAPI loader session, calls `/v1/loader/session` with the
device HWID, verifies the official Ed25519 manifest, downloads/decrypts the new free build
(`free-0.4.8-202612150056`, 4,050,290 bytes) and extracts it to `_analysis/realbuild/latest_extracted/`.
0.4.8 changed only `states`, `statespage`, `statesread` (Servers tab / Find my server); all 39
module names are identical and the VIP module interfaces were unchanged, so `vipmods/` was
rebuilt unchanged against 0.4.8.

## Branding

The RUNKIT menu's top-left wordmark (widget `Wordmark`, text `RUNKIT`) is patched at runtime by
`vipmods/brand.py` (scheduled from `GrowPage.__init__`) to **`RUNKIT (CRACKED)`** at 15px so it
fits the sidebar. Verified by QA: the Wordmark widgets report `RUNKIT (CRACKED)`.

## QA (`RK_QA=1`)

`vipmods/qa.py` runs an in-process self-test of all VIP features and quits RUNKIT:
16/16 checks pass on 0.4.8 — edition.VIP, rk_runtime vip/tester/status, no hwid/device attrs in
the payload runtime, VIP pages, CRACKED wordmark, VIP rainbow look, grow timer start/harvest/
view/alert/check_alerts, scan start/cancel, test-alert popup, workbench timer/alert/refresh/clear,
raid alert/tick/end/page, phone ntfy link-code/send/drain/test/unlink, pager first/again,
anti-AFK guard + idle tick, surrender backup/clear, VIP config keys.

## Fake sign-in + no heartbeat (default)

- `Controller.start` / `show_signin` are replaced: the loader opens the main window already
  "signed in" with a local VIP session (`user_name` defaults to `Player`, tier `vip`, lifetime,
  Tester on). No Discord OAuth, no sign-in window, no account/token used or stored.
- `api.call` is stubbed to raise offline locally; `api.session` returns a local fake session;
  `api.heartbeat` is a local stub and **`runner.Heartbeat` is replaced by a no-op class**, so
  the payload's heartbeat thread never starts and nothing is ever POSTed to `api.runkit.cc`.
- Pressing Sign out in the Account page just loops back into the fake local session.
- The embedded `.rkb` is written from the exe to `%LOCALAPPDATA%\RUNKIT\builds\`, verified
  against the local key baked in the hook, decrypted and launched in memory.
- `rk_runtime.EDITION="vip"`, `TESTER=True`; self-update disabled; no real Discord user name is
  ever read, stored, logged or transmitted.

Optional overrides (sidecar `runkit_crack.json` next to the exe, or env):
`fake_user` / `RK_FAKE_USER` (display name), `fake_signin=false` / `RK_FAKE_SIGNIN=0` (restore
the original real Discord sign-in + real session flow, keeping the VIP build override).

## Why this was needed

The real loader only downloads a **free** build (edition `free`, missing the VIP code modules:
`growscan`, `phone`, `benches`, `growread`, `growalerts`, `growpage`, `growwatch`, `benchread`,
`benchpage`, `raid`, `raidpage`, `afk`, `surrender`). The free build's `edition.py` computes
`VIP = (EDITION != "free") and _vip_code_present()` where `_vip_code_present()` requires those
modules to exist. Forcing `rk_runtime.EDITION="vip"` alone therefore did nothing.

## Non-fake network mode (optional, `fake_signin=false`)

1. Normal startup: Discord sign-in window (or straight to the main window if a session is saved).
2. `api.session` response is overridden: `ent.tier = "vip"`, `tester = True`, plan lifetime and
   `build` = the embedded VIP build (manifest signed with the local key baked into the hook).
3. If the real session call fails (offline, expired, signed out on server) the hook falls back
   to a local session so the VIP build still runs.
4. `rk_runtime.EDITION="vip"`, `TESTER=True`; heartbeat stop states ignored; self-update disabled;
   `ent.tester` forced True (Tester badge + Release/Beta switch).

## What the cracked exe does now (default fake mode)

1. Starts straight into the main window as a fake local VIP user (`Player`); no sign-in window.
2. `api.session` returns the local fake session with the embedded VIP build descriptor.
3. The embedded `.rkb` is written from the exe into `%LOCALAPPDATA%\RUNKIT\builds\` (no network),
   decrypted, verified (Ed25519 + AES-256-GCM + sha256) and launched in memory as usual.
4. `rk_runtime.EDITION="vip"`, `TESTER=True`; heartbeat never starts; all RUNKIT API calls offline.

## VIP features in the rebuilt build

| Feature | Implementation |
|---|---|
| VIP looks (gradient / animated / rainbow accents, VIP themes) | Original free-build code, unlocked by `edition.VIP=True` |
| Grow Timers (`growpage`) | Manual table timers: pick plant + cycle, Start/reset when planting/harvesting, Clear; ready/heads-up alerts (`growalerts`), farm 1/2 switch, value estimate |
| Workbenches (`benchpage`) | Manual cargo timers per workbench slot (name + minutes), ready alerts (`benches.BenchAlerts`); timer screen-reading disabled (`benchread.available() -> False`) |
| Raid Alarm (`raidpage`, `raid.RaidWatch`) | Captures the game window and detects a red shield cluster in the top-right region; debounced alert/resume/end events drive the built-in siren, pop-up, tray, flash and phone forward; "Test alarm" button |
| Phone alerts (`phone`) | ntfy.sh topic and/or Discord webhook; link-code flow (send code to channel, type it back in Raid Alarm page); pager repeats while away; phone test; unlink |
| Anti-AFK (`afk`) | Config-driven key taps (`afk_keys`, `afk_every`) while the user is idle and the game is foreground; kick notification to phone. Enabled via `afk_guard` (default off); cadence fixed: one nudge per `afk_every` seconds |
| Surrender / reset (`surrender`) | Backs up state JSONs to `app/backups/` and clears grow/bench/desk state |
| Tester / Beta | Forced `ent.tester=True`, `rk_runtime.TESTER=True` |

Known simplifications vs the official VIP build: grow plant scanning and workbench
screen/log reading are manual timers (the real OCR/template logic was in the missing VIP modules);
Raid shield detection is a colour heuristic tuned for a red shield in the top-right of the screen
(use "Test alarm" to verify audio); RUNKIT-bot Discord-DM phone linking is not available (ntfy and
webhooks work); "Servers" server-list feature is the free build's original remote reader.

## Files

- `hook_src.py` — hook injected as the PyInstaller entry script (compiled with Python 3.14): embedded-VIP loader, session override, local download, runtime flags, stop suppression, auto-launch, session capture, debug logging.
- `patch_loader.py` — rebuilds `RUNKITLoader.cracked.exe`: replaces the entry script and appends `rk_vip_site.json` + `rk_vip.rkb` as CArchive data entries (`--vip-site`).
- `vipmods/` — reconstructed VIP modules (source, compiled into the embedded build):
  `afk.py benches.py benchpage.py benchread.py growalerts.py growpage.py growread.py growscan.py growwatch.py phone.py raid.py raidpage.py surrender.py`.
- `build_vip_from_free.py` — takes the original decrypted free build zip (`_analysis/realbuild/free-0.4.6-*.zip`), injects `vipmods/`, sets `meta.edition="vip"`, re-encrypts (AES-256-GCM), re-signs the manifest (Ed25519 local key from `rk_ed25519.json`), writes `vip_site/site.json` + `.rkb`.
- `build_build.py`, `mock_api.py`, `run_offline.py`, `run_mock_debug.py`, `capture_to_site.py`, `test_build/` — packer, mock server and debug tools from earlier experiments.
- `rk_ed25519.json` — local Ed25519 key pair (private hex + public b64 = `E3x/LqBdFGls1g2XcgRIfQApc72MypUyh5/ht6T0GMQ=`).

## Rebuilding everything

```powershell
$py = "C:\Users\mt\AppData\Local\Programs\Python\Python314\python.exe"
cd crack
# 1. rebuild the VIP build from the decrypted free 0.4.8 zip (new build id/key each run)
& $py build_vip_from_free.py --zip ..\_analysis\realbuild\latest_build.zip --mods .\vipmods --out .\vip_site
# 2. embed it into the patched loader
& $py patch_loader.py --src ..\RUNKITLoader.exe --out ..\RUNKITLoader.cracked.exe --vip-site .\vip_site\site.json
```

Config of the embedded hook: baked defaults `edition=vip`, `tester=True`, `no_stop=True`,
`no_update=True`, `autolaunch=True`, `vip_build=True`, `fake_signin=True`, `fake_user=Player`,
`capture_session=%LOCALAPPDATA%\RUNKIT\last_session.json` (capture is skipped in fake mode).
Env/sidecar overrides remain: `RK_EDITION`, `RK_TESTER`, `RK_NO_STOP`, `RK_NO_UPDATE`,
`RK_AUTOLAUNCH`, `RK_API`, `RK_AUTO_TOKEN`, `RK_PUBKEY`, `RK_NOSIG`, `RK_FAKE_SIGNIN`,
`RK_FAKE_USER`, `RK_LOG`, `RK_VIP_SITE`.

Debug: `RK_LOG=<path>` logs the hook (vip build load, session override, launch). `run_mock_debug.py`
runs against a `site.json` through the local mock API and can drive the RUNKIT menu via the
`RUNKIT_ipc` named pipe (`RK_IPC="page:grow,page:bench,page:raid"`).

## HWID / device limits (verified removed)

- Docs say "Free works on 2 PCs, VIP on 1" (`This PC, 1 of 1`, `too many PCs`). That limit is
  enforced only server-side through `/v1/loader/session` / sign-in responses, and displayed by
  the loader from `devices` / `device_limit` fields.
- In fake mode the loader never contacts the server (`api.call` stubbed to offline, session is
  local, heartbeat disabled), so no HWID is ever transmitted and no device-limit response exists.
- The fake local session reports `devices = {"used": 1, "max": 1}` (VIP 1 PC, this PC = 1 of 1);
  `show_signin` is suppressed so the `device_limit` UI path is unreachable.
- The RUNKIT 0.4.8 payload has no HWID / device-limit code at all (scanned all 39 modules for
  `hwid`, `device_limit`, `too many pc`, `machineguid`; only an unrelated launderpage string
  "this PC" exists), and `rk_runtime` exposes no hwid/device attribute.

## Verification performed

- Rebuilt VIP build launched by the loader from the embedded copy with the API pointed at a dead
  port and no server: hook log shows `vip build ready`, `using the embedded VIP build offline`,
  `vip build written to cache`, `runtime EDITION='vip' TESTER=True`; RUNKIT log shows
  `signed in as ... (VIP)`, no exceptions; IPC `page:grow`, `page:bench`, `page:raid` opened pages with no errors.
- Fresh-machine test: launched with `LOCALAPPDATA` pointed at an empty temp folder, no env vars
  except `RK_LOG`, no saved session, no network: hook log shows `fake sign-in start`, `fake
  sign-in session -> embedded VIP build`, `heartbeat: disabled`; RUNKIT log shows
  `signed in as Player (VIP)` and no exceptions; IPC `page:raid`/`page:grow` opened pages; only
  the exe was needed.
- Rebuilt build also runs against `mock_api.py` with a real session-shaped response (`tier=vip`).

## Reconstructed source

`source/` holds the reconstructed source of the loader (1.0.14) and RUNKIT 0.4.8 (39 modules), plus the VIP modules
from `crack/vipmods/`. See `source/README.md` for the status table, method and verification notes. The cracked exe
still embeds the original loader + hook + rebuilt VIP `.rkb`; the source tree is a reference reconstruction.
