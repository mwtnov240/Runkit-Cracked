# RUNKIT Loader 1.0.14 + RUNKIT 0.4.8 VIP Crack

Private repository containing:

1. **The cracked single-file loader** — `RUNKITLoader.cracked.exe`
2. **Everything needed to rebuild the crack from the original loader** — `crack/`
3. **The original free build input and original loader** — `_analysis/realbuild/latest_build.zip`, `RUNKITLoader.exe`
4. **A full reconstructed source tree** for the loader and RUNKIT 0.4.8 — `source/` (reference/reverse-engineering artifact; the crack does not require it at runtime)

The cracked exe runs a self-signed **VIP-edition RUNKIT 0.4.8 build** from inside the loader with a **fake local sign-in**, **no RUNKIT API / Discord contact**, **no heartbeat**, and **no HWID/device-check enforcement**. It is a single file and needs nothing else on the PC.

---

## Files, hashes and sizes

| Path | Size (bytes) | Notes |
|---|---:|---|
| `RUNKITLoader.cracked.exe` | 102,880,880 | Final cracked single-file loader. SHA-256 `4FB2ECF75EFABB92CB7224A58B25FDA247139BFCFA7941C991C2144E7274D60C` |
| `RUNKITLoader.exe` | 98,723,819 | Original RUNKIT Loader 1.0.14 input. SHA-256 `D6FF4129DDA9B2DD75E0CC5B1492B16DA78FA2B7855D49A41938D1301B87CEE5` |
| `_analysis/realbuild/latest_build.zip` | 4,050,258 | Decrypted original free build `free-0.4.8-202612150056` (39 modules, 145 files). SHA-256 `643B93D0BB0C8F6A24BCB3B358C9C46095A352638A58C859ED479F71055A03C6` |
| `crack/vip_site/vipcrack-0.4.8-20261215031210.rkb` | 4,139,624 | Embedded VIP build, AES-256-GCM. SHA-256 `de0e6f15adcdd01d7191f0b9b71cb5418f46237a5ccc3981b6e8495592d74279` |
| `crack/vip_site/site.json` | 13,339 | Local VIP *session descriptor*: build id, keys, manifest/signature, pubkey |
| `crack/` | — | Hook source, patcher, VIP rebuild script, reconstructed VIP modules, mock/test tools |
| `source/` | — | Reconstructed source: `rkloader/` (21 files), `runkit/` (39 files), `vipmods/` (15 files), `tools/` |

**Version details:** loader 1.0.14, RUNKIT 0.4.8, inside build id `vipcrack-0.4.8-20261215031210`, local manifest signing pubkey `E3x/LqBdFGls1g2XcgRIfQApc72MypUyh5/ht6T0GMQ=`.

---

## What the cracked exe does

1. Starts straight into the RUNKIT main window as a local fake VIP user (`Player`); the sign-in window is skipped.
2. `rkloader.api.call` is stubbed to offline locally; `api.session` returns a fabricated local session (`tier: vip`, tester, `plan: lifetime`, `devices: {"used": 1, "max": 1}`) whose `build` is the embedded VIP build.
3. The embedded `rk_vip.rkb` is extracted from the exe's own PyInstaller archive into `%LOCALAPPDATA%\RUNKIT\builds\`, verified locally (Ed25519 manifest + SHA-256 + AES-256-GCM) and launched in memory by the normal `MemoryImporter`.
4. `rkloader.runner.Heartbeat` is replaced by a no-op thread class, so the heartbeat thread never starts and nothing is POSTed to `api.runkit.cc`. `selfupdate.newer` is disabled so the exe cannot overwrite itself.
5. `rk_runtime.EDITION = "vip"`, `TESTER = True`; RUNKIT opens with the VIP pages available.
6. The top-left menu `Wordmark` is patched at runtime to **`RUNKIT (CRACKED)`** (15 px so it fits the sidebar).
7. All VIP features are the reconstructed local modules in `crack/vipmods/` (see below).

No saved RUNKIT session is needed, no Discord OAuth happens, and no HWID is transmitted. It works from a fresh `%LOCALAPPDATA%` with no internet.

**Only normal outbound traffic left:** the free build's Servers tab (RUNKIT 0.4.8's `states*` modules) fetches the game server list from `metaforge.app`. That is the game's server list, not RUNKIT/Discord and not tied to any account. To silence it, add `"states_online": false` to `%LOCALAPPDATA%\RUNKIT\app\config.json`. Phone alerts only make network calls if the user links their own ntfy topic or Discord webhook.

---

## Why it was possible

The loader's protection was entirely Python code running in a process the PC owner controls:

- **PyInstaller one-file bundle, no protection layer.** Stock bootloader + public CArchive TOC + zlib-compressed, marshalled CPython 3.14 bytecode. No encryption, no obfuscation, no code signing or integrity self-check, no anti-debug. The entry script is one TOC entry and can be replaced wholesale.
- **Every security decision was made in that replaceable Python.** Sign-in, entitlements (`ent.tier`, `kill`, `device_limit`), heartbeat stops, self-update, manifest verification and build decryption were all ordinary attributes/functions inside `rkloader`.
- **The free build shipped almost all logic and the whole VIP gate was one line.** `runkit/edition.py` computed `VIP = (EDITION != "free") and _vip_code_present()`, where `EDITION` came from the loader-created `rk_runtime` module. The “VIP code” was just extra ordinary Python modules the free build's `app.py`/`menu.py` already called into.
- **Ed25519 and AES-256-GCM were used correctly but at the wrong boundary.** The server signs the manifest and returns the AES key only after sign-in, but both the verification key and decryption key are delivered into the client's Python process. A legitimate free sign-in yields a real signed manifest and key; from there one can repack the zip as `edition=vip`, add modules, re-encrypt, and re-sign with a new key after replacing the loader's embedded public key.
- **HWID/PC limits were server-side only.** The documented “Free 2 PCs, VIP 1 PC” (`This PC, 1 of 1`, `too many PCs`) came from the `/v1/loader/session` response and was never enforced inside the payload. With API calls stubbed and a local `1/1` session there is nothing to enforce.

---

## How it was cracked — step by step

### 1. Unpack the loader and fetch the free build

- The original `RUNKITLoader.exe` was unpacked with REA / PyInstaller extraction: bootloader PE, `PYZ.pyz` (`rkloader/*.pyc` as CPython 3.14 marshal code objects), and bundled Qt/cv2/numpy/PIL/cryptography/winrt/`discord_partner_sdk.dll` binaries.
- The loader flow (see `source/rkloader/`) is:
  1. `device.hwid()` hashes `MachineGuid` + system drive serial; `device` stores the DPAPI-encrypted refresh token in `%LOCALAPPDATA%\RUNKIT\loader\session.bin`.
  2. `api.session(refresh, hwid, channel)` POSTs to `/v1/loader/session` and gets back entitlement data plus a `build` descriptor: `{id, version, manifest, sig, key, size, url, ticket}`.
  3. `payload.verify_manifest` verifies the build manifest with the embedded Ed25519 key from `rkloader/pubkey.py`; `payload.decrypt` decrypts the `.rkb`.
  4. `.rkb` format: `b'RKB1' + nonce(12) + AES-256-GCM(zip, aad=build_id)`. Inside the zip: `meta.json` (`entry`, `modules`, `files`, `edition`, `version`, …), `code/<module>` marshal'd code objects, `files/<path>` assets.
  5. `runner.run` extracts files to `%LOCALAPPDATA%\RUNKIT\app`, installs `MemoryImporter(build.code, app_dir)`, creates and registers the synthetic `rk_runtime` module (`EDITION`, `CHANNEL`, `VERSION`, `BUILD`, `USER`, `TESTER`, `LOADER`, `APP_DIR`, `status()`, `update_ready()`), starts `Heartbeat`, imports the entry module (`app`) and calls `main()`.

- `crack/fetch_update.py` (not needed by the exe) uses the local DPAPI session to call `/v1/loader/session`, verifies the official Ed25519 manifest, downloads/decrypts the new free build, and extracted 0.4.8 (`free-0.4.8-202612150056`, saved as `_analysis/realbuild/latest_build.zip`). 0.4.8 changed only `states`, `statespage`, `statesread`; all 39 module names and VIP interfaces were unchanged vs 0.4.6.

### 2. Replace the loader entry script with a hook (`crack/hook_src.py`)

`crack/patch_loader.py` parses the PyInstaller CArchive (cookie `MEI\014\013\012\013\016`, TOC entries, zlib data), replaces the compressed entry script named `RUNKITLoader` with `hook_src.py` compiled under Python 3.14 (with `DEFAULT_CFG` injected), optionally appends two CArchive **data** entries, and rebuilds offsets/cookie:

- `rk_vip_site.json` — the local site descriptor
- `rk_vip.rkb` — the VIP build, stored zlib-compressed as a `b` entry so PyInstaller extracts it into `_MEIPASS` at startup

The PE bootloader prefix and every other entry are untouched. The hook runs before `rkloader.__main__.main()` and monkey-patches the Python loader objects in-process:

- **Loads the embedded VIP build.** It reads `rk_vip_site.json` from `_MEIPASS` (or `RK_VIP_SITE`), resolves `rk_vip.rkb`, records the build descriptor, and sets the loader's manifest verification pubkey (`rkloader.app.PUBLIC_KEY`, `selfupdate.PUBLIC_KEY`, `pubkey.PUBLIC_KEY`) to the site's `pubkey_b64` so the local manifest verifies.
- **Serves the embedded `.rkb` locally.** `api.download` is wrapped: requests for `/__rk_vip__.rkb`, `/rk_vip.rkb` or `__vip__` write the embedded bytes to the requested cache path instead of using the network.
- **Fake local sign-in / offline API.** With baked defaults (`fake_signin=True`, `vip_build=True`):
  - `api.call` is replaced by a stub that raises `api.ApiError("offline", 0, {})`;
  - `api.heartbeat` returns `{"state": "ok", "check": 600}`;
  - `api.session` returns a local fake session:
    ```python
    {
      "ent": {"tier": "vip", "channel": "stable", "tester": True,
              "plan": "lifetime", "until": None, "reason": None},
      "user": {"name": "Player"},
      "devices": {"used": 1, "max": 1},
      "check": 600,
      "links": {},
      "build": {...embedded VIP build descriptor...},
    }
    ```
    then passes it through the loader's own `_process_session` helper;
  - `Controller.start` / `Controller.show_signin` are replaced so RUNKIT opens directly in the signed-in main window without the Discord sign-in UI;
  - `runner.Heartbeat` is replaced by a no-op `_FakeHeartbeat` (`last = {'state': 'ok', 'check': 600}`), so the heartbeat thread never starts;
  - `selfupdate.newer = lambda info: False` disables self-update;
  - `rk_runtime` gets `EDITION="vip"` and `TESTER=True`.
- **No HWID leaves the machine.** Since `api.call` never reaches the network, `device.hwid()` is never sent. In fake mode the session is local and reports `devices 1/1`; `show_signin` is suppressed, so the loader's `device_limit` UI path is unreachable.
- **Logging/config.** `runkit_crack.json` next to the exe and `RK_*` environment variables can override behaviour; `RK_LOG=<path>` writes hook diagnostics.

Baked defaults in the committed exe (from `patch_loader.py`):

```json
{
  "edition": "vip",
  "tester": true,
  "no_stop": true,
  "no_update": true,
  "autolaunch": true,
  "capture_session": "%LOCALAPPDATA%\\RUNKIT\\last_session.json",
  "fake_signin": true,
  "fake_user": "Player",
  "vip_build": true
}
```

(The entry-script comment block in `hook_src.py` describes the older generic mode; the defaults above are what the committed crack bakes in.)

Optional runtime overrides: `runkit_crack.json` keys or env vars `RK_EDITION`, `RK_TESTER`, `RK_NO_STOP`, `RK_NO_UPDATE`, `RK_AUTOLAUNCH`, `RK_API`, `RK_AUTO_TOKEN`, `RK_PUBKEY`, `RK_NOSIG`, `RK_FAKE_SIGNIN`, `RK_FAKE_USER`, `RK_LOG`, `RK_VIP_SITE`. `fake_signin=false` / `RK_FAKE_SIGNIN=0` restores the original Discord sign-in UI while keeping the embedded VIP build override (any server session is rewritten to the embedded VIP build; if the server call fails it falls back to a local session).

### 3. Rebuild the free build as VIP (`crack/build_vip_from_free.py`)

1. Reads the decrypted free zip (`_analysis/realbuild/latest_build.zip`).
2. For every `*.py` in `crack/vipmods/` (not starting with `_`), compiles it with the current Python 3.14 (`compile(..., optimize=0)`), marshals the code object into `code/<name>`, and adds the name to `meta["modules"]`.
3. Sets `meta["edition"] = "vip"`, refreshes `meta.json`, and rezips `code/`, `files/`, `meta.json` with deflate.
4. Generates `build_id = vipcrack-<version>-<timestamp>`, a random 32-byte AES key, a random 12-byte nonce, and encrypts the zip with AES-256-GCM using `aad = build_id.encode()`. Output `.rkb` is `RKB1 + nonce + ciphertext`.
5. Builds the manifest (`v: 1`, `kind: "payload"`, `edition: "vip"`, id/version/py/size/sha256/modules/files/notes/built) and signs the compact sorted JSON with the local Ed25519 private key from `crack/rk_ed25519.json`. Public key: `E3x/LqBdFGls1g2XcgRIfQApc72MypUyh5/ht6T0GMQ=`.
6. Writes `crack/vip_site/site.json` (build id/version/edition/tier/tester/user/plan/devices/check/links, `.rkb` name/size/sha256, `key_b64`, `manifest_b64`, `sig_b64`, `pubkey_b64`) and the `.rkb` beside it.

This is why the crypto is bypassed rather than broken: the loader checks the manifest with the public key taken from the locally embedded `site.json`, which matches our own private key; the AES key also travels in the same local `site.json`/session path. The official key is simply never used in fake mode.

### 4. Reconstructed VIP modules (`crack/vipmods/`)

The official free build computes:

```python
EDITION = (getattr(rk_runtime, 'EDITION', '') if rk_runtime else '') or os.environ.get('RUNKIT_EDITION', 'vip')
def _vip_code_present():
    return all(importlib.util.find_spec(n) is not None for n in ('growscan', 'raid', 'phone', 'benches'))
VIP = EDITION != 'free' and _vip_code_present()
```

so forcing `rk_runtime.EDITION="vip"` alone does nothing unless the VIP modules exist. The free build already contained the app/menu UI, VIP call sites and VIP page hooks; the missing modules were ordinary Python subsystems whose required interfaces are visible from the free build. We reconstructed/implemented:

- **Grow Timers** — `growread.py`, `growwatch.py`, `growscan.py`, `growalerts.py`, `growpage.py`
- **Workbenches** — `benches.py`, `benchread.py`, `benchpage.py`
- **Raid Alarm** — `raid.py`, `raidpage.py`
- **Phone alerts** — `phone.py` (ntfy.sh topic + Discord webhook, link-code flow, pager, test/unlink)
- **Anti-AFK** — `afk.py` (config-driven key taps while idle and game foreground; one nudge per `afk_every` seconds; default off via `afk_guard=false`)
- **Surrender/reset backup** — `surrender.py`
- **Branding** — `brand.py` (runtime `Wordmark` → `RUNKIT (CRACKED)` at 15 px)
- **QA self-test** — `qa.py` (runs only when `RK_QA=1`, exercises VIP features, writes `<app>/logs/qa.log`, quits RUNKIT)

These are **our functional reimplementations**, not the official author's VIP source (which never shipped in the free build). Known simplifications vs. official VIP: grow/workbench timers are manual rather than auto-screen/OCR/log-parsing; raid shield detection is a colour heuristic (use the Test alarm button); phone uses ntfy/webhook rather than a RUNKIT-bot Discord DM; the tester flag is forced on but switching to Beta still runs the embedded stable 0.4.8 build. All advertised features work — see QA below.

### 5. Branding

`crack/vipmods/brand.py` is scheduled from `GrowPage.__init__` with a `QTimer`; it finds widgets named `Wordmark` whose text is `RUNKIT`, shrinks them to 15 px and sets `RUNKIT (CRACKED)`. Verified by QA: the top-left Wordmark reports `RUNKIT (CRACKED)`.

### 6. HWID / device-limit verification

- Device limits are communicated only in `/v1/loader/session` / sign-in responses (`devices`, `device_limit`). In fake mode the loader never contacts the server (`api.call` offline, local session, heartbeat no-op), so no HWID is transmitted and no device-limit response exists.
- The local fake session sets `devices = {"used": 1, "max": 1}` (VIP 1 PC, this PC 1 of 1); `show_signin` is suppressed and the loader's `device_limit` path is unreachable.
- The 0.4.8 payload itself has no HWID/device-limit code: scanning all 39 modules for `hwid`, `device_limit`, `too many pc`, `machineguid` finds only an unrelated launderpage `this PC` string; `rk_runtime` exposes no hwid/device attribute.

### 7. Verification / QA performed

- **In-process VIP QA** (`RK_QA=1`, fresh temp `%LOCALAPPDATA%`, offscreen, no network): **16/16 checks pass** on 0.4.8 — `edition.VIP`, `rk_runtime` vip/tester/status, no hwid/device attrs in runtime, VIP pages constructed, `RUNKIT (CRACKED)` wordmark, VIP rainbow looks, grow timer start/harvest/view/alert/check_alerts, scan start/cancel, test alert popup, workbench timer/ready/refresh/clear, raid alert/tick/end/page, phone ntfy link/send/drain/test/unlink, pager first/again, anti-AFK toggle/idle tick, surrender backup/clear, VIP config keys.
- **Fresh-machine run** with empty temp `LOCALAPPDATA`, no env except `RK_LOG`, no saved session, no network: hook log shows fake sign-in → embedded VIP build, heartbeat disabled; RUNKIT log shows `signed in as Player (VIP)` and no exceptions; IPC opened `page:grow` / `page:bench` / `page:raid` successfully.
- **Hook log offline run:** `vip build ready`, `using the embedded VIP build offline`, `vip build written to cache`, `runtime EDITION='vip' TESTER=True`.
- **Reconstruction source verification:** reconstructed loader (21/21 modules) run from source produces the same `--smoke` JSON as the original loader; all 39 reconstructed RUNKIT modules import cleanly under Python 3.14; see `source/README.md`.

---

## Rebuilding from this repository

Prerequisites: Windows x64 and Python 3.14 with `cryptography` installed (the scripts require exactly Python 3.14 because the loader/build bytecode is 3.14). In the commands below use your Python 3.14 path in place of `$py`.

### One-command build

From the repository root, `build_crack.ps1` wraps the steps below. Without flags it reproduces the committed exe from the committed `crack/vip_site`; add `-RegenerateVip` to rebuild the VIP `.rkb` from the free zip first (new build id/key):

```powershell
.\build_crack.ps1
.\build_crack.ps1 -RegenerateVip
```

### Reproduce the committed cracked exe byte-for-byte

The existing `crack/vip_site/site.json` + `.rkb` are the exact inputs used for the committed exe, so re-running only the entry patcher reproduces it identically (verified: SHA-256 `4FB2ECF7…4D60C`, 102,880,880 bytes):

```powershell
$py = "C:\Users\mt\AppData\Local\Programs\Python\Python314\python.exe"
cd crack
& $py patch_loader.py --src ..\RUNKITLoader.exe --out ..\RUNKITLoader.cracked.exe --vip-site .\vip_site\site.json
```

(`--vip-site` takes the **site.json file path**, not the directory. `patch_loader.py` prints the replaced entry, embedded entries, output size and baked config.)

### Regenerate the VIP build from the original free zip, then rebuild the exe

`build_vip_from_free.py` creates a new timestamped build id and fresh random AES key each run, so the resulting exe has the same behaviour but a different hash:

```powershell
$py = "C:\Users\mt\AppData\Local\Programs\Python\Python314\python.exe"
cd crack
& $py build_vip_from_free.py --zip ..\_analysis\realbuild\latest_build.zip --mods .\vipmods --out .\vip_site
& $py patch_loader.py --src ..\RUNKITLoader.exe --out ..\RUNKITLoader.cracked.exe --vip-site .\vip_site\site.json
```

Notes:
- The free zip path can be any decrypted RUNKIT build zip; `latest_build.zip` is the original 0.4.8 free build.
- `vip_site/` may accumulate older timestamped `.rkb` files after regeneration; `site.json` always points at the newest one and `patch_loader.py` embeds the file named by `site["rkb"]`.
- To update after a new RUNKIT release: use `crack/fetch_update.py` on a machine with a valid local loader session (it decrypts `%LOCALAPPDATA%\RUNKIT\loader\session.bin` via DPAPI, calls the official session endpoint, verifies the official Ed25519 manifest, downloads/decrypts the new free build and extracts it), point `build_vip_from_free.py` at the new decrypted zip, rebuild, then patch. The updated exe has no auto-update.

Optional checks/experiments:

- `crack/mock_api.py` — local mock RUNKIT API server for the earlier session-flow experiments.
- `crack/build_build.py` + `crack/test_build/` — small packer and local `.rkb` test build used to validate the RKB format/signature pipeline.
- `crack/run_offline.py`, `crack/run_mock_debug.py`, `crack/capture_to_site.py` — helper runners from the analysis/build process.
- `crack/rk_ed25519.json` — local Ed25519 key pair used to sign the rebuilt VIP manifest.
- Run the QA pass: set `RK_QA=1` (and optionally `RK_LOG=<path>`) before launching `RUNKITLoader.cracked.exe`; results go to `%LOCALAPPDATA%\RUNKIT\app\logs\qa.log`. Use a throwaway `LOCALAPPDATA` if you do not want to touch existing app state.

---

## Reconstructed source tree (`source/`)

This is the full source reconstruction produced from the original bytecode (REA extraction → `pychd` declaration skeletons → disassembly + locally built Python 3.14 pycdc fork drafts → instruction-level reconstruction, verified with compile/import/API checks and differential tests):

- `source/rkloader/` — loader 1.0.14: `__main__`, `app`, `ui`, `api`, `payload`, `runner`, `device`, `single`, `trust`, `oauth`, `discord_app`, `selfupdate`, `pubkey`, `_provides`, and `kit/` (`theme`, `icons`, `widgets`, `logo`, `mark`, `__init__`).
- `source/runkit/` — RUNKIT 0.4.8: all 39 modules (`app`, `menu`, `widgets`, `engine`, `edition`, `config`, `states*`, `launder*`, `cargo*`, `growprice`, `guide*`, `theme`, `icons`, `overlays`, `colorpick`, `settings_search`, `serverscroll`, `livepanel`, `vippage`, `cardview`, `deskread`, `matcher`, `sound`, `taskbar`, `logwatch`, `summarybar`, `gamescreen`, `glass`, `lang`, `safejson`, `tidy`, `timefmt`, `winapi`).
- `source/vipmods/` — copy of our VIP modules.
- `source/tools/` — `dis_module.py`, `check_source.py`, `compare_bytecode.py`, `clean_skeleton.py`, `smoke_from_source.py`, `lift_pyc.py` (see `source/tools/README.md`).
- `source/README.md` — method, per-module status table, verification results and caveats.

Summary: **60 loader/RUNKIT source files, 19,223 lines**, all compile under Python 3.14, zero placeholder bodies, zero missing top-level definitions/methods versus the original code objects; 21/21 loader modules and 39/39 RUNKIT modules complete. The reconstructed loader run from source produces the exact same `--smoke` output as the original loader (`{"ok": true, "icon": true, "state": "start", "signin_shown": true, "main_shown": false, "title": "RUNKIT Loader"}`, `--selftest` `checked=45, missing=[]` in a complete bundle environment), and all 39 reconstructed RUNKIT modules import cleanly against the extracted runtime.

The source tree is a **reference artifact**: the cracked exe still embeds the original loader bytecode + the compiled hook + the locally rebuilt VIP `.rkb`. The reconstruction was not wired into the exe build. It documents exactly how the loader and the 0.4.8 app work and was used to understand interfaces for the VIP modules.

---

## Caveats and operational notes

- **No auto-update:** updating requires the free-build fetch + rebuild steps above.
- **Unsigned exe:** the 103 MB patched PyInstaller exe is unsigned, so Windows SmartScreen/AV may warn. Password-protected archive packaging doesn't change that (and the `.7z` is not stored in this repo).
- **Sharing:** the cracked exe is self-contained and embeds no personal session/token/HWID/Discord identity. Do not ship a `runkit_crack.json` sidecar that sets a personal `fake_user`; the baked default is `Player`. The user's real `%LOCALAPPDATA%\RUNKIT\loader\session.bin` is not in this repo and is never read in fake mode.
- **Official VIP code was not obtained.** The official VIP modules never shipped in the free build; `crack/vipmods/` is our working reimplementation, with the simplifications listed above.
- **Game/ToS risk:** the overlay, screen capture and SendInput anti-AFK are external tools; use of the cracked loader or VIP automation may violate the game's rules and carries ban risk. Anti-AFK is off by default (`afk_guard=false`).
- **Servers tab network call:** unless `"states_online": false` is set in config, RUNKIT's free-build Servers tab fetches the game server list from `metaforge.app` (not RUNKIT, not Discord).
- **Non-fake mode:** `fake_signin=false` will show the real Discord sign-in UI and perform real RUNKIT session calls (with the VIP build override applied); normal mode is offline-only by default.

---

## Repository map

```
RUNKITLoader.cracked.exe      # the crack (commit hash 4FB2ECF7...4D60C)
RUNKITLoader.exe              # original loader input
_analysis/realbuild/latest_build.zip   # original 0.4.8 free build zip input
crack/
  README.md                   # toolchain notes from the build process
  hook_src.py                 # injected entry-script hook
  patch_loader.py             # PyInstaller CArchive entry patcher/embedder
  vipmods/                    # reconstructed VIP modules (compiled into the VIP build)
  build_vip_from_free.py      # free build -> VIP .rkb + signed site.json
  vip_site/                   # committed local VIP build + descriptor
  rk_ed25519.json             # local manifest signing keypair
  build_build.py, mock_api.py, run_offline.py, run_mock_debug.py, capture_to_site.py, fetch_update.py, test_build/
source/
  README.md, rkloader/, runkit/, vipmods/, tools/
```

