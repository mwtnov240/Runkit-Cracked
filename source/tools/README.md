# Reconstruction tools

| Tool | Purpose |
|---|---|
| `dis_module.py <pyc-or-raw-code>` | Dump module/function headers, constants, names and full instruction disassembly with argument values (works on the loader's `.pyc` files and the 0.4.8 build's raw `code/<module>` marshal files). |
| `check_source.py [loader\|runkit] [--markdown\|--json]` | Compile every reconstructed source file and compare public top-level definitions / class methods with the original bytecode; reports syntax, line counts, placeholders and missing names. |
| `compare_bytecode.py [all\|loader\|runkit\|module...]` | Compile a reconstructed module and compare each function's normalized bytecode (opcodes, names, constants, jump targets normalized) against the original code object. Obfuscated-local renames and source-form differences show up as diffs, so treat it as a review aid rather than a pass/fail gate. |
| `clean_skeleton.py [--apply]` | Strip pychd compiler-artifact class attributes (`__classcell__ = ...`, `__firstlineno__`, …) from still-partial skeleton files so they import cleanly. |
| `smoke_from_source.py <bundle-dir> [loader args...]` | Run the reconstructed loader from source against an extracted PyInstaller bundle's PySide6/cv2/numpy binaries (for `--selftest` / `--smoke` verification). |
| `lift_pyc.py <in> <out>` | Early experimental stack-folding pseudo-source lifter (kept for reference; superseded by the reconstructed source). |

Note: `pycdc` (Python 3.14 fork) was built locally in a temp directory and used only for rough drafts; the draft
outputs are not part of the source tree. `pychd` (rules-only) supplied the declaration skeletons and docstrings.

Python 3.14 specifics used throughout: `LOAD_FAST_BORROW`, `LOAD_SMALL_INT`, `CALL_KW` + `KW_NAMES`, inlined `with`
via `LOAD_SPECIAL`, and relative jump offsets including 2×cache padding (`target = pos + 2 + arg*2 + 2*caches`).
