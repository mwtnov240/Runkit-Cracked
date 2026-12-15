# RUNKIT source reconstruction

Behavior-oriented source trees recovered from the original CPython 3.14 bytecode of:

- **RUNKIT Loader 1.0.14** (`rkloader`, 22 code units: 16 modules + 6 under `kit/`) — `source/rkloader/`
- **RUNKIT build 0.4.8** (free build `free-0.4.8-202612150056`, 39 modules) — `source/runkit/`
- **VIP modules** (our own working reimplementation already shipped in the cracked build) — `source/vipmods/`

The original `.py` files were not shipped; the bytecode (line tables, qualnames, docstrings, constants, names and full
instruction stream) was intact. This is a reconstruction, not a byte-for-byte recovery of the author's files: comments,
formatting and some local variable names are lost/replaced where the build had obfuscated locals (`_A.._Z`).

## Layout

| Path | Contents |
|---|---|
| `source/rkloader/` | Loader package: `__main__`, `app`, `ui`, `api`, `payload`, `runner`, `device`, `single`, `trust`, `oauth`, `discord_app`, `selfupdate`, `pubkey`, `_provides`, plus `kit/` (`theme`, `icons`, `widgets`, `logo`, `mark`) |
| `source/runkit/` | RUNKIT 0.4.8: `edition`, `config`, `engine`, `app`, `menu`, `widgets`, `states*`, `launder*`, `cargo*`, `growprice`, `guide*`, `phone` glue, `winapi`, `theme`, `icons`, `overlays`, `colorpick`, `settings_search`, `serverscroll`, `livepanel`, `vippage`, `cardview`, `deskread`, `matcher`, `sound`, `taskbar`, `logwatch`, `summarybar`, `gamescreen`, `glass`, `lang`, `safejson`, `tidy`, `timefmt` |
| `source/vipmods/` | VIP feature modules (`grow*`, `bench*`, `raid*`, `phone`, `afk`, `surrender`, `brand`, `qa`) |
| `source/tools/` | Reconstruction/verification helpers (`dis_module.py`, `check_source.py`, `compare_bytecode.py`, `clean_skeleton.py`, `smoke_from_source.py`, `lift_pyc.py`); see `source/tools/README.md` |

## Method

1. **Extraction (REA / PyInstaller)** — Loader bootloader/`PYZ` unpacked; `rkloader/*.pyc` and the 0.4.8 build's
   `code/<module>` marshal code objects recovered.
2. **Declarations** — `pychd` rule pass gave signatures, docstrings, decorators, imports, class/function skeletons.
3. **Bodies** — reconstructed from the bytecode per module using full disassembly (`tools/dis_module.py`), a locally
   built Python-3.14 pycdc fork for rough drafts, and instruction-level review. Obfuscated aliases (`_A.._Z`) were
   resolved back to their values where clear.
4. **Verification** — every file compiled with Python 3.14; `tools/check_source.py` reports syntax status, line
   counts, leftover placeholders, and missing public definitions/methods versus the original code objects. Loader
   core modules were imported and exercised against the extracted bundle's dependencies (`cryptography`, PySide6).

## Status

**Result:** loader 21/21 modules complete; RUNKIT 0.4.8 39/39 modules complete. Across both trees: 60 source files, ~19,200 lines, zero compile failures, zero placeholder bodies, zero missing top-level definitions/methods versus the original bytecode. (VIP modules in `source/vipmods/` add 15 files / ~2,150 lines of our own implementation.)

Run the checker yourself:

```powershell
& "C:\Users\mt\AppData\Local\Programs\Python\Python314\python.exe" source\tools\check_source.py
```

`ok` = compiles; `PH=n` = bodies still carrying a placeholder marker; `NOTE=n` = reconstruction notes; `MISS=`/`MISSM=`
= names/methods present in the original bytecode but not found in the source.

| Module | Syntax | Lines | Placeholders | Notes | Missing vs original |
|---|---|---:|---:|---:|---|
| `loader:__init__` | ok | 5 | 0 | 0 |  |
| `loader:__main__` | ok | 143 | 0 | 0 |  |
| `loader:_provides` | ok | 4 | 0 | 0 |  |
| `loader:api` | ok | 145 | 0 | 0 |  |
| `loader:app` | ok | 1043 | 0 | 1 |  |
| `loader:device` | ok | 115 | 0 | 0 |  |
| `loader:discord_app` | ok | 174 | 0 | 0 |  |
| `loader:oauth` | ok | 108 | 0 | 0 |  |
| `loader:payload` | ok | 141 | 0 | 0 |  |
| `loader:pubkey` | ok | 4 | 0 | 0 |  |
| `loader:runner` | ok | 131 | 0 | 0 |  |
| `loader:selfupdate` | ok | 97 | 0 | 0 |  |
| `loader:single` | ok | 88 | 0 | 0 |  |
| `loader:trust` | ok | 59 | 0 | 0 |  |
| `loader:ui` | ok | 661 | 0 | 0 |  |
| `loader:kit\__init__` | ok | 21 | 0 | 0 |  |
| `loader:kit\icons` | ok | 380 | 0 | 0 |  |
| `loader:kit\logo` | ok | 2 | 0 | 0 |  |
| `loader:kit\mark` | ok | 2 | 0 | 0 |  |
| `loader:kit\theme` | ok | 510 | 0 | 0 |  |
| `loader:kit\widgets` | ok | 684 | 0 | 0 |  |
| `runkit:app` | ok | 1974 | 0 | 0 |  |
| `runkit:cardview` | ok | 621 | 0 | 0 |  |
| `runkit:cargo` | ok | 406 | 0 | 0 |  |
| `runkit:cargohover` | ok | 240 | 0 | 0 |  |
| `runkit:cargopage` | ok | 218 | 0 | 0 |  |
| `runkit:colorpick` | ok | 388 | 0 | 0 |  |
| `runkit:config` | ok | 197 | 0 | 0 |  |
| `runkit:deskread` | ok | 293 | 0 | 0 |  |
| `runkit:edition` | ok | 65 | 0 | 0 |  |
| `runkit:engine` | ok | 171 | 0 | 0 |  |
| `runkit:gamescreen` | ok | 151 | 0 | 0 |  |
| `runkit:glass` | ok | 29 | 0 | 0 |  |
| `runkit:growprice` | ok | 13 | 0 | 0 |  |
| `runkit:guide` | ok | 184 | 0 | 0 |  |
| `runkit:guidepage` | ok | 388 | 0 | 0 |  |
| `runkit:icons` | ok | 414 | 0 | 0 |  |
| `runkit:lang` | ok | 48 | 0 | 0 |  |
| `runkit:launder` | ok | 888 | 0 | 0 |  |
| `runkit:launderpage` | ok | 1022 | 0 | 0 |  |
| `runkit:livepanel` | ok | 239 | 0 | 0 |  |
| `runkit:logwatch` | ok | 113 | 0 | 0 |  |
| `runkit:matcher` | ok | 287 | 0 | 0 |  |
| `runkit:menu` | ok | 1879 | 0 | 0 |  |
| `runkit:overlays` | ok | 412 | 0 | 0 |  |
| `runkit:safejson` | ok | 55 | 0 | 0 |  |
| `runkit:serverscroll` | ok | 263 | 0 | 0 |  |
| `runkit:settings_search` | ok | 472 | 0 | 0 |  |
| `runkit:sound` | ok | 90 | 0 | 0 |  |
| `runkit:states` | ok | 1093 | 0 | 0 |  |
| `runkit:statespage` | ok | 1000 | 0 | 0 |  |
| `runkit:statesread` | ok | 727 | 0 | 0 |  |
| `runkit:summarybar` | ok | 106 | 0 | 0 |  |
| `runkit:taskbar` | ok | 79 | 0 | 0 |  |
| `runkit:theme` | ok | 585 | 0 | 0 |  |
| `runkit:tidy` | ok | 87 | 0 | 0 |  |
| `runkit:timefmt` | ok | 5 | 0 | 0 |  |
| `runkit:vippage` | ok | 253 | 0 | 0 |  |
| `runkit:widgets` | ok | 1008 | 0 | 0 |  |
| `runkit:winapi` | ok | 423 | 0 | 0 |  |

## What was verified behaviorally

- `rkloader.payload`: decrypted the real `free-0.4.8-202612150056.rkb` with the session key, validated the official
  Ed25519 manifest, and parsed the embedded build (0.4.8, 39 modules, 145 files).
- `rkloader.oauth`: listener serves the sign-in page, accepts a valid `state`+`k` hand-off, rejects mismatches (400) and
  unknown paths (404); `page()` output is byte-identical to the original for every state.
- `rkloader.device`: `hwid()` matches the original, DPAPI round-trip works, session/settings files interoperate with
  the original module.
- `rkloader.trust`: `why()` classifies certificate/timeout/DNS/blocked/network failures identically to the original.
- `rkloader.api`: request paths/bodies, offline `ApiError`, and fake-session behaviour checked; `selfupdate.cmp_version`
  checked against release/pre-release cases.
- `rkloader.ui`, `rkloader.kit.*`: import and construct against the extracted PySide6 runtime; `ui.py` was diffed
  function-by-function against the original bytecode (all 65 code objects matched after ignoring line-number constants).
- **Whole loader from source**: running `rkloader.__main__` with the reconstructed `app.py` / `ui.py` / `kit` through
  `tools/smoke_from_source.py` produced the same `--smoke` result as the original `RUNKITLoader.exe`:
  `{"ok": true, "icon": true, "state": "start", "signin_shown": true, "main_shown": false, "title": "RUNKIT Loader"}`.
  `--selftest` on the reconstructed loader reported `checked=45`, `missing=[]` (the extracted test environment lacked
  the bundled `discord_partner_sdk.dll` and certifi file, so those two flags were false there).

## Notes and limitations

- This tree is **reference source**; `RUNKITLoader.cracked.exe` still embeds the original loader plus the hook and the
  rebuilt VIP `.rkb`. Rebuilding a loader/exe from this tree is a separate packaging step (not done here).
- The official VIP source never shipped in the free build; `vipmods/` is our reimplementation (see `crack/README.md`).
- Large RUNKIT UI modules (`app.py`, `menu.py`, `launder*`, `states*`, `widgets.py`, …) are reconstructed as far as
  noted in the status table. Where a function could not be fully recovered, the original declaration remains and the
  body is marked `# pychd: unrecovered body` — check `PH=n` above.
- Python-version-specific bytecode details (3.14): `LOAD_FAST_BORROW`, `LOAD_SMALL_INT`, `CALL_KW`/`KW_NAMES`, inlined
  `with` via `LOAD_SPECIAL`, relative jumps include 2×cache padding. Source files therefore target Python 3.14.
